#!/bin/zsh
# Resumable plain-HTTP download of a Hugging Face model into models/ (avoids xet, which has hung here).
# Usage: scripts/fetch_model.sh OpenHands/CodeScout-1.7B
set -eu
cd "${0:A:h}/.."
repo=$1; dir="models/${repo#*/}"; mkdir -p "$dir"
curl -fsSL "https://huggingface.co/api/models/$repo" -o "$dir/.info.json"
python3 -I - "$dir/.info.json" <<'PY' > "$dir/.files"
import json, sys
d = json.load(open(sys.argv[1]))
print(d["sha"])
for s in d["siblings"]:
    f = s["rfilename"]
    if not f.endswith(".png") and ".." not in f and not f.startswith("/"):
        print(f)
PY
sha=$(head -1 "$dir/.files"); print "$repo@$sha"
tail -n +2 "$dir/.files" | while read -r f; do
  mkdir -p "$dir/${f:h}"
  curl -fsSL --retry 8 --retry-all-errors -C - -o "$dir/$f" "https://huggingface.co/$repo/resolve/$sha/$f"
  print "done $f"
done
print "ALL DONE $dir"
