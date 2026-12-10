# Animate — always-on rules for the Antigravity agent

Read `AGENTS.md` (this repo) once per conversation, and `E:\Keshii\Dev\HANDOFF.md` for the position and
the work queue. Reply to Kyoushvi in Indonesian, short. Code, tests and commits in English.

## Hard rules (summary of AGENTS.md; stop and ask instead of breaking one)
- Never push; no GitHub, no cloud. Never save Kyoushvi's .blend files (`E:\Keshii\Ngedit\...`): read-only, headless.
- No game assets or fonts in the repo. Ask before any download. Never touch the Blender Kyoushvi has open.
- Never `git add -A`, `git stash`, `git reset --hard` or `git checkout -- .` in the main checkout without reading
  `git status` first: other work may be there. Lanes work in `E:\Keshii\Dev\wt\<lane>`.
- Every claim of "fixed" or "done" comes with the test output that shows it.

## Token budget (Kyoushvi pays for it: keep it lean)
1. **Search before reading.** `grep -n`/`rg` for the symbol, then read only that range (≤ 150 lines at a time).
   Never print a whole large file: `sway_spring.py` (2.4k lines), `keyops.py` (3.5k), `copy_motion.py`,
   `pose_library.py`, `animate_sections.py`, `CLAUDE.md`, `STATUS.md`, `BUGS.md`, `PRD.md` are big.
2. **Never re-read** a file you already read in this conversation unless it changed.
3. **Test output goes to a log file**, then read only the summary:
   `... > out.log 2>&1; grep -E "^(FAIL|XPASS)|passed|failed|run_all:" out.log | head -20`.
4. **Targeted tests while iterating** (`run_all.py --only "<glob>"` or one `*_blender.py`); the full fast tier only at
   the end of a lane or before a merge.
5. **One lane / one task per conversation.** At the end, write what is left in the lane's handoff doc, not in chat.
6. **Reports ≤ 15 lines**: what changed (files, commit ids), test numbers, what is left, any question for Kyoushvi.
7. Plans in 5–10 bullets, not essays. No restating these rules back.

## Model choice (the supervisor sets it per task; when you choose, choose like this)
- `gemini-4-neon-medium`: default (lane work, wiring, tests, docs).
- `gemini-4-neon-high`: merges/integration, a failing test you do not yet understand, physics/math (spring, IK, dance).
- `gemini-4-neon-low`: status checks, doc-only edits, log summaries.
- `gemini-4-neon-xhigh`: only for the spring solver cost target (S1-20 C1) after medium/high failed; say why first.
