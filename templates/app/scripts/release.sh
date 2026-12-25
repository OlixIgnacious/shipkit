#!/bin/bash
# Builds the App Store version. GitHub Actions runs this same file, so the two can never drift apart.
#
#   scripts/release.sh --check     unsigned release build, to find problems early
#   scripts/release.sh --package   signed .ipa or .pkg in build/export
#   scripts/release.sh --upload    the same, then sent to TestFlight
#
# Signing uses the Apple Distribution certificate in the keychain (and the Mac Installer one for a Mac app), and the
# profile downloaded by shipkit. SHIPKIT_PROFILE_PATH, ASC_KEY_ID and ASC_ISSUER_ID replace the saved values in CI.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:---check}
case $mode in --check|--package|--upload) ;; *) sed -n '4,6p' "$0"; exit 2 ;; esac
fail() { echo "release: $*" >&2; exit 1; }

platform=__PLATFORM__
bundle_id=__BUNDLE_ID__
config="$HOME/.config/shipkit"
version=$(sed -nE 's/^ *MARKETING_VERSION: *"?([0-9.]+)"?.*/\1/p' App/project.yml | head -1)
[[ -n $version ]] || fail "no MARKETING_VERSION in App/project.yml"
# Apple refuses a build number it has seen before. Date plus minute of the day (UTC) only ever goes up, on any computer.
build="$(date -u +%Y%m%d).$((10#$(date -u +%H) * 60 + 10#$(date -u +%M)))"
[[ $platform == ios ]] && destination='generic/platform=iOS' || destination='generic/platform=macOS'
archive="build/__MODULE__.xcarchive"

(cd App && xcodegen --quiet)
rm -rf build/__MODULE__.xcarchive build/export
common=(-project App/__MODULE__.xcodeproj -scheme __MODULE__ -configuration Release -destination "$destination"
        -derivedDataPath build/DerivedData -archivePath "$archive" -quiet
        MARKETING_VERSION="$version" CURRENT_PROJECT_VERSION="$build")
echo "__APP_NAME__ $version ($build) for $platform"

if [[ $mode == --check ]]; then
  xcodebuild archive "${common[@]}" CODE_SIGNING_ALLOWED=NO
  app=$(find "$archive/Products/Applications" -maxdepth 1 -name '*.app' | head -1)
  [[ -n $app ]] || fail "the archive has no app in it"
  [[ -n $(find "$app" -name PrivacyInfo.xcprivacy) ]] || fail "the privacy manifest is missing from the app"
  echo "Release build is fine. It is unsigned and was not uploaded."
  exit 0
fi

profile=${SHIPKIT_PROFILE_PATH:-$config/profiles/$bundle_id.profile}
[[ -f $profile ]] || fail "no provisioning profile at $profile (run /shipkit:setup)"
plist=$(mktemp); trap 'rm -f "$plist" "${options:-}"' EXIT
security cms -D -i "$profile" >"$plist" 2>/dev/null || fail "the provisioning profile cannot be read"
uuid=$(/usr/libexec/PlistBuddy -c 'Print :UUID' "$plist")
team=$(/usr/libexec/PlistBuddy -c 'Print :TeamIdentifier:0' "$plist")
[[ $platform == ios ]] && extension=mobileprovision || extension=provisionprofile
folders=("$HOME/Library/MobileDevice/Provisioning Profiles")
# While Xcode is open it deletes a profile it did not download from its own folder within a second, sometimes in the middle of the
# build. The build also looks in the older folder, which Xcode leaves alone.
pgrep -x Xcode >/dev/null || folders+=("$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles")
for folder in "${folders[@]}"; do
  mkdir -p "$folder"
  # Written with cat, not cp: a downloaded file's quarantine flag would make Apple reject the upload (ITMS-91109).
  cat "$profile" >"$folder/$uuid.$extension"
done
security find-identity -v -p codesigning | grep "Apple Distribution" | grep -q "($team)" ||
  fail "no Apple Distribution certificate for team $team in the keychain"

xcodebuild archive "${common[@]}" DEVELOPMENT_TEAM="$team" SHIPKIT_IDENTITY="Apple Distribution" SHIPKIT_PROFILE="$uuid"
xattr -cr "$archive"

options=$(mktemp)
buddy() { /usr/libexec/PlistBuddy -c "$1" "$options" >/dev/null; }
rm -f "$options"
buddy "Add :method string app-store-connect"
buddy "Add :destination string export"
buddy "Add :signingStyle string manual"
buddy "Add :teamID string $team"
buddy "Add :signingCertificate string Apple Distribution"
buddy "Add :manageAppVersionAndBuildNumber bool false"
buddy "Add :provisioningProfiles dict"
buddy "Add :provisioningProfiles:$bundle_id string $uuid"
[[ $platform == macos ]] && buddy "Add :installerSigningCertificate string 3rd Party Mac Developer Installer"
xcodebuild -exportArchive -archivePath "$archive" -exportOptionsPlist "$options" -exportPath build/export -quiet
package=$(find build/export -maxdepth 1 \( -name '*.ipa' -o -name '*.pkg' \) | head -1)
[[ -n $package ]] || fail "nothing was exported"
echo "Signed: $package"
[[ $mode == --package ]] && exit 0

saved() { /usr/bin/plutil -extract "$1" raw -o - "$config/account.json" 2>/dev/null || true; }
key_id=${ASC_KEY_ID:-$(saved keyId)}; issuer=${ASC_ISSUER_ID:-$(saved issuerId)}
[[ -n $key_id && -n $issuer ]] || fail "no App Store Connect key saved (run /shipkit:setup)"
[[ $platform == ios ]] && type=ios || type=macos
# altool looks for AuthKey_<id>.p8 in ~/.appstoreconnect/private_keys. Its exit code alone is not proof of success.
log=$(xcrun altool --upload-app -f "$package" -t $type --apiKey "$key_id" --apiIssuer "$issuer" 2>&1) || { echo "$log"; fail "upload failed"; }
echo "$log"
grep -qiE "UPLOAD SUCCEEDED|No errors uploading" <<<"$log" || fail "Apple did not confirm the upload; read the output above"
echo "Uploaded $version ($build). Apple now processes it before it appears in TestFlight."
