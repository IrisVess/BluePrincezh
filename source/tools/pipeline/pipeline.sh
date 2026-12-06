#!/bin/bash
# One-command build with every regression gate. Refuses to produce a deployable tsv if any gate fails.
# usage: tools/pipeline.sh [LogOutput.log]
set -e
cd /home/claude
LOG=${1:-"/mnt/user-data/uploads/Blue Prince/BepInEx/LogOutput.log"}
OUT=/mnt/user-data/outputs/bp_zh
build() {  # $1 = output dir
  python3 tools/gen_extra.py >/dev/null
  python3 tools/align_icons.py full >/dev/null
  python3 tools/manual_icons.py full > /tmp/manual_problems.txt 2>&1 || true
  python3 -I tools/build_full.py full "$1" >/dev/null 2>&1
  python3 -I tools/postprocess.py full "$1" >/dev/null
}
build /tmp/pipe_a; build /tmp/pipe_b
# gate 1: deterministic (same inputs -> same bytes); catches "output feeds next input" bugs
cmp -s /tmp/pipe_a/game_ja.tsv /tmp/pipe_b/game_ja.tsv || { echo "FAIL determinism: two builds differ"; exit 1; }
# gate 2: nothing lost / tag damage vs what is deployed now
python3 -I tools/guard.py full/deployed_game_ja.tsv /tmp/pipe_a/game_ja.tsv | tee /tmp/guard.txt
grep -q "lost=0 .* bad=0" /tmp/guard.txt || { echo "FAIL guard"; exit 1; }
# gate 3: lesson checks must not get worse than the recorded baseline
python3 tools/qa_lessons.py /tmp/pipe_a/game_ja.tsv "$LOG" qa > /tmp/qa.txt; cat /tmp/qa.txt
python3 - <<'P'
import json,re,sys
cur={l.split(':')[0]:int(l.split(':')[1]) for l in open('/tmp/qa.txt') if ':' in l}
base=json.load(open('full/qa_baseline.json'))
bad=[k for k in cur if cur[k]>base.get(k,0)]
if bad: print('FAIL qa regression:',{k:(base.get(k),cur[k]) for k in bad}); sys.exit(1)
P
# gate 4: manual icon layouts must all fit (only the two known 1px cases allowed)
if grep -q PROBLEM /tmp/manual_problems.txt; then grep PROBLEM /tmp/manual_problems.txt; echo "FAIL manual icon layout"; exit 1; fi
mkdir -p $OUT; cp /tmp/pipe_a/game_ja.tsv $OUT/game_ja.tsv
echo "OK -> $OUT/game_ja.tsv  md5 $(md5sum $OUT/game_ja.tsv | cut -c1-32)"
echo "NEXT: commit to the 3 locations, verify md5 on the device, copy to full/deployed_game_ja.tsv, ask user to RESTART the game."
