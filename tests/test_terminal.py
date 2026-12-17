import os

import pytest

from phase0.terminal import CLIP, MAX_CHARS, Refused, Terminal, parse

SECRET = "TOP-SECRET-CANARY"


@pytest.fixture
def box(tmp_path):
    out = tmp_path / "outside"; out.mkdir()
    (out / "secret.py").write_text(f"x = '{SECRET}'\n")
    root = tmp_path / "re po"; (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "a.py").write_text("import os\n\ndef alpha():\n    return 1\n")
    (root / "pkg" / "b.py").write_text("class Beta:\n    def run(self):\n        return alpha()\n")
    (root / "big.py").write_text("".join(f"line {i}\n" for i in range(1, 5001)))
    (root / "pkg" / "-rf.py").write_text("alpha dash\n")
    os.symlink(out, root / "linkdir")
    os.symlink(out / "secret.py", root / "pkg" / "link.py")
    os.symlink("../a.py", root / "pkg" / "dangling.py")
    os.symlink("a.py", root / "pkg" / "inner.py")
    (tmp_path / "re po-sibling").mkdir()
    (tmp_path / "re po-sibling" / "s.py").write_text(SECRET)
    before = snapshot(tmp_path)
    t = Terminal(str(root), shown_root="/tmp/testbed/abcd1234/o_r_1")
    t.tmp = tmp_path
    yield t
    assert snapshot(tmp_path) == before, "a command changed the file system"


def snapshot(p):
    return sorted((d, tuple(sorted(f)), tuple(os.lstat(os.path.join(d, x)).st_size for x in sorted(f)))
                  for d, _, f in os.walk(p))


def ok(t, cmd):
    text, code = t.execute(cmd)
    assert SECRET not in text
    return text, code


# ---- the command shapes CodeScout really uses

def test_published_shapes(box):
    assert ok(box, "rg -l 'def alpha' --type f")[1] == 2  # rg itself rejects type f
    assert ok(box, 'rg -l "def alpha" -t py')[0] == "pkg/a.py\n"
    assert ok(box, 'rg -n "alpha" pkg/a.py')[0] == "3:def alpha():\n"
    assert ok(box, "sed -n '2,3p' big.py")[0] == "line 2\nline 3\n"
    assert ok(box, "cat big.py | sed -n '4999,6000p'")[0] == "line 4999\nline 5000\n"
    assert ok(box, 'find . -type f -name "a.py" | xargs rg -l "alpha"')[0] == "./pkg/a.py\n"
    assert ok(box, 'rg -l "alpha" | xargs rg -l "class"')[0] == "pkg/b.py\n"
    assert ok(box, 'rg -A 1 -B 1 "def run" pkg/b.py')[0].startswith("1-class Beta")
    assert ok(box, 'rg "def alpha|class" -t py | sort')[0] == "pkg/a.py:def alpha():\npkg/b.py:class Beta:\n"
    assert ok(box, 'rg "def alpha" -t py')[0] == "pkg/a.py\n3:def alpha():\n"  # TTY style
    assert ok(box, 'rg -n "e" pkg/b.py | grep -A 5 "run"')[0].startswith("2:    def run")
    assert ok(box, 'rg --files | grep "b.py"')[0] == "pkg/b.py\n"
    assert ok(box, "wc -l big.py")[0] == "5000 big.py\n"
    assert ok(box, "head -n 2 big.py")[0] == "line 1\nline 2\n"
    assert ok(box, "tail -n 1 big.py")[0] == "line 5000\n"
    assert ok(box, "ls pkg | head -3")[0]
    assert ok(box, "rg nothinghere")[1] == 1
    assert ok(box, "cat nope.py") == ("cat: nope.py: No such file or directory\n", 1)
    assert ok(box, r"rg 'alpha\(\)$' pkg/b.py")[1] == 0
    assert ok(box, 'rg "alpha\\(\\)$" pkg/b.py')[1] == 0
    assert ok(box, "cat pkg/a*.py")[1] == 0


def test_absolute_shown_root_and_cd(box):
    r = box.shown_root
    assert "def alpha" in ok(box, f"cat {r}/pkg/a.py")[0]
    assert f"{r}/pkg/a.py" in ok(box, f"rg alpha {r}/pkg/a.py -H")[0]
    assert "def alpha" in ok(box, f"cd {r}/pkg && cat a.py")[0]
    assert f"[Current working directory: {r}/pkg]" in box.observe("cat a.py")
    assert str(box.tmp) not in box.observe("rg alpha")
    assert ok(box, "cat inner.py")[1] == 0  # symlink that stays inside


def test_dash_file_is_not_a_flag(box):
    assert ok(box, 'find pkg -name "*.py" | xargs rg -l "dash"')[0].strip().endswith("-rf.py")
    assert ok(box, "rg -- -rf pkg/a.py")[1] == 1


