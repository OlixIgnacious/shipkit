---
name: ship
description: Send a tested build of a shipkit app to TestFlight, through GitHub Actions or from this Mac. Use when asked to release, upload, cut a build or put the app on TestFlight.
---

# Ship to TestFlight

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

Only when the person asks for a release. Finishing a feature is not a request to ship.

1. `S ready ship`. Fix or explain each missing item. Do not work around it.
2. `scripts/test.sh`, then `scripts/release.sh --check`, which makes an unsigned release build and catches problems early.
3. The version is `MARKETING_VERSION` in `App/project.yml`, and nowhere else. The build number is made from the
   date and time, so it always goes up: never set it by hand. Update `CHANGELOG.md`.
4. Ask which way, unless it is already settled:
   - **GitHub:** commit, then push a tag `vX.Y.Z` that matches the version. `testflight.yml` does the rest. Follow it with
     `gh run watch`.
   - **This Mac:** `scripts/release.sh --upload`
5. Judge the upload by the words "UPLOAD SUCCEEDED" or "No errors uploading", not by the exit code alone. Processing at Apple
   then takes a while. Say it is uploaded, not that it is available, until App Store Connect shows it.
6. Ask the person to install it from TestFlight and check: first launch on a clean device, permission prompts, sync, purchases
   and sample data. Sandboxed and production behaviour first shows up here.

A failed upload may still have used its build number. Run the script again a minute later and it picks a new one.
