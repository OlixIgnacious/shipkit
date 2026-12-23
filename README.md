# shipkit

Give it an app idea. It takes you from there to the App Store, and asks for everything you will need at the beginning, not on
the day you try to publish.

shipkit is a plugin for [Claude Code](https://code.claude.com). It makes iPhone, iPad and Mac apps in SwiftUI.

```
/shipkit:start an app that reminds me to water each plant on its own schedule
```

## What happens

1. **Questions.** One or two short rounds: which device, free or paid, who it is for, which countries.
2. **Research.** What exists already, what it costs, and an honest attempt to talk you out of it. You decide: go, change or stop.
3. **Setup.** One list of every account, key, certificate and service this app needs, with what is already done, what shipkit does and
   what only you can do. Each one is checked.
4. **Mock-ups.** The main screens, light and dark, until you approve them.
5. **Build.** A tested app that matches the mock-ups, reviewed for bugs, privacy and accessibility.
6. **TestFlight.** Push a version tag, or run one script on your Mac.
7. **App Review.** Listing, screenshots and review notes, ready for you to submit.

App code stays locked until you have settled steps 2 to 4, or chosen to put one off. You can stop at any point and come back with
`/shipkit:start`.

## What you need

- A Mac with [Xcode](https://apps.apple.com/app/xcode/id497799835) and Claude Code
- An [Apple Developer membership](https://developer.apple.com/programs/), $99 a year. This is the only cost shipkit cannot avoid.
- A free GitHub account

For everything else it picks the first free option that works: storage on the device, then iCloud, then Cloudflare or Supabase; Apple's
own AI models before Gemini. It tells you about limits and terms that would stop you later. For example, Gemini's free tier cannot
serve an app offered in the EU, UK or Switzerland.

## Install

```sh
claude plugin marketplace add OlixIgnacious/shipkit
claude plugin install shipkit@shipkit
```

Then make an empty folder for your app, run `claude` in it, and type `/shipkit:start` followed by your idea.

## Commands

| Command | What it does |
|---|---|
| `/shipkit:start` | Begin, or continue where you left off |
| `/shipkit:status` | What is done, what is missing, what waits on you |
| `/shipkit:research` · `setup` · `mock` · `build` · `ship` · `submit` | One stage on its own |

## What it will not do

- **Promise approval.** It removes common reasons for rejection. Apple decides.
- **Act for you in public.** Tags, uploads, repositories and changes to your Apple account ask first. You press Submit for Review.
- **Handle your secrets.** Keys stay in their files and are passed by location. You type bank and tax details yourself.
- Build for Android or Windows, or make Mac apps sold outside the App Store.

Its guard rails catch mistakes such as committing a key. They are not a security boundary.

## How far it has been tested

| Part | State |
|---|---|
| Needs list, guard rails | Automated tests |
| App Store Connect client | Reading works against a real account. Making changes is tested only against a stand-in for Apple. |
| Mac template | Builds, passes its tests and makes a release archive |
| iPhone template | Builds and makes a release archive; its app tests have not run on a simulator yet |
| Signing, GitHub workflows, TestFlight upload | **Not yet run for real** |

## Working on shipkit

```sh
tests/run.sh            # seconds
tests/run.sh --apps     # also builds a generated iPhone and Mac app, about a minute
claude plugin validate --strict .
claude --plugin-dir .   # try it without installing
```

| Folder | What it holds |
|---|---|
| `catalog/needs.json` | Everything an app can need, and what triggers it. Start here to add a service. |
| `catalog/claims.md` | Limits, prices and rules, each with a source and the date it was checked |
| `skills/`, `agents/` | The stages, and the specialists they call |
| `scripts/` | State and checks, hooks, App Store Connect. Python 3.9, standard library only. |
| `templates/` | The app and its web pages |

## License

[MIT](LICENSE). The apps you make with shipkit are yours, under any license you like.
