---
name: setup
description: Collect and test every account, key, certificate and service a shipkit app needs before any code is written, including Apple, GitHub, iCloud, Cloudflare, Supabase and Gemini. Use after research says go, or when something is missing.
---

# Set everything up once

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"` and `A` for
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/asc.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

1. Run `S check`, then `S needs --steps`. Never ask for something a check already found.
2. **Show the whole list once**, grouped: already done; I'll do these; you need to do these. Put slow items first. The person
   should see everything now, even what is only needed at submission.
3. Work through their items **one at a time**, with the exact steps and link. After each, run its check, or ask them to
   confirm and record it with `S done <need> --note "…"`.
4. Do your own items in this order. Each change to an Apple or GitHub account prompts for approval; say what it will do.
   1. `S account --team … --key … --issuer …`, then `A verify` (read only)
   2. `A bundle-id --dry-run`, show it, then `A bundle-id`
   3. The person creates the **app record** on the website, because Apple's API cannot. Then `A app` confirms it exists.
      If the name is taken, choose another now, while it costs nothing.
   4. For iCloud, the person makes the container and attaches it to the bundle ID.
   5. `A profile`, after every capability is on
5. Repository: ask public or private, and explain the cost: macOS builds are free on public repositories, and count ten times
   against the free minutes on private ones (`gha-macos` in claims.md). Releasing from this Mac is always free.
   `release-secrets` can wait until the scaffold exists, or be put off if they release from this Mac.
6. When nothing needed for building is open: `S gate pass setup`. If they want to put something off, say what that risks, then
   `S defer <need> --reason "…"`.

## Rules

- Key files stay where they are. Never open one, print it or ask for its contents.
- The person types bank details, tax forms and passwords themselves. Explain what a field means if asked; do not advise on
  tax.
- Do not add a card to a free service. If one is unavoidable, say which service could bill, and set a cap.
- Ask before installing anything. The iPhone simulator is a download of several GB.
