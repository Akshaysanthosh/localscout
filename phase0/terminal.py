"""Read-only stand-in for the OpenHands `terminal` tool.

Model output never reaches a shell. A command string is tokenised here, every program and
flag is checked against an allowlist, and every path is resolved (symlinks included) and must
stay inside the repo. Simple readers (cat, sed -n, head, tail, wc, ls) run in Python. Only
rg, grep and find run as real binaries, from argv lists, under a macOS sandbox profile
that denies network, writes, and reads of /Users outside the repo.
"""
from __future__ import annotations

import glob as globlib
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field

RG = os.path.join(os.path.dirname(sys.executable), "rg")
GREP, FIND = "/usr/bin/grep", "/usr/bin/find"
SANDBOX = "/usr/bin/sandbox-exec"
TIMEOUT_S = 30
MAX_BYTES = 20_000_000
MAX_CHARS = 30_000  # OpenHands MAX_CMD_OUTPUT_SIZE
CLIP = ("<response clipped><NOTE>Due to the max output limit, only part of the full "
        "response has been shown to you.</NOTE>")


class Refused(Exception):
    """The command is outside the allowlist."""


@dataclass
class Word:
    text: str
    glob: bool = False  # contains an unquoted glob character


@dataclass
class Out:
    data: bytes = b""
    err: bytes = b""
    code: int = 0


# ---------------------------------------------------------------- parsing

def tokenize(s: str) -> list:
    """Split into Words and operator strings. Refuses every shell feature we do not model."""
    toks, buf, started, is_glob, i = [], [], False, False, 0

    def flush():
        nonlocal buf, started, is_glob
        if started:
            toks.append(Word("".join(buf), is_glob))
        buf, started, is_glob = [], False, False

    while i < len(s):
        c = s[i]
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise Refused("unterminated quote")
            buf.append(s[i + 1:j]); started = True; i = j + 1
        elif c == '"':
            i += 1; started = True
            while True:
                if i >= len(s):
                    raise Refused("unterminated quote")
                if s[i] == '"':
                    i += 1; break
                if s[i] == "`" or (s[i] == "$" and re.match(r"\$[A-Za-z0-9_({@*#?$!-]", s[i:])):
                    raise Refused("shell expansion is not allowed")
                if s[i] == "\\" and i + 1 < len(s) and s[i + 1] in '"\\$`':
                    buf.append(s[i + 1]); i += 2
                else:
                    buf.append(s[i]); i += 1
        elif c == "\\":
            if i + 1 >= len(s):
                raise Refused("trailing backslash")
            if s[i + 1] != "\n":
                buf.append(s[i + 1]); started = True
            i += 2
        elif c in " \t":
            flush(); i += 1
        elif c == "\n":
            flush()
            if s[i:].strip():
                raise Refused("only one command at a time")
            break
        elif s.startswith("2>/dev/null", i) and not started:
            toks.append("2>/dev/null"); i += 11
        elif s.startswith("2>&1", i) and not started:
            toks.append("2>&1"); i += 4
        elif c in "|&;":
            flush()
            op = s[i:i + 2] if s[i:i + 2] in ("||", "&&") else c
            if op == "&" or s[i:i + 2] == "|&":
                raise Refused("background jobs are not allowed")
            toks.append(op); i += len(op)
        elif c in "<>()`" or (c == "$" and re.match(r"\$[A-Za-z0-9_({@*#?$!'\"-]", s[i:])):
            raise Refused("redirection, subshells and expansion are not allowed")
        elif c == "#" and not started:
            break
        elif c in "{}" and "," in s[i:] and c == "{" and re.match(r"\{[^{} ]*,[^{} ]*\}", s[i:]):
            raise Refused("brace expansion is not allowed")
        else:
            if c in "*?[":
                is_glob = True
            buf.append(c); started = True; i += 1
    flush()
    return toks


def parse(s: str):
    """-> [(connector, [stage, ...])], stage = (words, drop_stderr, merge_stderr)."""
    seq, conn, stages, words, drop, merge = [], ";", [], [], False, False

    def end_stage():
        nonlocal words, drop, merge
        if not words:
            raise Refused("empty command")
        stages.append((words, drop, merge)); words, drop, merge = [], False, False

    for t in tokenize(s):
        if isinstance(t, Word):
            words.append(t)
        elif t == "2>/dev/null":
            drop = True
        elif t == "2>&1":
            merge = True
        elif t == "|":
            end_stage()
        else:
            end_stage(); seq.append((conn, stages)); conn, stages = t, []
    if words or stages:
        end_stage(); seq.append((conn, stages))
    elif conn != ";":
        raise Refused("empty command")
    if not seq:
        raise Refused("empty command")
    return seq


