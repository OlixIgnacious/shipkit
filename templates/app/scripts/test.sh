#!/bin/bash
# Runs every test, here and in GitHub Actions. The package tests and the app build are independent, so they run together.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d); trap 'rm -rf "$logs"' EXIT
(cd App && xcodegen --quiet) || exit 1

swift test --package-path App/__MODULE__Kit >"$logs/kit" 2>&1 &
kit=$!

if [[ __PLATFORM__ == macos ]]; then
  destination='platform=macOS'; action=test
else
  # The newest installed iPhone simulator, whatever it is called this year.
  id=$(xcrun simctl list devices available | sed -nE 's/^ +iPhone[^(]*.*\(([0-9A-F-]{36})\).*/\1/p' | tail -1)
  if [[ -n $id ]]; then destination="id=$id"; action=test
  else destination='generic/platform=iOS Simulator'; action=build; fi
fi
xcodebuild "$action" -project App/__MODULE__.xcodeproj -scheme __MODULE__ -destination "$destination" \
  -derivedDataPath build/DerivedData CODE_SIGNING_ALLOWED=NO -quiet >"$logs/app" 2>&1
app=$?
wait $kit; kit=$?

[[ $kit == 0 ]] && echo "ok   package tests" || { echo "FAIL package tests"; tail -60 "$logs/kit"; }
[[ $app == 0 ]] && echo "ok   app $action" || { echo "FAIL app $action"; grep -E 'error:|failed|Failing' "$logs/app" | head -30; tail -20 "$logs/app"; }
if [[ $action == build ]]; then
  echo "NOT RUN: the app's own tests, because no iPhone simulator is installed (xcodebuild -downloadPlatform iOS)."
  [[ -n ${CI:-} ]] && exit 1
fi
exit $((kit || app))
