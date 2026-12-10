# Animate: path from 4/10 to 10/10

## (a) Diagnosis: why Kyoushvi rates it 4/10

1. **Tests verify the agent's assumptions, not what Kyoushvi sees.** 27 of 32 Blender tests use toy rigs, only 7 of about 900 checks touch a real character, and all of them run headless, where WuWa meshes evaluate empty (CLAUDE.md:69). Some thresholds simply restate the code's own clamps (smoke_features.py:240 checks `<= 50.5` against MAX_SPRING_ANGLE 50), and no test checks pixels. So "built, tests pass" says nothing about results (MOTION-13, SECONDARY-10, ENG-01, SETUP-06).
2. **Core flows silently destroy work.**
   - Update/Undo Magic restores a whole-action snapshot (magic.py:215-216, 271-279).
   - Walk and Idle clear keys by bare bone-path prefix, so they also wipe lipsync, face and finger keys (walk_generator.py:113, anti_stiff.py:50), and Clear Idle does it over the whole timeline.
   - Update Lipsync re-anchors at the playhead and duplicates the vocal.
   - Ragdoll Clear leaves frozen controls.
   - A second Set Up Character flips fps, colour, world and alpha (isolation_service.py:569, 735-737).
3. **Time is counted in frames while setup forces 60 fps.** Walk runs about 2x too fast, Idle breathes 40 times a minute, and the hair Feel changes with fps (MOTION-03, SECONDARY-03, B-21).
4. **Generators are parameter-driven sine models, not animation.**
   - Walk: no double support, and the feet pop at toe-off and heel strike.
   - Dance: arms stay frozen in IK space. Idle: a mannequin breathing on a perfect loop.
   - Spring: drag on absolute velocity, so hair is either wind-blown or glued to the head.
   - Copy Motion matches bone angles, not contacts, so feet skate.
   - Lipsync closes the lips for one frame. The face is a raw list of 38-235 shape keys.
5. **Everything blocks the UI.**
   - Bakes of 10-80 s run inside execute(), with 0 progress calls and no cancel.
   - Every Motion click auto re-bakes the hair and chest over the whole recorded range.
   - Key removal and insertion cost O(n²) per curve, and Make Spring steps frames with all meshes visible.
   - Full look plays at 4-9 fps.
6. **The deliverable is unfinished.** The MP4 is silent (no audio_codec anywhere). The camera is static, frontal and framed on one frame. There is no song or length management, and the VMD dance import and the camera rig were hidden.
7. **Scope grew without acceptance.** There are about 25 features in 9 sections, hair has 6 switches, and settings live on the scene while results live on each rig. 22 of 28 features have not been tried, and nothing limits work in progress.
8. **There is no release engineering.** The junction loads the live working tree (uncommitted edits were live during this audit), and the version is still 0.1.0. There is no backup, CI, single test command or versioned harness.

## (b) Strategy (opinionated)

- **Freeze features. Fix six shared root causes first, because they produce about 60 % of the findings:**
  1. Key ownership: a ledger, layers and transactions.
  2. A shared time base in seconds.
  3. Settings per rig, not per scene.
  4. Frame loops run as cancellable jobs.
  5. A scene guard around the upstream append.
  6. Outcome tests on real characters, in a windowed Blender.
- **Fix in place:** scene sync, audio and song, Lipsync Update, Ragdoll Clear, texture-limit leak, setup-job timer and undo, report tiers, NTE pre-flight, Jonn default, `.001` shader groups, user camera kept.
- **Redesign:** spring solver and collision; Magic as layers; Idle as a layer that absorbs Magic breathing; Walk from key poses; Copy Motion with an IK contact pass; lipsync timing post-process; a semantic face layer with gaze; Shot camera v2.
- **Cut, hide or merge (D-4):**
  - Merge: Overlap Selected into Magic, Make Chest into Hair & cloth, Make Idle and Magic breathing into one Idle layer.
  - Hide: hair Sway becomes "Breeze" under More.
  - Ragdoll is labelled Beta, and face and hand sliders are built automatically at setup.
  - Fix Textures shows only when something is broken. Jonn is labelled experimental.
- **Add only what the deliverable lacks:** Song slot, camera moves (Follow, push-in, orbit, handheld), exposed VMD and BVH import, expression presets with auto blink and look-at, Back to IK, Preview video, and short templates (last).
- **Sequencing rule:** run Phase 1 on 4-5 shared modules built serially by one agent, then fan out into file-disjoint lanes. Run at most 4 Blender-heavy lanes at once, because the laptop has a 4 GB GPU.

### Lane ownership (parallel-safe groups)

