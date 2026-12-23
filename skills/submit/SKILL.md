---
name: submit
description: Prepare and submit a shipkit app to App Review - listing text, screenshots, privacy answers, review notes and recording - and answer a rejection. Use when a TestFlight build is good, or when Apple has replied.
---

# Submit to the App Store

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"` and `A` for
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/asc.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

1. `S ready submit`, then work through what is missing.
2. **Listing:** fill in `docs/listing.md`. Describe only what the build does. No prices, no other platforms, no "best".
3. **Screenshots:** real screens with sample data, never the person's own. Sizes are under `apple-screens-*` in
   `${CLAUDE_PLUGIN_ROOT}/catalog/claims.md`; confirm them in App Store Connect. The first one or two matter most. PNG or JPEG
   without transparency.
4. **Pages:** `S site <folder>` writes the privacy and support pages. They must be live and must match what the app does. Compare
   them with the `hosts` and `features` in `shipkit.json`.
5. **Review notes:** complete `docs/review-notes.md`. Apple often asks a new developer for exactly these answers plus a screen
   recording from launch, so send them the first time.
6. Run the `store-reviewer` agent and fix every likely rejection.
7. `A listing --dry-run` shows the text that would be sent; `A listing` sends it. The person enters screenshots, privacy
   answers, age rating and price on the website, with your answers beside them.
8. **The person presses Submit for Review.** Recommend manual release, so they choose the launch day.

## If Apple rejects it

It is common and rarely final. Read the exact message. Say which guideline, what they want, and whether it needs a new build or
only an answer. Draft the reply for the person to send: polite, specific, answering every point. If Apple is mistaken, say so
with evidence. Add the cause to `docs/review-notes.md` so that it cannot happen twice.
