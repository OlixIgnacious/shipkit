---
name: build
description: Build a shipkit app from its approved mocks, one tested feature at a time, with code review and a first-time-user review. Use once research, setup and mock are settled.
---

# Build version 1

In this text `S` stands for `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/shipkit.py"`. Write the command out in full each
time, one per call: with a shell variable or a loop, anything the person must approve is refused.

1. If a gate is still open, stop and say which. Being asked to build, or told not to ask questions, is not permission to put
   one off.
2. **Scaffold** if there is no `App/` folder: `S scaffold`. Read the new `CLAUDE.md`; it holds the project's rules. Run
   `scripts/test.sh` once, so you start from green.
3. Write `docs/plan.md`: the features from research, each with a line on how you will know it works. Riskiest first.
4. For each feature:
   - logic in the `Kit` package with tests, screens in the app, matching `docs/mock/`
   - `scripts/test.sh`, then run the app and look at it, in light and dark
   - add its data to `SampleData`, so review and screenshots never need real data
   - update `docs/review-notes.md` if a reviewer would need to know about it
   - commit when it works, if the person wants commits
5. When a hook reports a new need or a new host, deal with it now and tell the person.
6. When version 1 is complete, run these agents at the same time and fix what is real:
   - `code-reviewer` on everything
   - `first-time-user`, told only how to open the app
7. Compare each finished screen with its mock and list the differences for the person. Do not hide them.
8. Let the person try it on their own device before moving on to `/shipkit:ship`.

Do not drive the person's mouse or keyboard to test. Use tests, previews and screenshots.
Never weaken, skip or delete a test to make it pass.
