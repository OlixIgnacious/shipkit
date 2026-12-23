---
name: mock
description: Design the main screens of a shipkit app as pictures the person can approve before any code exists, in light and dark. Use after research, or when a screen needs a redesign.
---

# Mock the app first

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

1. Read `docs/research.md` and `shipkit.json`. Ask for one or two apps whose look they like. Learn from references; never copy
   artwork.
2. Give the `designer` agent the features, platform, audience and references. Ask for **two clearly different directions** of the
   main screen, not two shades of one idea.
3. Look at the rendered images yourself before showing anything. If you can name a flaw, send it back.
4. Show both, say which you recommend and why, and let the person choose or combine.
5. Expand the chosen one to every screen in version 1: first launch, main screen, empty state, one error, settings, and any
   consent or purchase screen. Light and dark. Ask for changes until they are happy.
6. Save in `docs/mock/`, with a `design.md` holding colours, type, spacing and the reason behind each choice. The app is built
   to match these files.
7. Ask plainly whether they approve. Then `S gate pass mock --note "…"`. Redesigning later is fine: `S gate reopen mock`.
