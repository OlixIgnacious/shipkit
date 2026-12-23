#!/bin/bash
# Turns one 1024 x 1024 PNG into this app's icon: scripts/icon.sh artwork.png
set -euo pipefail
cd "$(dirname "$0")/.."
source=${1:?usage: scripts/icon.sh artwork.png}
size=$(sips -g pixelWidth -g pixelHeight "$source" | awk '/pixel/{print $2}' | tr '\n' ' ')
[[ $size == "1024 1024 " ]] || { echo "The artwork must be 1024 x 1024, not $size" >&2; exit 1; }
set_folder=App/__MODULE__/Assets.xcassets/AppIcon.appiconset
if [[ __PLATFORM__ == ios ]]; then
  [[ $(sips -g hasAlpha "$source" | awk '/hasAlpha/{print $2}') == no ]] || { echo "An iPhone icon cannot have transparency." >&2; exit 1; }
  cp "$source" "$set_folder/icon-1024.png"
  echo '{ "images" : [ { "filename" : "icon-1024.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" } ], "info" : { "author" : "xcode", "version" : 1 } }' >"$set_folder/Contents.json"
else
  entries=()
  for points in 16 32 128 256 512; do for scale in 1 2; do
    file="icon-${points}@${scale}x.png"
    sips -z $((points * scale)) $((points * scale)) "$source" --out "$set_folder/$file" >/dev/null
    entries+=("{ \"filename\" : \"$file\", \"idiom\" : \"mac\", \"size\" : \"${points}x${points}\", \"scale\" : \"${scale}x\" }")
  done; done
  (IFS=,; echo "{ \"images\" : [ ${entries[*]} ], \"info\" : { \"author\" : \"xcode\", \"version\" : 1 } }") >"$set_folder/Contents.json"
fi
echo "Icon updated."
