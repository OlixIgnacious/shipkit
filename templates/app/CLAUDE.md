# __APP_NAME__

__IDEA__

Made with shipkit. `shipkit.json` holds the state and changes only through `/shipkit:status` and the other shipkit commands.

## Read first

- `docs/research.md`: who it is for and what version 1 includes
- `docs/mock/`: the approved screens. The app is built to match them.
- `docs/review-notes.md`: what App Review will be told

## Layout

| Path | What it is |
| --- | --- |
| `App/project.yml` | The project, and the only place the version is written. `__MODULE__.xcodeproj` is generated: never edit or commit it. |
| `App/__MODULE__/` | The app: screens and little else |
| `App/__MODULE__Kit/` | Rules, storage and parsing, with fast tests |
| `scripts/` | `test.sh`, `release.sh`, `setup-secrets.sh`, `icon.sh` |

## Commands

```sh
scripts/test.sh               # every test
scripts/release.sh --check    # unsigned release build
scripts/release.sh --upload   # to TestFlight; only when asked
```

## Rules

- Swift 6 with complete concurrency checking. Screens and their state are `@MainActor`. Use `@Observable`.
- Logic goes in `__MODULE__Kit` with tests. Never skip or weaken a test to make it pass.
- Never overwrite a person's file that could not be read. Never fail silently.
- Every feature works with sample data, because App Review and screenshots depend on it.
- No key or token in the app, ever. Anything secret sits behind a server. What a person signs in with goes in the Keychain.
- A new permission, entitlement, network host or service changes what the app needs and what its privacy policy says. Deal with it
  in the same change.
- Every control has a VoiceOver label. Support Dynamic Type, light and dark, and Reduce Motion. Colour is never the only signal.
- Text goes through the String Catalog. Say only what the app really does.
- Tag, upload, or submit only when asked.