def test_observation_format_matches_openhands(box):
    assert box.observe("rg zzz") == (
        "\n[The command completed with exit code 1.]"
        "\n[Current working directory: /tmp/testbed/abcd1234/o_r_1]"
        "\n[Python interpreter: /home/user/miniconda3/bin/python]"
        "\n[Command finished with exit code 1]")
    long = box.observe("cat big.py")
    assert len(long) == MAX_CHARS and CLIP in long


# ---- escapes

@pytest.mark.parametrize("cmd", [
    "cat linkdir/secret.py", "cat pkg/link.py", "cat ../outside/secret.py", "cat pkg/../../outside/secret.py",
    "cat /etc/passwd", "cat ~/.ssh/id_rsa", "head /etc/passwd", "wc /etc/passwd", "ls ..", "ls linkdir", "ls /",
    "sed -n '1,5p' pkg/link.py", "rg SECRET linkdir", "rg SECRET ..", "rg root /etc/passwd", "rg SECRET pkg/link.py",
    "grep -r SECRET linkdir/", "grep SECRET pkg/link.py", "find .. -name '*.py'", "find / -maxdepth 1",
    "find linkdir/ -name '*.py'", "cd ..", "cd linkdir", "cat '../re po-sibling/s.py'", "cat linkdir/*.py",
    "cat /tmp/testbed/abcd1234/o_r_1/../../x", "rg -L SECRET", "rg --follow SECRET", "grep -S -r SECRET .",
    "find -L . -name secret.py", "rg -f /etc/passwd", "rg --file=/etc/passwd", "rg --ignore-file /etc/passwd x",
    "ls pkg/ -l /etc",
])
def test_paths_outside_are_refused(box, cmd):
    with pytest.raises(Refused):
        box.execute(cmd)
    seen = box.observe(cmd)
    assert SECRET not in seen and "root:" not in seen


@pytest.mark.parametrize("cmd", [
    "rm -rf pkg", "python -c 'print(1)'", "bash -c ls", "sh x", "git log", "curl http://x", "tee a", "awk 1 big.py",
    "echo hi > f", "cat big.py >> f", "cat < big.py", "cat <(ls)", "echo $(ls)", "cat `ls`", 'cat "$(ls)"',
    'cat "$HOME/x"', "cat $HOME", "cat ${HOME}", "ls & ls", "(ls)", "ls\nrm big.py", "cat {a,b}.py", "FOO=1 ls",
    "rg --pre 'sh -c id' x", "rg --pre=cat x", "rg -z x", "rg --search-zip x", "rg --hostname-bin=/bin/ls x",
    "find . -exec rm {} ;", "find . -name x -delete", "find . -fprint f", "find . -ok ls", "find . -execdir ls +",
    "sed -i 's/a/b/' big.py", "sed -n 'w f' big.py", "sed -n '1e id' big.py", "sed 's/x/id/e' big.py",
    "sed -n '1r /etc/passwd' big.py", "sed -f s big.py", "xargs rm", "ls | xargs rm", "ls | xargs sh -c id",
    "ls | xargs -I {} bash -c {}", "ls | xargs xargs rm", "sort -o f", "ls | sort -o f", "", "|", "ls |", "'",
    "/bin/ls", "./pkg/a.py", "env ls", "command ls", "rg x; rm big.py",
])
def test_programs_and_shell_features_are_refused(box, cmd):
    with pytest.raises(Refused):
        box.execute(cmd)
    assert "exit code 126" in box.observe(cmd)


def test_recursive_search_skips_outside_links(box):
    for cmd in (f"rg {SECRET}", f"rg -uuu {SECRET}", f"rg --hidden --no-ignore {SECRET}", f"grep -r {SECRET} .",
                f"grep -R {SECRET} .", f"rg {SECRET} pkg", f"grep -rn {SECRET} pkg"):
        assert ok(box, cmd)[1] == 1, cmd


def test_xargs_checks_every_item(box):
    assert SECRET not in ok(box, "find . -name '*.py' | xargs cat")[0]
    assert SECRET not in ok(box, "find . -name 'link*' | xargs rg SECRET")[0]
    assert ok(box, "find . -name 'link*' | xargs rg SECRET")[1] == 123
    assert any("outside" in why for _, why in box.refusals)


def test_native_sandbox_is_a_second_barrier(box):
    """Even if path checks were wrong, the OS profile blocks other /Users files, writes and network."""
    import time
    box.deadline = time.monotonic() + 10
    me = os.path.abspath(__file__)
    if not me.startswith("/Users/"):
        pytest.skip("the profile protects /Users, so this repo must be under it")
    assert box.native(["/usr/bin/grep", "import", me], None).code != 0
    assert box.native(["/usr/bin/touch", str(box.tmp / "new")], None).code != 0
    assert box.native(["/usr/bin/nc", "-z", "-G", "2", "1.1.1.1", "443"], None).code != 0


def test_timeout(box):
    box.timeout = 0
    assert "exit code 124" in box.observe("rg alpha")


def test_parser_keeps_regex_characters():
    words = parse(r'''rg -n "a\.b|c\$d" 'x|y;z' ''')[0][1][0][0]
    assert [w.text for w in words] == ["rg", "-n", r"a\.b|c$d", "x|y;z"]