| Group | Owns (exclusive while a row is active) |
|---|---|
| G-core | kyoushvi/__init__.py, results.py, anim_utils.py, new timebase.py, keyops.py, bake.py, jobs.py, character.py, rig_settings.py, migrate.py; activity.py during S1-04 only |
| G-setup | kyoushvi/scene_guard.py, hooks.py, shader_choice.py, look.py, texture_fix.py, texture_search.py, setup_report*.py, setup_audit.py, game_detect.py, plus **all upstream files** (one-line hook edits only) |
| G-spring | sway_spring.py, new spring_solver.py, secondary.py, physics_bones.py, chest_bounce.py |
| G-body | walk_generator.py, anti_stiff.py, bounce.py |
| G-magic | magic.py |
| G-retarget | pose_library.py, copy_motion.py, library_store.py, new motion_import.py |
| G-ragdoll | ragdoll.py |
| G-face | lipsync.py, lyrics.py, vowels.py, face_sliders.py, mouth_shapes.py, mouth_follow.py, eye_gaze.py, slider_home.py, character_profile.py (until E-02), new face_semantic.py |
| G-hands | hand_sliders.py |
| G-shot | shorts_ready.py, shot_extras.py, new song.py, camera_moves.py |
| G-perfmode | performance_mode.py, performance_mode_ui.py, reference.py, new preview_video.py, vram.py |
| G-ui | animate_ui.py, animate_sections.py, activity.py (after S1-04), branding.py, rig_panels.py, ae_curve.py, curve_editor.py, new diagnostics.py, next_step.py, posing.py, ui_style.py, templates.py |
| G-tools | tools/kyoushvi/**, pyproject.toml (ruff, scoped), shared QA library |
| G-docs | docs/kyoushvi/STATUS.md, PRD.md, README fork section, CLAUDE.md (integrator only) |

**Rules:**
- Feature lanes never edit animate_ui.py or animate_sections.py. They expose `draw_<feature>(layout, context)` in their own module, and G-ui wires it in with one line.
- Each row adds its own `tests/kyoushvi/<row-id>_*.py` and `docs/kyoushvi/specs/<row-id>.md`.
- Only the integrator edits STATUS.md and PRD.md, at merge time. This removes the PRD.md merge conflicts (49 of 97 commits touched it).
- Each lane renames the bl_label of its own operators.

Effort: S ≤ 0.5 agent-day, M 1-2 days, L 3-5 days.

## (c) Phases and work items

### Phase 0: Baseline and measurement infrastructure (about 4 agent-days, plus about 3 h of Kyoushvi's time)

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| P0-01 | Build identity, dev/daily split | ENG-07, PRODUCT-18 | setup_wizard/__init__.py (bl_info only), kyoushvi/branding.py, tools/kyoushvi/release.py | bl_info version tracks STATUS and `'blender': (5,2,0)`. release.py runs git archive at HEAD, writes `_build.py` (git describe) and zips to E:/Keshii/Dev/releases. The daily profile installs the zip; the junction moves to a dev profile via BLENDER_USER_CONFIG. | About, Setup Report and debug JSON show the same build id; installing the previous zip rolls back in under 1 minute | S | D-8 | G-tools |
| P0-02 | Off-disk backup | ENG-06 | tools/kyoushvi/backup.ps1 | Nightly `git bundle create <folder>/animate-<date>.bundle --all` plus a copy of the harness scripts, never the game assets. Kyoushvi creates the scheduled task himself. | A clone from the bundle passes the unit tests; the newest bundle is at most 24 h old | S | D-10 | G-tools |
| P0-03 | One command plus merge gate | ENG-04 | tools/kyoushvi/run_all.py, pre_merge.ps1, pyproject.toml | Ruff on kyoushvi and tests only; 8 unittest files; 32 headless scripts, 4 in parallel with a per-process timeout; real-character and render runs serial. JSON summary and one exit code; the hook blocks a merge from a worktree when the run is red. | A deliberately broken test makes the exit code non-zero; the synthetic run finishes in under 10 minutes | M | – | G-tools |
| P0-04 | Harness into the repo | ENG-05 | tools/kyoushvi/harness/** (moved from test-runs) | Assets found through the ANIMATE_ASSETS env var; imports the add-on from its own checkout; runs with `--factory-startup`; stamps HEAD and the Blender version. In gate mode, missing assets or a stale commit is a failure. Re-run all setups on current code. | A report produced from a worktree carries that worktree's commit; removing the assets turns the gate red | M | P0-03 | G-tools |
| P0-05 | Golden suite | MOTION-13, SECONDARY-10, SETUP-06 | tools/kyoushvi/golden/** | A builder script makes 8 characters: Changli, Jinhsi, Carlotta, Yvonne, Laevatain, Nanally, Mint, and the Fluorite→Elyms pair. Scenes at 30 and 60 fps. Clips: walk in place, walk forward, 128 BPM dance, object-mode jump, head-shake step, 10 s lipsync line, Copy Motion pair, plus Kyoushvi's reference clips (D-13). Assets stay outside the repo; manifest hashes are in the repo. | One command rebuilds all goldens from current code | M | P0-04 | G-tools |
| P0-06 | Windowed tier | ENG-V2, UX-15 | tools/kyoushvi/windowed/** | `blender --enable-event-simulate`, temporary user config, region overlap off. Opens each tab at 280 px, takes sidebar snapshots, clicks Make through event_simulate, and reads Playback FPS. | WuWa evaluated meshes have more than 0 vertices; hiding a section fails the tier | L | P0-04 | G-tools |
| P0-07 | Visual review pack | SETUP-06, PRODUCT-07 | tools/kyoushvi/review/** | Per change: contact sheet (front, 3/4, face) and a turntable per character, plus 3 s Material Preview playblasts at 540x960 of each affected feature on 3 reference characters. HTML index with Approve/Reject buttons; ΔE2000 and SSIM against a signed baseline; black/magenta pixel gate. | Kyoushvi reviews one feature in 2 minutes or less; a forced Jonn apply and the current Nanally fail the pixel gate | M | P0-06 | G-tools |
| P0-08 | Benchmarks | PERF-08, ENG-13, PERF-10, SETUP-14 | tools/kyoushvi/bench/** | Windowed, on Changli, Yvonne and Nanally at 450, 900 and 1800 frames: Make Spring ms/frame, auto re-bake, Make Walk click-to-done, Copy Motion ms/frame, sidebar draw ms, Full and Fast fps, setup seconds plus the longest main-thread stall, nvidia-smi VRAM delta, render s/frame. One CSV row per commit. | The CSV is written; an injected 50 ms sleep is flagged | M | P0-06 | G-tools |
| P0-09 | Scene-invariants harness | RELIABILITY-14, MOTION-13 | tools/kyoushvi/qa/invariants.py, tests/kyoushvi/p0_invariants_blender.py | Seed user keys on every control, kyf_ and kyh_ keys, one Euler control, a second rig, a shot background with alpha, 30 fps. Run every Make, Update and Clear and hash all foreign data. Repeat at 24/30/60 fps, after save/reload and after disable/enable; windowed Ctrl+Z checks. | Documented red baseline: MOTION-01/02, RELIABILITY-02/03/06/08/V1/V2 all fail on today's code | M | P0-03 | G-tools |
| P0-10 | Outcome metrics library | ENG-01, MOTION-13, SECONDARY-10 | tools/kyoushvi/qa/metrics.py, tests/kyoushvi/test_p0_metrics.py | DEF-foot skate; foot-speed jumps sampled every 0.25 frame; mesh floor penetration; steps/s and breaths/min; spring step response (Hz, overshoot, settle); jitter ratio; BVH penetration; m/b/p hold frames; fingertip-to-palm distance; safe-zone projection. A lint fails any assertion built from MAX_* or PRESETS constants. | Unit tests on synthetic data pass; today's walk fails the foot-jump and fps-invariance checks | M | P0-03 | G-tools |
| P0-11 | Lipsync ground truth | SECONDARY-09 | tests/kyoushvi/data/lipsync/*.json (labels only), tools/kyoushvi/qa/lipsync_eval.py | 5 stems (D-12), 20-30 s each. The agent pre-labels from lyric alignment; Kyoushvi corrects with the R4 buttons. The report gives frame accuracy, m/b/p recall and onset error. | Baseline numbers for today's code are recorded | M | D-12 | G-face |
| P0-12 | Status truth plus outcome scorecard | ENG-V5, ENG-02, PRODUCT-07, PRODUCT-12 | docs/kyoushvi/STATUS.md, PRD.md §0.1 and §3 | States: built / in trial / failed B-xx / fixed, awaiting re-check / accepted / cut. Only Kyoushvi's message moves a row to accepted. PRD §3 is replaced by this scorecard. A 60-minute session sorts the 54 open items into Accept, Rework or Cut. | F2.3, F2.8, F2.10 and R5 show 'fixed, awaiting re-check'; the walk criterion shows not met | S | – | G-docs |
| P0-13 | Diagnostics | ENG-09, RELIABILITY-16 | kyoushvi/diagnostics.py, activity.py | Copy debug info button: JSON with build id, Blender version, fps, game, rig fingerprint, ky_* settings, ky_made and the last 50 Activity lines with tracebacks. Rotating log under %APPDATA%/animate/logs; Activity cleared on load_post. | A forced exception shows up in the JSON; opening another file empties Activity | S | P0-01 | G-ui |
| P0-14 | End-to-end journey test | PRODUCT-11 | tests/kyoushvi/p0_journey_blender.py | Rip zip → setup → Dance + Lipsync → Shot Ready → 3 s MP4 render. Then probe the sound (samplerate > 0), duration, fps and safe zone. | Expected red on today's code (audio, fps), green after S1-80 and S1-10 | M | P0-04 | G-tools |

**Exit:** run_all is green except the documented red list; bench CSV and review packs exist for all 8 goldens; Kyoushvi has scored the baseline per dimension and supplied the reference clips.

### Phase 1: Stabilization (zero data loss, correct time, nothing frozen); about 1.5 weeks

Do the foundation rows serially in G-core first, then open the lanes in parallel.

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| S1-01 | timebase.py | MOTION-03, RELIABILITY-04, ENG-V1 | kyoushvi/timebase.py | `fps = render.fps / fps_base`; seconds↔frames helpers; conversion for legacy 'frames at 30' values; physics step helpers | Unit tests pass | S | P0-03 | G-core |
| S1-02 | keyops.py: ownership plus fast key IO | MOTION-01, UX-V1, MOTION-07, RELIABILITY-08, PERF-05, RELIABILITY-13, MOTION-V1, RELIABILITY-V3, MOTION-15 | kyoushvi/keyops.py, anim_utils.py | Channelbag lookup through the rig's action_slot. Transform-only matcher (`prefix + '.'`). A ledger on the rig of the exact (path, index, frames) each feature wrote, and `clear_owned()`. `remove(fast=True)` plus one `update()`; foreach_set bulk writes. `switch_hold()` with CONSTANT keys at start-1/start and end/end+1. Curve snapshot and restore for a frame range. | Clear plus rewrite of 584 curves × 1800 keys in under 1 s; keys identical to the old writer; two-slot isolation test | M | S1-01 | G-core |
| S1-03 | bake.py plus jobs.py | PERF-01 (part), PERF-V1, PERF-02, UX-03, RELIABILITY-07, ENG-08, ENG-V4 | kyoushvi/bake.py, kyoushvi/jobs.py | `stepping(scene, rigs)` hides every visible mesh except constraint targets. Frame loops become generators. One modal timer operator runs about 50 ms of work per tick, shows status text and progress, swallows every event except Esc, writes keys only at the end (so Esc discards cleanly), and pushes one undo step when finished. A synchronous path stays for headless tests. | 1800-frame dummy bake: the UI repaints 5 times per second or more; Esc stops within 1 s and every hash is unchanged | M | S1-02 | G-core |
| S1-04 | character.py, failure transaction, poll mixin, safe register | RELIABILITY-05, UX-08, ENG-15, RELIABILITY-09, RELIABILITY-12 | kyoushvi/character.py, kyoushvi/__init__.py, results.py, activity.py | Rig list from the view layer (visible, editable), memoized per redraw. The outermost wrapper catches an exception, restores the keyops snapshot, logs a red ERROR line and returns CANCELLED without calling results.made. Each feature registers inside try/except, with a red line in About on failure. Shared poll with poll_message_set. | A raise injected into make_walk: one ERROR line and an action hash equal to before; a broken register() leaves setup and other sections working | M | S1-02 | G-core |
| S1-05 | Per-rig settings plus schema migration | RELIABILITY-06, UX-V2, ENG-11, MOTION-V5, RELIABILITY-11 | kyoushvi/rig_settings.py, migrate.py, results.py | A PropertyGroup on the rig with ky_schema; scene properties become UI proxies loaded when a character is picked (style enums before sliders). load_post migrates slider paths in every action that targets the rig (the Magic backup included), strip tracking and chest ranges, and logs to Activity. Each lane moves its own properties in its own module. | Two rigs: picking A shows A's values with no false Update; v0.6, v0.7.5 and v0.7.8 fixtures load with 0 broken paths | L | S1-04 | G-core |
| S1-10 | Scene guard on append | SETUP-03, SETUP-07, RELIABILITY-V1, PRODUCT-V1, PERF-06, SETUP-16, SETUP-V2 | kyoushvi/scene_guard.py, isolation_service.py (2 hook lines) | Snapshot fps, colour management, compositor, world, film_transparent and EEVEE shadows/raytracing before sync_scene_environment. If the scene already had a character, restore them and report what was kept, with a 'Use <game> look' button. The first character gets the Shot fps (30). Afterwards, re-apply Look, light direction, Fast preview and Alpha output to the new rig. | Invariants green after adding Yvonne and Nanally to a 30 fps Changli scene; a fresh WuWa setup is 30 fps; the new character gets the tint and the Fast preview modifier | M | S1-04 | G-setup |
| S1-11 | Setup job, undo and post-append audit | RELIABILITY-V5, SETUP-08, PERF-13, ENG-V3 | isolation_service.py (hook lines), setup_report.py, setup_audit.py, texture_utils.py (one print) | Timer state checked with `is_registered`; load_post cancels an orphaned job with an Activity line; undo push 'Set Up Character'; pack only imported_images. A second audit runs in the user's scene (gacha_game, 0x0 images, outlines, light empty) and is merged into the report. Rules for 'Failed to (re)load' and 'Texture unreadable'. | Second setup after a mid-setup file load arrives; a zero-byte PNG produces a warning; a forced append error reports FAILED | M | S1-10 | G-setup |
| S1-12 | Shader and Look correctness | SETUP-02, SETUP-V3 | shader_choice.py, look.py | WuWa default BUILT_IN with Jonn labelled experimental (D-9). Match shader groups by base name (strip `.NNN`); Look loops over every global group the characters use. | Changli + Jinhsi with Night: both faces change by a similar share; a fresh WuWa card shows Gustling | S | – | G-setup |
| S1-20 | Make Spring on shared stepping, one pass | PERF-01, PERF-11, PERF-V4, PERF-V5, SECONDARY-11 | sway_spring.py, secondary.py | Run through bake.stepping and jobs. Hair and clothes in one frame loop, each with its own preset; colliders built once per call. Switched-off parts are skipped and marked stale. One range helper that honours the preview range. | Changli 900 frames, Both, Collide: 30 ms/frame or less; keys identical (Δq < 1e-6) | M | S1-03 | G-spring |
| S1-21 | Stale re-bake plus Sway/Spring conflict | SECONDARY-V2, SECONDARY-08 (interim) | secondary.py, sway_spring.py | Re-bake or clear after every motion Clear. Range = union of the recorded range and the new motion. Make Sway refuses on sprung bones and offers to clear. Skip the re-bake when the motion starts after the recorded range. | Spring 1-100 plus a walk ending at 160 → keys reach 160; Clear Walk → still hair under 1° | S | S1-20 | G-spring |
| S1-30 | Walk/Idle: ownership, seconds, IK/FK, root | MOTION-01, -03, -07, -V1, -V3, RELIABILITY-02, -04, -V3, UX-02 | walk_generator.py, anti_stiff.py | Clear only through the ledger. Idle becomes a COMBINE NLA layer and Clear removes the strip. Cycle, breath and overlap in seconds (D-6). IK/FK through switch_hold; legs snap to IK or refuse with a message. Root left out In Place; Forward follows the posed root facing; Clear restores the root basis and rotation_mode. | Invariants green; Casual walk 105-115 steps/min and Idle 12-18 breaths/min at 24, 30 and 60 fps; a root turned 19° stays unchanged | M | S1-02, S1-05 | G-body |
| S1-31 | Dance strength per rig, leg IK check | MOTION-V5, MOTION-V1 | bounce.py | Strength stored in the rig's record; the chest rebuilds once on drag end (timer); refuse or snap when the legs are FK | Two dancers: changing A leaves B's hash unchanged; slider drag stays above 20 fps; DEF-foot height −2 mm or higher during dips | S | S1-05 | G-body |
| S1-40 | Magic never destroys work | MOTION-02, RELIABILITY-01, -V2, UX-01, SECONDARY-V1 | magic.py | Backup kept as an ID reference (muted NLA track); never `actions.remove` on the user's action. Per-part ledger (breathing NLA; blinks, hair and chest; overlap and easing as per-key deltas). Update rebuilds only changed parts on the current action; Undo reverts only Magic's deltas. A missing backup gives an error plus 'Forget Magic'. Magic's spring is recorded as SPRING. Interim, until this ships: fingerprint check plus a confirm with counts. | Magic → Lipsync → hand key → Strength change → Update: all keys kept; Undo restores the pre-Magic state exactly; a deleted backup loses no action | M | S1-02 | G-magic |
| S1-50 | Copy Motion/library: bulk keys, holds, jobs | MOTION-15, PERF-05, MOTION-V1 | pose_library.py, copy_motion.py | keyops bulk writers with a prebuilt F-curve map; switch_hold for IK/FK; jobs runner; remake_secondary inside a stepping context that hides all characters | 3600 frames Changli→Yvonne in under 30 s, hair excluded; keys identical | S | S1-03 | G-retarget |
| S1-60 | Ragdoll Clear restores, fps-independent | MOTION-V2, MOTION-03 | ragdoll.py | Held controls go in the ragdoll's own REPLACE strip; bulk keys; `substeps_per_frame = round(720/fps)`; blend-out in seconds | Walk → Ragdoll → Clear: hips, neck, shoulder and spine curves identical; deflection within ±5 % at 24 and 60 fps | M | S1-02 | G-ragdoll |
| S1-70 | Lipsync Update and per-rig vocal | RELIABILITY-03, SECONDARY-V5, UX-V4 | lipsync.py | Update uses the recorded start and first clears the previous keys and strip. Vocal, lyrics and strip names live in the rig's record; Remove Vocal acts per rig; warning when two strips of the same file overlap. | Update from frame 90 leaves exactly 1 strip at frame 1; Clear leaves 0 mouth keys; duet A and B stay independent | S | S1-05 | G-face |
| S1-71 | Face slider safety | SETUP-V4, RELIABILITY-08 | face_sliders.py, mouth_shapes.py, character_profile.py (new) | Per-game broken-key list moved into character_profile and excluded from sliders; Clear Face Sliders asks for confirmation with a key count | Nanally and Mint have no kyf_TD_Pout; r4_mouth_blender.py passes | S | – | G-face |
| S1-80 | MP4 with sound plus Song slot | SETUP-04, PRODUCT-01, PRODUCT-04 | shorts_ready.py, shot_extras.py, song.py | AAC 48 kHz 192 kbps stereo, CRF HIGH, preset GOOD. Song slot: add song, frame range = song length, beat source = song. render_init/complete/cancel mute the reference and the vocal stem when a song exists. Dance, Spring and Magic read the song range. | Journey test green: AAC aligned ±1 frame, duration = song ±1 frame | S | – | G-shot |
| S1-81 | Keep the user's camera | SETUP-V1, RELIABILITY-V4, PRODUCT-V3 | shorts_ready.py, shot_extras.py | Store ky_auto_matrix and lens; a camera that differs is the user's, so adapt only lens and shift; 'Camera kept · Reframe' | A moved camera survives 9:16 → 4:5 → 1:1 and a stub batch within 1 mm | S | S1-80 | G-shot |
| S1-90 | Fast preview leaks | SETUP-13, PERF-09, RELIABILITY-10 | performance_mode.py, performance_mode_ui.py | Restore gl_texture_limit in render_init and save_pre and re-apply afterwards; the original value lives in add-on prefs and is reset on load_post, undo_post and unregister. use_lock_interface while the mode is on; snapshot keyed by uuid; viewport raytracing off (measured). | With Limit Textures on, an F12 render matches the mode-off render pixel for pixel; the preference is back after undo or file load | S | – | G-perfmode |
| S1-95 | Destructive-click guards, undo hygiene | UX-07, UX-14, UX-16 | animate_ui.py, animate_sections.py, activity.py | Header X asks for confirmation with counts; ky_tab and ky_character move to the WindowManager; red ERROR level; unique bl_labels (each lane renames its own) | Undo History shows Make Walk / Clear Walk and no Tab entries | S | S1-04 | G-ui |
| S1-99 | hooks.py plus merge of upstream 3.9.0 | ENG-14, ENG-10 | kyoushvi/hooks.py, the 16 upstream files, tools/kyoushvi/upstream_merge.ps1, tests/kyoushvi/test_upstream_contract.py | Move inline fork code into hooks.py. Contract test pins log strings and private imports, and requires every upstream print with fail/error/not found to be classified. Merge the tag into a temporary branch, run the gate plus the golden setups, then fast-forward. | 3.9.0 merged in 1 h or less with a green gate; upstream diff reduced to one-line calls | M | S1-11, P0-05 | G-setup (no other lane touches upstream files meanwhile) |

**Exit:** invariants harness 100 % green; fps invariance within ±2 %; journey test green with audio; the bench shows no block over 2 s without progress; Kyoushvi re-checks B-18 to B-26 and spends 30 minutes freely; RELIABILITY at 7 or higher.

### Phase 2: Result quality; about 3 weeks, lanes in parallel. Each row ships a review pack for Kyoushvi.

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| Q-01 | Walk from key poses | MOTION-04, -08, -09 | walk_generator.py | Contact/down/passing/up poses; stance 0.6 with double support; swing end handles take the stance slope; stride 0.7 × hip height, bob 0.04; keys on whole frames. Style = posture offsets plus timing plus seeded variation. Pelvis rotation from stride; start and stop steps; a COMBINE layer. | Skate under 2 mm; no foot-speed jump over 0.5 cm/frame; 8-12 % double support; blind style ID 80 % or more; Kyoushvi prefers it in an A/B | L | S1-30 | G-body |
| Q-02 | Dance with arms and phrasing | MOTION-05 | bounce.py | hand_ik deltas follow the shoulder displacement plus a lagged sway; A-pose arm drop; downbeat accent; seeded per-bar variation; strip blend in/out; beat taken from the Song slot | Hand-to-shoulder change under 1 cm; no two bars identical; dips within ±1 frame; Kyoushvi 7/10 or more | M | S1-31, S1-80 | G-body |
| Q-03 | Idle with life (absorbs Magic breathing) | MOTION-10, PRODUCT-08 | anti_stiff.py (magic.py removes its breathing: follow-up row in G-magic) | Contrapposto; weight transfers every 4-8 s; look targets every 2-5 s synced with blinks; asymmetric breath; finger noise | Over 10 s: hips shift 2 cm or more, head yaw changes 5° or more at least twice, no exact repeat within 8 s | M | S1-30, D-4 | G-body |
| Q-04 | Magic as real polish | MOTION-11, MOTION-V4 | magic.py | Overlap is a damped lag of the evaluated pose (works for IK and FK), written as a delta layer limited to the range; dense curves are never time-shifted; easing settles motion into stops | IK arms: hand lag of 2 frames or more; copied dance: speed extremes within ±1 frame of the source | M | S1-40 | G-magic |
| Q-05 | Retarget contacts, Back to IK | MOTION-06, PRODUCT-10 | pose_library.py, copy_motion.py | IK goal pass through _Solver after the FK retarget; toes added; output selectable as IK or FK; 'Back to IK (keep pose)' wraps Rigify's own snap; thinned keys by default (D-5) | Changli, Elyms, Yvonne: skate under 1 cm, toes 5 mm or less below the floor, hands on hips within ±1.5 cm, 1 key per 4 frames or fewer within 0.5° | L | S1-50 | G-retarget |
| Q-06 | Bezier-aware key thinning | PERF-12, MOTION-08 | keyops.py | RDP measured against the auto-clamped Bezier reconstruction; quaternion groups share frames; 0.3° / 0.5 mm | 900-frame spring: 5-10x fewer keys with deviation under 0.3° | S | S1-02 | G-core |
| Q-07 | Ragdoll realism | MOTION-12 | ragdoll.py | Asymmetric anatomical ball-joint limits offset by the build pose; legs in group 0 with smaller radii; start pop compensated; feet planted | Start jump under 5 mm; lowest vertex −5 mm or higher; 0 leg-leg intersections in 10 seeded falls | L | S1-60 | G-ragdoll |
| Q-08 | Continuous and range easing | MOTION-14 | ae_curve.py | Speed field; Continuous toggle; Ease range; import one real KyoushviCurve preset | 8 walk keys eased continuously: no zero-speed stop at inner keys; preset within 1 % | S | preset file from Kyoushvi | G-ui |
| Q-10 | Spring solver v2 | SECONDARY-01, -03, -06, -12, -V3 | spring_solver.py (new), sway_spring.py | Presets in Hz, damping ratio and m/s²; fixed 120 Hz substeps that interpolate the body pose; inertia relative to the character centre, using matrix_world; parent-relative rest; gravity applied as a delta from rest; 1 s pre-roll. Chain classes (bangs, side locks, long back hair, ahoge, accessories) scaled by 1/√L, with per-chain overrides; numpy. Accepted on step response, not deviation from rigid. | Response within ±10 % at 24/30/60 fps; Forward walk mean 10° or less with 0 bones at a clamp; head-turn lag 2 frames or more with one overshoot; still pose under 1°; simulation 8 ms/frame or less | L | S1-20 | G-spring |
| Q-11 | Collision v2 | SECONDARY-02, -07, -13, PERF-V2 | spring_solver.py, sway_spring.py | Spherical depth map for the face and torso shells; BVH find_nearest fallback; maximum instead of summed push; colliders iterated 2-3 times with hysteresis; `_smoothed` dropped. Skirts: ring constraints, segment-vs-capsule tests and an outer thigh shell. Breast sphere colliders. | Jitter ratio under 0.85 for 99 % of contact bones; 0 vertices more than 3 mm inside face, torso or thighs (windowed); skirt neighbour spacing within ±25 % | L | Q-10 | G-spring |
| Q-12 | Spring as an additive layer | SECONDARY-08 | sway_spring.py, secondary.py | Spring output in a COMBINE layer over the sampled animated hair pose; Breeze composes on top | A hand-keyed hair flip at 20-30 survives Make Spring plus Update Walk | M | Q-10 | G-spring |
| Q-13 | Chest safety and variety | SECONDARY-14 | chest_bounce.py | Stretch cap of 12 % or less on breast-weighted edges; Softness 2-4 Hz; left/right detune; chest baked before hair everywhere | 4 characters at Strength 3: stretch 12 % or less, peaks 0.5-1 frame apart, no arm intersections in renders | M | – | G-spring |
| Q-14 | Unclassified chains hint | SECONDARY-18 | physics_bones.py | Detect unfiled chain-like deforming bones; header hint plus 'Mark as Hair/Clothes' | Randomly renamed Elyms bones are listed and spring after one click | S | – | G-spring |
| Q-15 | Lipsync timing and loudness | SECONDARY-04, -V4, -17 | lipsync.py, lyrics.py, vowels.py | M/B/P held for max(2 frames, 80 ms); opening shares the lead; audio-only closures on local dips; per-phrase loudness normalisation with vowel-driven openness (±25 % from loudness); English and pinyin tokenizer rules plus skippable tokens; warning when kanji exceed 10 % | On labelled stems: 85 % audio-only, 92 % with lyrics, m/b/p recall 90 % or more at 2 frames or more, onset 0-2 frames lead | M | P0-11, S1-70 | G-face |
| Q-16 | Semantic face layer | SECONDARY-05, -16, PRODUCT-09 | face_semantic.py (new), character_profile.py, eye_gaze.py, mouth_shapes.py | Per-game candidate lists for about 24 controls; 8 full-face expressions; per-game look-at for camera or target; standalone auto blink and saccades; honest consonant tooltips, real keys used where they exist | Contact sheet per game signed off; WuWa→NTE Copy Motion leaves 1 unmatched control or fewer | L | S1-71 | G-face |
| Q-17 | Relaxed hands, real fist | SECONDARY-15 | hand_sliders.py | Relaxed default (Fist 0.2-0.3, pinky curled most); per-finger curl fitted by BVH tip-to-palm distance; Spread reduced by 0.3 × Fist | All 8 characters at Fist 1: tips 1 cm or less from the palm, 0 finger intersections | M | – | G-hands |
| Q-20 | NTE pre-flight plus Repair look | SETUP-01, SETUP-10 | texture_search.py, texture_fix.py | Scan when the folder is picked: list missing body/hair textures and suggest complete outfits; flagged flat-colour stand-ins; Repair look uses the whole-rip index; sibling-outfit borrowing is opt-in with a preview | Nanally and Mint: black/magenta under 2 % of the mask; the report names each stand-in | M | S1-11 | G-setup |
| Q-21 | Report by visible impact | SETUP-09, RELIABILITY-15 | setup_report.py, setup_report_ui.py, setup_audit.py | Tiers: Looks broken / May look different / Info; drop texture warnings that a render compare shows are harmless; Fix count from broken_images(); part names plus Show-me | Changli and Carlotta: SUCCESS with 0 warnings; Nanally: 'Looks broken' naming the meshes | S | S1-11 | G-setup |
| Q-22 | Shot camera v2 | SETUP-05, PRODUCT-05, PRODUCT-V2 | shorts_ready.py, shot_extras.py, camera_moves.py | Frame the union box (DEF bones plus a rest-pose margin) over the range of every in-render character; asymmetric 9:16 safe zone; presets hero/mid/close-up/low 3/4. Moves: push-in, orbit, follow, handheld noise, beat zoom. 'In render: this character / all'; a new character is placed beside the existing ones. | 100 % of frames in the safe zone for Walk Forward, Dance and a 2-character scene; Kyoushvi blind-ranks the new defaults above the old | L | S1-81 | G-shot |
| Q-23 | Line weight on the shot camera | SETUP-11 | shorts_ready.py | Bind the Camera input of every outline modifier in make_shot_ready; thickness per framing after a measurement | Cheek line 1.5-2.5 px at 1080x1920 in Full, Half and Face | S | Q-22 | G-shot |
| Q-24 | Viewport matches render, light for NTE/Endfield | SETUP-12, SETUP-15 | look.py | Full look sets use_compositor CAMERA when a game compositor exists; Glare only after measuring ΔE; Brightness capped at 1.3 and renamed Tint; drive the shader's own light inputs; NTE rim through a Fresnel add | Viewport vs F12 mean ΔE under 2; Nanally Left vs Right differ on more than 20 % of face pixels; rim on 3 % or more of the silhouette | L | S1-12 | G-setup |
| Q-25 | Alpha verified per game | SETUP-16 | shot_extras.py | Alpha PNG rendered per game through its compositor; fork-side node patch if GranTurismoWrapper drops alpha | Kyoushvi: clean matte in AE, no fringe at 400 % | S | S1-10 | G-shot |
| Q-26 | Game detection blocks the launch | SETUP-17 | game_detect.py (picker drawn by G-ui) | When detection fails, a game picker appears before the job starts; .pmx routes to the PMX path | No job starts without a picked game | S | – | G-setup |
| Q-27 | Real motion sources | PRODUCT-06 | motion_import.py (new) | Expose the upstream VMD import as Beta after a golden check; BVH/FBX through the bundled Expy-Kit; a CC0 starter set (no Mixamo redistribution) | VMD and BVH on 3 characters: feet slide 2 cm or less, 80 % or more of face morphs mapped; Kyoushvi accepts one VMD short | L | Q-05 | G-retarget |

**Exit:** all golden metrics green; Kyoushvi rates each feature's review pack 8/10 or higher; baselines re-signed.

### Phase 3: Performance; about 1 week, parallel with the tail of Phase 2

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| X-01 | Partial causal re-bake as a job | PERF-04, ENG-V4 | secondary.py | Re-bake from the motion's first frame minus a lead-in to the end plus a decay tail, one pass for both parts, in the job runner (D-11) | 900-frame shot, Make Walk over 104 frames: 2 s or less to done; hair keys outside the range bitwise unchanged | M | Q-12, S1-03 | G-spring |
| X-02 | Profile Full look, Auto mode, Preview video | PERF-03, PRODUCT-14 | performance_mode*.py, preview_video.py | Profile GN vectors/outlines, shadows, raytracing and compositor separately; viewport-only toggles; Auto switches to Fast during playback and back to Full on stop; one-click 50 % viewport-render MP4 with the song. No rewrite of upstream GN. | Full look 24 fps or more on 3 characters; if profiling shows that is impossible, record the ceiling, require 15 fps or more, and require a 450-frame Preview in 90 s or less; Auto switch under 0.3 s | L | P0-08 | G-perfmode |
| X-03 | Sidebar draw caches | PERF-07, PERF-14 | animate_sections.py, ae_curve.py, rig_panels.py | Per-redraw memo keyed on (rig pointer, ky_made, action pointer, F-curve count); Easing counts only while open, with numpy; rig_panels skips its scan when the count is unchanged | Full Animate redraw 3 ms or less with an 1800-frame spring action | M | S1-04 | G-ui |
| X-03b | Shader-file search cache | PERF-07 | shader_choice.py | Cache find_jonn/find_xiyag per (character path, preference folder) | No disk glob during redraw | S | – | G-setup |
| X-04 | VRAM budget plus Laptop safe | PERF-10, SETUP-14 | vram.py, performance_mode_ui.py | Estimate from used images (width × height × 4 × 1.33) shown in Activity; above 2.5 GB offer the 1K viewport cap and a 256 MB shadow pool; Laptop-safe render preset with measured s/frame | Estimate within 15 % of the nvidia-smi delta; a 15 s 9:16 + 4:5 batch stays under 3.2 GB | M | S1-90 | G-perfmode |
| X-05 | Batch render queue | PERF-V3, SETUP-14 | shot_extras.py | Chain INVOKE renders through render_complete/render_cancel handlers; 'Format 2 of 4' in the status bar; one Esc stops the batch | 3 formats × 450 frames: progress visible, one Esc stops all, finished files remain | M | S1-81 | G-shot |
| X-06 | Reference video proxy | PERF-15 | reference.py | Build a 50 % proxy in the background; proxy_render_size PROXY_50 | Fast preview within 5 % of the no-reference fps | S | – | G-perfmode |
| X-07 | Setup stall | PERF-13 | shader_choice.py | Defer the XIYAG call by one timer tick with a visible 'about 20 s' message | Laevatain: stall messaged; every other stall 2 s or less | S | S1-11 | G-setup |
| X-08 | Budgets become assertions | PERF-08 | tools/kyoushvi/bench | The gate asserts the scorecard budgets; a regression over 20 % fails | Red on a seeded regression | S | X-01…X-07 | G-tools |

**Exit:** every budget green on the RTX 3050.

### Phase 4: UX and information architecture; about 1.5 weeks

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| U-01 | IA mockups and decision | UX-04, UX-05, PRODUCT-08 | specs/U-01.md, windowed mockup screenshots | Two mockups (4 fixed tabs vs 5 task tabs) shown to Kyoushvi | D-7 recorded | S | Phase 2 | G-docs |
| U-02 | Implement the IA | UX-04, UX-05, PRODUCT-08 | animate_ui.py, animate_sections.py | One home per concept; merges and hides per D-4; Ragdoll Beta; 'one main button + More' everywhere | Layout test: 12 controls or fewer per tab and per section; each ky_* drawn in exactly 1 panel; 0 truncated labels at 280 px | L | U-01 | G-ui |
| U-03 | Next-step card, fps first | UX-06, UX-V3, PRODUCT-03 | next_step.py, animate_ui.py | Live checks (song, range, fps chosen, audio, in frame, unsaved) with one-click fixes; asks for fps right after setup | Scripted and unscripted: empty scene to a dancing, lip-synced MP4 in 12 clicks or fewer and 5 minutes or less | M | U-02 | G-ui |
| U-04 | Human names plus glossary | UX-11, UX-13 | character_profile.py, animate_ui.py | Display name from a per-game folder rule, editable; friendly face labels from Q-16; renames: Sway→Breeze/Lean, Feel presets by result | 80 % or more of face sliders mapped; string-table test: no label used for two concepts | M | Q-16 | G-ui |
| U-05 | One keying model | UX-09 | face_sliders.py, hand_sliders.py, mouth_shapes.py | One Auto-key toggle mirrored to Blender's own | A slider change survives a scrub | S | – | G-face, G-hands |
| U-06 | Posing in the tab | UX-12, PRODUCT-10 | posing.py, animate_sections.py | IK/FK switch and snap for the picked rig; Show face keys toggle; Pose Character placed first; Pose Mode pie with 6 actions; Animate menu for F3 search | IK/FK switch without leaving the tab; F3 'Dance' finds Make Dance | M | U-02 | G-ui |
| U-07 | Setup chores automatic | UX-10 | scene_guard.py (post-setup), texture_fix.py | Face and hand sliders built during setup (hands as a job); Fix Textures only when the count is above 0; one 'Upgrade this file' button | A fresh Changli setup has sliders; an R2-era file shows no red Update | M | S1-05 | G-setup |
| U-08 | Render output handling | UX-18 | animate_ui.py | Stills saved automatically; Open Folder and Play buttons; inline 'Save .blend now' | Both buttons open the file | S | – | G-ui |
| U-09 | Style system | UX-17 | ui_style.py | Stale results shown with FILE_REFRESH, not alert red; unique ICONS map; one split constant; logo size is Kyoushvi's call | Screenshot diff; unique-icon test | S | U-02 | G-ui |
| U-10 | Short templates | PRODUCT-03 | templates.py | 4 templates (Dance, Sing, Showcase, Pose reveal) chaining song → motion → face → shot → render | From a set-up character to a draft in 8 clicks or fewer and 60 s or less; Kyoushvi finishes one short per template | M | U-03, Q-22 | G-ui |

**Exit:** Kyoushvi rates the UI 9/10 or higher after a 30-minute unscripted session.

### Phase 5: Engineering, packaging, docs; about 1 week

| ID | Title | Findings | Files owned | Approach | Acceptance check | Eff | Depends | Group |
|---|---|---|---|---|---|---|---|---|
| E-01 | Release pipeline (Extension if D-1/D-8) | ENG-07 | tools/kyoushvi/release.py, CHANGELOG.md, blender_manifest.toml (optional) | Tag `kyoushvi-vX.Y.Z`; CHANGELOG generated from conventional commits; `blender --command extension validate` when packaged as an Extension | A clean profile installs and runs the journey test | M | P0-01 | G-tools |
| E-02 | Character profile consolidation | ENG-03 | character_profile.py plus the modules' name tables | All blink, vowel, chest, hair and body name lists move into the profile; readiness report after setup with red flags; snapshot per golden character | Grep finds name lists only in the profile; readiness snapshot is part of the gate | M | Phase 2 | G-core |
| E-03 | Explicit feature registry | ENG-15 | kyoushvi/__init__.py, activity.py, results.py | register, unregister and after_make hooks; no `__getattribute__` patching; Make operators call the re-bake directly | Grep finds no `__getattribute__` assignment; suite green | M | – | G-core |
| E-04 | Docs | ENG-12, PRODUCT-18 | README (fork part), docs/kyoushvi/PANDUAN.md, ARCHITECTURE.md, GOTCHAS.md, CLAUDE.md | User guide in Indonesian, UI terms in English; CLAUDE.md 6 KB or less, with gotchas moved out and the PRD no longer @-included | A new user reaches a render using PANDUAN.md alone | M | U-02 | G-docs |
| E-05 | Repo hygiene | ENG-16 | .gitignore, README banner | Sparse checkout of upstream docs/src and docs/public; renders/ ignored | Working tree about 95 MB smaller | S | – | G-docs |
| E-06 | After Effects bridge | PRODUCT-16 | shot_extras.py | WAV mixdown plus a markers JSON next to the PNG sequence (D-14) | Lines up within ±1 frame over 15 s in AE | S | S1-80 | G-shot |
| E-07 | Competitor doc by job | PRODUCT-17 | COMPETITOR.md | Compare MMD+VMD and one AI dance tool on minutes to a finished short | Table with measured minutes | S | – | G-docs |
| E-08 | Nightly full run | ENG-04 | tools/kyoushvi/nightly.ps1 | run_all plus golden, bench and review pack every night | A report each morning | S | P0-* | G-tools |

## (d) Verification strategy per phase

- **Phase 0.**
  - The tools are proven by red-on-purpose runs: a broken test, a 50 ms sleep, and removed assets each turn the gate red.
  - Every baseline report is stamped with HEAD.
  - Kyoushvi scores the baseline review pack once, as the reference point.
- **Phase 1.**
  - Automated: the invariants harness is the gate. It covers every Make/Update/Clear × 24/30/60 fps × save/reload × disable/enable, plus windowed Ctrl+Z, and must show 0 foreign-hash changes.
  - The fps-invariance metrics and the journey test (audio, duration, fps) must also pass.
  - Bench: no main-thread block over 2 s without the job runner.
  - Kyoushvi's checklist:
    - re-test B-18 to B-26 on his files;
    - Magic → Lipsync → Update Magic;
    - a second character in a 30 fps Alpha scene;
    - an Esc during a bake;
    - a 15 s MP4 played on his phone.
- **Phase 2.**
  - Every row ships its metric thresholds as headless or windowed tests on the goldens.
  - Each row also ships a review pack: contact sheets, 3 s playblasts on 3 characters, and an A/B against the old output.
  - Kyoushvi approves or rejects in 2 minutes or less per feature, and only his approval moves a STATUS row to accepted.
  - Approved renders become signed baselines, compared by ΔE2000 and SSIM.
  - Lipsync is gated by the labelled-stem report.
- **Phase 3.**
  - The bench CSV must meet the budgets on the RTX 3050 in the windowed tier, and the budgets then become gate assertions.
  - Kyoushvi plays one 30 s shot in Full and in Auto mode and confirms it feels real-time.
- **Phase 4.**
  - Layout tests: control counts, a single home per property, truncation at 280 px, unique labels and icons.
  - Scripted first-run click count.
  - Kyoushvi's 30-minute unscripted session is timed, and he gives a rating.
- **Phase 5.**
  - A clean-profile install from the release runs the journey test.
  - The upstream-merge dry run on the next tag finishes in 1 h or less.
  - A backup restore test passes.
  - Following PANDUAN.md alone gets a new user to a render.

## (e) Risks and upstream-merge policy

**Risks**
- **Kyoushvi's review time is the bottleneck** (about 2-3 h/week). Mitigations: the 2-minute review packs, a WIP limit of 2, and batching approvals weekly.
- **Real-character tests are slow and use the 4 GB GPU.** Real-character and render runs stay serial, at most 4 Blender lanes run at once, and the golden suite runs nightly while synthetic tests run on every merge.
- **Spring v2 may not hit 10 ms/frame in Python.** Keep S1-20's interim budget of 30 ms/frame, profile, and if needed accept a numpy-only solver with the ray-cast version kept as the reference test.
- **Full look at 24 fps may be impossible without rewriting upstream or community GN shaders**, which this plan rules out. The fallback is Auto mode plus Preview video, and the measured ceiling is documented honestly.
- **Layering Walk, Idle and Magic changes old files.** The migrate.py upgrade runs on load, the v0.6-v0.8 fixtures are tested, and old results are converted or kept as baked keys with a note in Activity.
- **Taste mismatch.** No quality row is 'done' without a signed review pack; Kyoushvi's reference clips (D-13) set the targets.
- **Lane conflicts.** Exclusive file ownership, a single integrator for docs, and the UI hook rule. Merges go through run_all in each worktree before the fast-forward.

**Upstream policy**
- Follow upstream release tags only (D-2).
- Upstream files may only contain one-line calls into kyoushvi/hooks.py; all behaviour lives in fork modules (scene_guard restores settings rather than editing upstream logic).
- The merge script merges the tag into a temporary branch, runs the full gate, the golden setup suite and the contract tests, and fast-forwards only when everything is green; otherwise the merge is shelved with notes.
- The merge window is within a week of a tag, never in the middle of a phase. The first merge is 3.9.0 at the end of Phase 1, because it brings WuWa head follow and light-direction fixes.

## (f) What NOT to do

- No new features before the Phase 2 exit, and never more than 2 untried rows afterwards.
- Do not mark anything 'met' or 'checked' from the agent's own run. Only Kyoushvi's message moves a row to accepted.
- Do not write assertions that copy the code's own clamps or constants, and do not use toy-rig timings as acceptance.
- Do not edit upstream behaviour or the upstream/community Geometry Nodes shaders, and do not write own shaders (PRD §6).
- Do not delete user keys by bone or range again. Every write goes through the keyops ledger or a layer, and nothing ever calls `bpy.data.actions.remove` on a user's action.
- Do not add per-frame Python handlers, and do not run bake loops inside execute() for UI paths.
- Do not use Graph Editor bpy.ops (decimate and similar) from feature code (CLAUDE.md rule 3).
- Do not bundle game assets, Mixamo clips or Kyoushvi's songs in the repo. Do not push to GitHub unless Kyoushvi chooses it.
- Do not let agents edit the junction target or the daily profile. Work happens in worktrees, and a release is a zip.
- Do not reorganize the tabs without Kyoushvi's decision from the mockups (D-7). Decided 29 Nov 2026: **B3**, mockup B (five task tabs Character | Body | Face | Polish | Shot) with the B3 refinements in `specs/U-01.md` and `docs/kyoushvi/ui/U-01/B3/`.
- Do not chase public-release polish (Extension conversion, English user docs) before D-1 says public.

### Critical files for implementation
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/anim_utils.py (becomes keyops.py: the ownership ledger and fast key IO)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/sway_spring.py (spring solver, collision, bake loop)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/magic.py (destructive Update/Undo)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/walk_generator.py and anti_stiff.py (prefix-clear data loss, frame-based timing)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/services/isolation/isolation_service.py (append_result / sync_scene_environment hook point for scene_guard)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/results.py and animate_sections.py (scene-vs-rig settings, re-bake wrapper, UI ownership)
- E:/Keshii/Dev/gacha-setup-kyoushvi/setup_wizard/kyoushvi/shorts_ready.py and shot_extras.py (audio, camera, batch render)
