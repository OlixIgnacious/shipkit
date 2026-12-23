#!/bin/bash
# Every quick test file at once; each uses its own temporary folders. Add --apps to also build the template (minutes).
cd "$(dirname "$0")" || exit 1
logs=$(mktemp -d); failed=0; pids=(); names=()
for file in test_*.py; do
  [[ $file == test_apps.py && $1 != --apps ]] && continue
  python3 -m unittest -q "${file%.py}" >"$logs/$file" 2>&1 & pids+=($!); names+=("$file")
done
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then echo "ok   ${names[$i]} ($(grep -Eo 'Ran [0-9]+ tests?' "$logs/${names[$i]}"))"
  else echo "FAIL ${names[$i]}"; cat "$logs/${names[$i]}"; failed=1; fi
done
rm -rf "$logs"; exit $failed
