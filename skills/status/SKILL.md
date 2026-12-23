---
name: status
description: Show where a shipkit app stands, what is finished, what is missing and what waits on the person. Use for "where are we", "what's left" or "am I ready to ship".
---

# Status

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

1. Run `S check`, `S status` and `S needs`. If there is no project, say so and point to `/shipkit:start`.
2. Answer in this order, briefly: the stage, what the person must do next (slow things first), what shipkit will do next.
3. If they ask how to do something, run `S needs --steps` and give only that item's steps and link.
4. When the person says they finished something that has no automatic check, record it: `S done <need> --note "…"`.
   Do not record something as done on a guess.
5. Run `S facts`. If a stale fact matters to this app, check its source now and update the row in the app's notes.
