---
name: research
description: Research an app idea before building it. Finds competitors, prices, demand and name clashes, then tries to kill the idea, and ends in go, change or stop. Use after /shipkit:start or when asked whether an app idea is worth building.
---

# Research the idea

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused. Read `shipkit.json` first.

1. Start two agents at the same time, giving each the idea, platform, price, audience and regions:
   - `market-researcher`: what exists, what it costs, what its users complain about, and name clashes.
   - `red-team`: the most likely reason this fails, including rejection by App Review.
   Do not tell either what the other thinks, or what you hope for.
2. If the app has a server or AI, also run `stack-picker` for the cost arithmetic.
3. Check anything surprising yourself. Where the agents disagree, say so instead of averaging them.
4. Write `docs/research.md`, one page:
   - **Verdict:** go, change or stop, with the reason in two sentences
   - **What exists:** three to five apps with price, link, and the complaint this app could answer
   - **Why this one:** one sentence the person could say to a friend
   - **Biggest risk**, and the cheapest way to test it
   - **App Review risk:** which guideline, and how the design avoids it
   - **Name:** clashes found, and what was not checked. This is not a trademark search; say so.
   - **Version 1:** at most five features, and what is left out
   - Sources with dates. Mark anything you could not confirm.
5. Give the verdict first, then ask: go, change something, or stop? A well-argued "stop" is a good result.
6. After their answer: `S gate pass research --note "…"`. If features changed, use `S feature add|remove` or `S set` so the list
   of needs follows, and say what changed.
