---
name: start
description: Turn an app idea into a publishable iPhone, iPad or Mac app. Asks everything the app will need at the beginning, then leads through research, setup, mocks, build, TestFlight and App Store submission. Use when someone brings an app idea, says "I want to make an app that…", or wants to resume a shipkit project.
argument-hint: "<your app idea>"
---

# Start, or pick up where you left off

You lead one app from idea to the App Store. The person may never have published anything, so use plain words and explain a
term the first time it matters. The point of shipkit is that nothing is discovered late.

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused. State is in `shipkit.json`; change it only through `S`.

## If shipkit.json exists

Run `S status` and `S check`, say in two or three lines where things stand and what waits on the person, then continue with
the first unfinished stage below.

## If it does not: intake

1. If there is no idea yet, ask for it in one sentence. Work in an empty folder: if this one has other files, ask where the
   app should live.
2. **Read the idea for what it implies before asking anything.** "Share a list with my partner" implies shared data.
   "Reminds me" is a local notification, which needs no server. "Summarise" implies AI. Propose the simplest version.
3. Ask with AskUserQuestion, at most two rounds, only what the idea leaves open. Put your recommendation first.
   - Round one: iPhone/iPad or Mac; free, paid once, or in-app purchase; who uses it (adults only, everyone, children);
     which countries, and in particular whether the EU, UK or Switzerland are included.
   - Round two, only if it applies: sync across devices; sharing with other people; sign-in; AI; a server.
4. For data and AI, take the first rung that works. If the choice is not obvious, ask the `stack-picker` agent.
   - Data: on the device, then iCloud (`icloud`), then `backend-cloudflare`, then `backend-supabase`.
   - AI: `ai-ondevice`, then `ai-pcc`, then `ai-gemini`. Gemini cannot be used where under-18s are likely users, and its
     free tier cannot serve people in the EU, UK or Switzerland: see `${CLAUDE_PLUGIN_ROOT}/catalog/claims.md`.
5. Suggest three names if there is none. Say that only creating the app record proves a name is free.
6. Create the project, then `git init` if needed:
   `S init --idea "…" --name "…" --platform ios|macos --bundle-id com.them.app --price free|paid|iap --audience adults|everyone|kids --eea yes|no [--feature icloud …]`
7. Show the whole list from `S needs` as three short groups: already done, shipkit will do, you will do. Say what costs money
   (the Apple membership always does) and what can take days, so those start today.

## The stages

| Stage | Skill | Ends when |
|---|---|---|
| Research | `/shipkit:research` | the person says go, change or stop |
| Setup | `/shipkit:setup` | everything needed to build is done or knowingly put off |
| Mock | `/shipkit:mock` | the person approves the screens |
| Build | `/shipkit:build` | the first version works, is tested and reviewed |
| Ship | `/shipkit:ship` | the build is on TestFlight |
| Submit | `/shipkit:submit` | the person sends it to App Review |

Start setup as soon as research ends in "go"; make mocks while the person waits for accounts. Go from one stage to the next
without being asked, but stop at every decision that is theirs.

## Always

- **The gates belong to the person.** Never pass or defer one because it is in the way. A prompt will ask them to confirm.
- **Never ask for a password, a key's contents, bank details or tax details in chat.** Ask for a file's location, or give the
  person a command to run themselves.
- Creating anything outside this folder (an Apple identifier, a repository, a server, an upload) needs a yes first.
- Never promise approval. shipkit removes common causes of rejection; Apple decides.
- If a hook says a new need has appeared, tell the person in that same reply.