# ---------------------------------------------------------------- flag allowlists

RG_SHORT = set("acFHhIiLlNnoPpqSsUuvwx0") - set("L")  # -L follows symlinks; -z runs decompressors
RG_SHORT_ARG = set("ABCEgjMmertTd")
RG_LONG = set("""files files-with-matches files-without-match line-number no-line-number ignore-case
smart-case case-sensitive invert-match word-regexp line-regexp count count-matches only-matching
with-filename no-filename heading no-heading fixed-strings multiline multiline-dotall hidden no-hidden
no-ignore no-ignore-vcs no-ignore-parent vimgrep json stats trim column no-column text pcre2
unrestricted no-messages null pretty type-list version no-config crlf quiet passthru byte-offset
include-zero no-unicode glob-case-insensitive no-follow""".split())
RG_LONG_ARG = set("""type type-not glob iglob after-context before-context context max-count regexp
encoding max-depth max-columns replace sort sortr color colors max-filesize threads engine
context-separator""".split())
GREP_SHORT = set("acEFGHhIiLlnoqRrsvwxy")
GREP_SHORT_ARG = set("ABCme")
GREP_LONG = set("""recursive ignore-case line-number files-with-matches files-without-match count
invert-match word-regexp line-regexp extended-regexp fixed-strings basic-regexp only-matching
with-filename no-filename quiet silent no-messages text""".split())
GREP_LONG_ARG = set("""include exclude include-dir exclude-dir after-context before-context context
max-count regexp color""".split())
FIND_PLAIN = {"-not", "!", "-a", "-and", "-o", "-or", "(", ")", "-print", "-print0", "-empty",
              "-prune", "-true", "-false", "-depth"}
FIND_ARG = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-type", "-maxdepth",
            "-mindepth", "-size", "-regex", "-iregex", "-mtime", "-perm"}


