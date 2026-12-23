#!/bin/bash
# Stores what GitHub needs to sign and upload this app. Run it yourself in Terminal, once per app, and again when the
# profile changes. Values go straight from here to GitHub; nothing is printed or written into this folder.
#
# First export the certificates: Keychain Access > My Certificates > select "Apple Distribution" (and, for a Mac app,
# "3rd Party Mac Developer Installer" too) > right-click > Export > .p12, with a password you choose.
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "$*" >&2; exit 1; }
config="$HOME/.config/shipkit"
saved() { /usr/bin/plutil -extract "$1" raw -o - "$config/account.json" 2>/dev/null || true; }

gh auth status >/dev/null 2>&1 || fail "Sign in first: gh auth login"
repo=$(gh repo view --json nameWithOwner -q .nameWithOwner) || fail "This folder has no GitHub repository yet."
key_id=$(saved keyId); issuer=$(saved issuerId)
[[ -n $key_id && $(saved verifiedKeyId) == "$key_id" ]] || fail "The App Store Connect key has not been tested yet (run /shipkit:setup)."
key="$HOME/.appstoreconnect/private_keys/AuthKey_$key_id.p8"
profile="$config/profiles/__BUNDLE_ID__.profile"
[[ -f $key ]] || fail "No key at $key"
[[ -f $profile ]] || fail "No provisioning profile yet (run /shipkit:setup)."

echo "This stores your signing certificate and App Store Connect key as Actions secrets in $repo."
read -r -p "Path to the exported .p12 file: " p12; p12="${p12/#\~/$HOME}"
[[ -f $p12 ]] || fail "No file at $p12"
read -r -s -p "Its password: " password; echo

# Try the password now, in a throwaway keychain, instead of finding out during a release.
folder=$(mktemp -d); keychain="$folder/check.keychain-db"
trap 'security delete-keychain "$keychain" 2>/dev/null || true; rm -rf "$folder"' EXIT
security create-keychain -p "" "$keychain"
security import "$p12" -k "$keychain" -P "$password" >/dev/null 2>&1 || fail "That password does not open the file. Nothing was stored."
found=$(security find-identity "$keychain")
grep -q "Apple Distribution" <<<"$found" || fail "The file has no Apple Distribution certificate with its private key. Nothing was stored."
if [[ __PLATFORM__ == macos ]]; then
  grep -q "Mac Developer Installer" <<<"$found" || fail "The file has no Mac Installer certificate. Export both together. Nothing was stored."
fi

base64 <"$p12" | gh secret set APPLE_CERT_P12 -R "$repo"
printf %s "$password" | gh secret set APPLE_CERT_PASSWORD -R "$repo"
base64 <"$profile" | gh secret set APPLE_PROFILE -R "$repo"
gh secret set ASC_KEY_P8 -R "$repo" <"$key"
printf %s "$key_id" | gh secret set ASC_KEY_ID -R "$repo"
printf %s "$issuer" | gh secret set ASC_ISSUER_ID -R "$repo"
echo "Done. The .p12 holds your private key: delete $p12 when you no longer need it."