def split_flags(args, short, short_arg, long, long_arg, prog):
    """Validate flags. -> (flags, positionals, regexps)."""
    flags, pos, regexps, i = [], [], [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            pos += args[i + 1:]; break
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            if name in long and not eq:
                flags.append(a)
            elif name in long_arg:
                if not eq:
                    if name == "color" and prog == "grep":
                        flags.append("--color=never"); i += 1; continue
                    i += 1
                    if i >= len(args):
                        raise Refused(f"{prog}: missing value for --{name}")
                    val = args[i]
                (regexps.append(val) if name == "regexp" else flags.append(f"--{name}={val}"))
            else:
                raise Refused(f"{prog}: flag --{name} is not allowed")
        elif a.startswith("-") and len(a) > 1:
            if prog == "grep" and a[1:].isdigit():
                flags.append(a); i += 1; continue
            j = 1
            while j < len(a):
                ch = a[j]
                if ch in short_arg:
                    val = a[j + 1:]
                    if not val:
                        i += 1
                        if i >= len(args):
                            raise Refused(f"{prog}: missing value for -{ch}")
                        val = args[i]
                    elif prog == "rg" and val.startswith("="):
                        val = val[1:]
                    if ch == "e":
                        regexps.append(val)
                    else:
                        flags += [f"-{ch}", val]
                    break
                if ch not in short:
                    raise Refused(f"{prog}: flag -{ch} is not allowed")
                flags.append(f"-{ch}"); j += 1
        else:
            pos.append(a)
        i += 1
    return flags, pos, regexps


# ---------------------------------------------------------------- execution

class Terminal:
    def __init__(self, root: str, shown_root: str | None = None, timeout: float = TIMEOUT_S):
        self.root = os.path.realpath(root)
        self.cwd = self.root
        self.shown_root = shown_root or self.root
        self.timeout = timeout
        self.refusals: list[tuple[str, str]] = []

    # -- paths

    def resolve(self, p: str) -> str:
        """Map a model-supplied path to a real path inside the repo, or refuse it."""
        if "\0" in p:
            raise Refused("bad path")
        if p == self.shown_root or p.startswith(self.shown_root + "/"):
            p = self.root + p[len(self.shown_root):]
        if p.startswith("~"):
            raise Refused(f"{p}: outside the repository")
        full = os.path.realpath(os.path.join(self.cwd, p))
        if full != self.root and not full.startswith(self.root + os.sep):
            raise Refused(f"{p}: outside the repository")
        return full

    def arg_path(self, p: str) -> str:
        """Path as passed to a native tool: checked, then kept in the form the model used."""
        self.resolve(p)
        if p == self.shown_root or p.startswith(self.shown_root + "/"):
            return self.root + p[len(self.shown_root):]
        return "./" + p if p.startswith("-") else p

    def expand(self, words: list[Word]) -> list[str]:
        out = []
        for k, w in enumerate(words):
            hits = []
            if w.glob and k and not w.text.startswith("-"):
                pat = w.text
                if pat.startswith(self.shown_root + "/"):
                    pat = self.root + pat[len(self.shown_root):]
                if ".." not in pat.split("/") and (not pat.startswith("/") or pat.startswith(self.root + "/")):
                    hits = sorted(globlib.glob(pat, root_dir=self.cwd))
            out += hits or [w.text]
        return out

    # -- native binaries

    def native(self, argv: list[str], stdin: bytes | None) -> Out:
        esc = lambda p: p.replace("\\", "\\\\").replace('"', '\\"')
        profile = ('(version 1)(allow default)(deny network*)(deny file-write*)'
                   '(allow file-write-data (literal "/dev/null"))'
                   '(deny file-read-data (subpath "/Users"))'
                   f'(allow file-read-data (subpath "{esc(self.root)}"))'
                   f'(allow file-read-data (literal "{esc(os.path.realpath(RG))}"))'
                   '(deny process-fork)')
        env = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}
        kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise subprocess.TimeoutExpired(argv[0], self.timeout)
        p = subprocess.run([SANDBOX, "-p", profile, *argv], cwd=self.cwd, env=env,
                           capture_output=True, timeout=left, **kw)
        return Out(p.stdout[:MAX_BYTES], p.stderr[:100_000], p.returncode)

    def run_rg(self, args, stdin):
        flags, pos, regexps = split_flags(args, RG_SHORT, RG_SHORT_ARG, RG_LONG, RG_LONG_ARG, "rg")
        if not ({"--files", "--type-list", "--version"} & set(flags)) and not regexps:
            if not pos:
                return Out(err=b"rg: ripgrep requires at least one pattern to execute a search", code=2)
            regexps, pos = [pos[0]], pos[1:]
        # OpenHands ran rg on a TTY, where it groups matches by file and numbers lines.
        tty = ["--heading", "--line-number"] if self.tty else []
        return self.native([RG, "--no-config", "--color=never", *tty, *flags, *(f"--regexp={r}" for r in regexps),
                            "--", *map(self.arg_path, pos)], stdin)

    def run_grep(self, args, stdin):
        flags, pos, regexps = split_flags(args, GREP_SHORT, GREP_SHORT_ARG, GREP_LONG, GREP_LONG_ARG, "grep")
        if not regexps:
            if not pos:
                return Out(err=b"Usage: grep [OPTION]... PATTERNS [FILE]...", code=2)
            regexps, pos = [pos[0]], pos[1:]
        recursive = {"-r", "-R", "--recursive"} & set(flags)
        if not pos and recursive:
            pos = ["."]
        if not pos and stdin is None:
            raise Refused("grep: needs a file, -r, or piped input")
        pats = [x for r in regexps for x in ("-e", r)]
        return self.native([GREP, *flags, *pats, "--", *map(self.arg_path, pos)], stdin if not pos else None)

    def run_find(self, args, stdin):
        paths, expr, i = [], [], 0
        while i < len(args) and not args[i].startswith("-") and args[i] not in ("!", "("):
            paths.append(self.arg_path(args[i])); i += 1
        while i < len(args):
            a = args[i]
            if a in FIND_PLAIN:
                expr.append(a); i += 1
            elif a in FIND_ARG and i + 1 < len(args):
                expr += [a, args[i + 1]]; i += 2
            else:
                raise Refused(f"find: {a} is not allowed")
        return self.native([FIND, *(paths or ["."]), *expr], None)

    # -- Python readers

    def read(self, p: str) -> bytes:
        full = self.resolve(p)
        if not os.path.isfile(full):
            raise FileNotFoundError if not os.path.exists(full) else IsADirectoryError
        with open(full, "rb") as f:
            return f.read(MAX_BYTES)

    def inputs(self, prog, files, stdin):
        """-> ([(name, bytes)], stderr, code)"""
        if not files or files == ["-"]:
            if stdin is None:
                raise Refused(f"{prog}: needs a file or piped input")
            return [("-", stdin)], b"", 0
        got, err = [], b""
        for f in files:
            try:
                got.append((f, self.read(f)))
            except FileNotFoundError:
                err += f"{prog}: {f}: No such file or directory\n".encode()
            except (IsADirectoryError, PermissionError):
                err += f"{prog}: {f}: Is a directory\n".encode()
        return got, err, int(bool(err))

    def run_cat(self, args, stdin):
        number = False
        while args and args[0].startswith("-") and args[0] != "-":
            if args[0] not in ("-n", "--number"):
                raise Refused(f"cat: flag {args[0]} is not allowed")
            number, args = True, args[1:]
        got, err, code = self.inputs("cat", args, stdin)
        data = b"".join(d for _, d in got)
        if number:
            data = b"".join(b"%6d\t%s" % (n, l) for n, l in enumerate(data.splitlines(True), 1))
        return Out(data, err, code)

    def run_sed(self, args, stdin):
        quiet, scripts, files, i = False, [], [], 0
        while i < len(args):
            a = args[i]
            if a in ("-n", "--quiet", "--silent"):
                quiet = True
            elif a == "-e" and i + 1 < len(args):
                i += 1; scripts.append(args[i])
            elif a.startswith("-") and a != "-":
                raise Refused(f"sed: flag {a} is not allowed")
            else:
                files.append(a)
            i += 1
        if not scripts:
            if not files:
                raise Refused("sed: no script")
            scripts, files = [files[0]], files[1:]
        ranges = []
        for part in ";".join(scripts).split(";"):
            part = part.strip()
            m = re.fullmatch(r"(\d+)\s*(?:,\s*(\+?\d+|\$)\s*)?p", part) if part else None
            if part and not m:
                raise Refused(f"sed: only line-range printing is allowed, not {part!r}")
            if m:
                a = int(m[1]); e = m[2]
                b = a if e is None else 10 ** 12 if e == "$" else a + int(e) if e[0] == "+" else max(a, int(e))
                ranges.append((a, b))
        if not quiet:
            raise Refused("sed: only `sed -n` is allowed")
        got, err, code = self.inputs("sed", files, stdin)
        lines = b"".join(d for _, d in got).splitlines(True)
        out = [l for n, l in enumerate(lines, 1) for a, b in ranges if a <= n <= b]
        return Out(b"".join(out), err.replace(b"sed: ", b"sed: can't read "), 2 if code else 0)

    def run_headtail(self, prog, args, stdin):
        n, files, i = "10", [], 0
        while i < len(args):
            a = args[i]
            if a in ("-n", "--lines") and i + 1 < len(args):
                i += 1; n = args[i]
            elif m := re.fullmatch(r"(?:-n|--lines=|-)([+-]?\d+)", a):
                n = m[1]
            elif a.startswith("-") and a != "-":
                raise Refused(f"{prog}: flag {a} is not allowed")
            else:
                files.append(a)
            i += 1
        if not re.fullmatch(r"[+-]?\d+", n):
            raise Refused(f"{prog}: bad line count")
        k, (got, err, code), out = abs(int(n)), self.inputs(prog, files, stdin), []
        for idx, (name, d) in enumerate(got):
            ls = d.splitlines(True)
            if prog == "head":
                ls = ls[:len(ls) - k] if n[0] == "-" else ls[:k]
            else:
                ls = ls[max(k - 1, 0):] if n[0] == "+" else ls[len(ls) - k if k < len(ls) else 0:]
            if len(files) > 1:
                out.append(b"%s==> %s <==\n" % (b"\n" if idx else b"", name.encode()))
            out += ls
        return Out(b"".join(out), err, code)

    def run_wc(self, args, stdin):
        flags = "".join(a[1:] for a in args if a.startswith("-") and len(a) > 1)
        if set(flags) - set("lwcm"):
            raise Refused(f"wc: flag -{flags} is not allowed")
        files = [a for a in args if not a.startswith("-")]
        got, err, code = self.inputs("wc", files, stdin)
        pick = [k for k in "lwcm" if k in (flags or "lwc")]
        rows = [({"l": d.count(b"\n"), "w": len(d.split()), "c": len(d),
                  "m": len(d.decode("utf8", "replace"))}, n) for n, d in got]
        if len(rows) > 1:
            rows.append(({k: sum(r[0][k] for r in rows) for k in "lwcm"}, "total"))
        width = max((len(str(r[0][k])) for r in rows for k in pick), default=1) if len(rows) > 1 or len(pick) > 1 else 1
        text = "".join(" ".join(str(r[k]).rjust(width) for k in pick) + ("" if n == "-" else f" {n}") + "\n"
                       for r, n in rows)
        return Out(text.encode(), err, code)

    def run_ls(self, args, stdin):
        flags = "".join(a.lstrip("-") for a in args if a.startswith("-"))
        if set(flags) - set("1aAlhRdFtrS"):
            raise Refused(f"ls: flag -{flags} is not allowed")
        out, err, paths = [], b"", [a for a in args if not a.startswith("-")] or ["."]

        def fmt(full, name):
            if "l" not in flags:
                return name
            st = os.lstat(full)
            return f"{'d' if os.path.isdir(full) else '-'}rw-r--r-- 1 user user {st.st_size:>8} {name}"

        def listing(full):
            names = sorted(os.listdir(full))
            if not set(flags) & set("aA"):
                names = [n for n in names if n[0] != "."]
            return names

        for p in paths:
            full = self.resolve(p)
            if not os.path.exists(full):
                err += f"ls: cannot access '{p}': No such file or directory\n".encode(); continue
            if os.path.isfile(full) or "d" in flags:
                out.append(fmt(full, p)); continue
            todo = [(p, full)]
            while todo:
                shown, d = todo.pop(0)
                names = listing(d)
                if "R" in flags or len(paths) > 1:
                    out.append(("\n" if out else "") + f"{shown}:")
                out += [fmt(os.path.join(d, n), n) for n in names]
                if "R" in flags:
                    todo = [(f"{shown}/{n}", os.path.join(d, n)) for n in names
                            if os.path.isdir(os.path.join(d, n)) and not os.path.islink(os.path.join(d, n))] + todo
        return Out("".join(l + "\n" for l in out).encode(), err, 2 if err else 0)

    def run_sort(self, args, stdin):
        flags = "".join(a[1:] for a in args if a.startswith("-"))
        if set(flags) - set("urn") or [a for a in args if not a.startswith("-")]:
            raise Refused("sort: only -u, -r and -n on piped input are allowed")
        ls = (stdin or b"").splitlines()
        key = (lambda l: (float(m[0]) if (m := re.match(rb"\s*-?\d+", l)) else 0, l)) if "n" in flags else None
        ls = sorted(set(ls) if "u" in flags else ls, key=key, reverse="r" in flags)
        return Out(b"".join(l + b"\n" for l in ls))

    def run_uniq(self, args, stdin):
        if set(args) - {"-c"}:
            raise Refused("uniq: only -c is allowed")
        rows = []
        for l in (stdin or b"").splitlines():
            if rows and rows[-1][1] == l:
                rows[-1][0] += 1
            else:
                rows.append([1, l])
        return Out(b"".join((b"%7d " % n if args else b"") + l + b"\n" for n, l in rows))

    def run_xargs(self, args, stdin):
        null, batch, repl, i = False, None, None, 0
        while i < len(args) and args[i].startswith("-"):
            a = args[i]
            if a in ("-0", "--null"):
                null = True
            elif a in ("-r", "--no-run-if-empty"):
                pass
            elif m := re.fullmatch(r"-([nPI])(.*)", a):
                val = m[2]
                if not val:
                    i += 1; val = args[i] if i < len(args) else ""
                if m[1] == "I" and val:
                    repl = val
                elif m[1] in "nP" and val.isdigit() and int(val):
                    batch = int(val) if m[1] == "n" else batch
                else:
                    raise Refused("xargs: bad flag value")
            else:
                raise Refused(f"xargs: flag {a} is not allowed")
            i += 1
        cmd = args[i:]
        if not cmd or cmd[0] in ("xargs", "cd"):
            raise Refused("xargs: command is not allowed")
        text = (stdin or b"").decode("utf8", "surrogateescape")
        if null:
            items = [x for x in text.split("\0") if x]
        elif repl:
            items = [x.strip() for x in text.split("\n") if x.strip()]
        else:
            try:
                items = shlex.split(text)
            except ValueError:
                return Out(err=b"xargs: unmatched quote; by default quotes are special to xargs unless you use the -0 option", code=1)
        safe, err = [], b""
        for x in items:  # names come from repo content, so each one is checked on its own
            try:
                self.resolve(x); safe.append("./" + x if x.startswith("-") else x)
            except Refused as e:
                self.refusals.append((f"xargs item {x!r}", str(e)))
                err += f"{cmd[0]}: {e}\n".encode()
        if items and not safe:
            return Out(err=err, code=123)
        if repl:
            calls = [[c.replace(repl, x) for c in cmd] for x in safe]
        else:
            calls, cur, size = [], [], 0
            for x in safe:  # GNU xargs starts a new command at about 128 KB
                if cur and (size + len(x) + 1 > 128_000 or (batch and len(cur) >= batch)):
                    calls.append(cmd + cur); cur, size = [], 0
                cur.append(x); size += len(x) + 1
            if cur or not items:  # GNU xargs runs once even on empty input
                calls.append(cmd + cur)
        data, code = b"", 0
        for c in calls:
            o = self.dispatch(c, None)
            data += o.data; err += o.err
            code = 123 if o.code else code
        return Out(data, err, code)

    def dispatch(self, argv: list[str], stdin: bytes | None) -> Out:
        prog, args = argv[0], argv[1:]
        table = {"rg": self.run_rg, "grep": self.run_grep, "find": self.run_find, "cat": self.run_cat,
                 "sed": self.run_sed, "wc": self.run_wc, "ls": self.run_ls, "sort": self.run_sort,
                 "uniq": self.run_uniq, "xargs": self.run_xargs}
        if prog in table:
            return table[prog](args, stdin)
        if prog in ("head", "tail"):
            return self.run_headtail(prog, args, stdin)
        if prog == "egrep":
            return self.run_grep(["-E", *args], stdin)
        if prog == "pwd" and not args:
            return Out((self.cwd + "\n").encode())
        if prog == "cd" and len(args) <= 1:
            full = self.resolve(args[0] if args else self.root)
            if not os.path.isdir(full):
                return Out(err=f"bash: cd: {args[0]}: No such file or directory\n".encode(), code=1)
            self.cwd = full
            return Out()
        if prog in ("true", ":"):
            return Out()
        raise Refused(f"{prog}: not in the read-only allowlist")

    def execute(self, command: str) -> tuple[str, int]:
        """-> (combined output, exit code)"""
        self.deadline = time.monotonic() + self.timeout
        text, code = b"", 0
        for conn, stages in parse(command):
            if (conn == "&&" and code) or (conn == "||" and not code):
                continue
            data = None
            for k, (words, drop, merge) in enumerate(stages):
                self.tty = k == len(stages) - 1
                o = self.dispatch(self.expand(words), data)
                data, code = o.data, o.code
                if merge:
                    data += o.err
                elif not drop:
                    text += o.err
            text += data or b""
        return text.decode("utf8", "replace").replace(self.root, self.shown_root), code

    def observe(self, command: str) -> str:
        """Run a command and format it exactly as the OpenHands terminal observation."""
        shown = lambda: self.cwd.replace(self.root, self.shown_root, 1)
        try:
            text, code = self.execute(command)
        except Refused as e:
            self.refusals.append((command, str(e)))
            text, code = f"bash: {e}", 126
        except subprocess.TimeoutExpired:
            self.refusals.append((command, "timeout"))
            text, code = f"[The command was stopped after {self.timeout:g} seconds.]", 124
        except (OSError, ValueError) as e:
            self.refusals.append((command, f"error: {type(e).__name__}"))
            text, code = f"bash: {type(e).__name__}", 1
        ret = (f"{text.strip()}\n[The command completed with exit code {code}.]"
               f"\n[Current working directory: {shown()}]"
               "\n[Python interpreter: /home/user/miniconda3/bin/python]"
               f"\n[Command finished with exit code {code}]")
        if len(ret) <= MAX_CHARS:
            return ret
        avail = MAX_CHARS - len(CLIP)
        head = avail // 2 + avail % 2
        return ret[:head] + CLIP + ret[-(avail - head):]
