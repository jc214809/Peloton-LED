# Roadmap

Planned work. Each item is one branch and one PR into `develop-beta`; delete it when it merges. Every item has a number (renumbered from 1 on 2026-11-13); numbers are labels, not a strict order: see "How the items connect" for what has to come first. A new item takes the next unused number, and numbers are never shifted or reused when an item merges, so "item 12" keeps meaning the same thing.

## How the items connect

```
1 More head-to-head stats ── independent (facts-engine step 1's `period_stats` is built)
2 Journey moments ── after the journey redesign (journey-mile-groups) merges
3 Workout graphs ── research first; builds on `performance_graph` in peloton/stats/summaries.py and the workout pages
4 Name page together facts ── shares figures with item 1 (head to head)
5 Name page facts settings and log fields ── maybe
6 Workout compare: Cardio classes ── unlikely (measured 2026-11-12: too rare to say much); independent
7-18, 20, 21, 24 Ideas (not yet sized) ── 10 trend charts share windows with item 1; 11 yearly goal and 14 weekly recap use `frame_stats`; 9 goes with 3; 24 builds on the challenges page (#114)
25 Coasting between efforts, 26 Sprints under the callout ── after the "missed callout" rule (branch cadence-missed-rule); independent of each other
27 Similar-class figure beside a callout flag ── after cadence-missed-rule; 29 Re-measure the callout bars ── from 2027-02-15
22 Icon touch-ups (by hand) ── independent
30 Weekly goals from Peloton's Activity Goals ── independent; targets only (Peloton's week turns at UTC midnight)
31 Redraw the 64x32 contact sheets ── independent
32 Judge the bike on output against the class plan ── after the missed-callout rule; reshapes 25-27 and the CADENCE/RESISTANCE LOW flags
36 Personal Bests page ── after the PR card's Best Times (#156)
38 Shoutout card ── independent; class captions via the web player's stream steps
```

Suggested order: 1, then the remaining items. Item 1 adds frames to a screen that shares its page time across frames (`peloton/screen_times.py`), so more stats mean a longer minimum page. Icon touch-ups (22) whenever Joel has time.

## Up next

### 1. More stats to compete on in Head to head
The `versus` page (`display/ui/versus_screen.py`) compares two riders on the same three stats every time: this week's workouts, minutes and output (`STATS`, fed by `weekly_rivals` in `peloton_led.py` from `weekly_progress`). Add more things to compete on and rotate through them, so the rivalry has more angles. Candidates, all from the workout log:
- calories
- Strive score (`effort_points`)
- distance (miles or km by `uses_metric`; say which disciplines count, like the journey's)
- active days this week (days with at least one workout)
- PRs this week (`pr_output` / `pr_splits`)
- longest single workout
- one discipline's minutes or count (e.g. strength), changing discipline each pass
- the last 30 days instead of this week, for some or all of the above (rolling, not the calendar month: Joel's preference)

**Chosen layout for 64x64 (mocked up 2026-11-08 with the board's fonts): five rows, each number beside its word.** One line per stat: the left rider's number at the left edge, the word centred on the panel, the right rider's number at the right edge (`5  WORKOUTS  4`, `2,105  CAL  1,480`). Numbers keep today's 5x8 font (`titles`), labels today's tom-thumb (`stats`), the bigger number gold. Rows 9 apart from baseline 20 (20, 29, 38, 47, 56), between the names (baseline 9) and the week strip (rows 60-61). Workouts is always the top row; the other four change every 4 s (`DETAIL_INTERVAL_SECONDS`), so a 12 s page shows 1 + 4 x 3 = 13 slots, more than the candidate list, so some frames can repeat or the page can be shorter.

Layouts tried and rejected:
- Today's stacked rows (label above the two numbers, 15 rows each) fit exactly three; the page is full.
- Four stacked rows at an 11-row pitch: each label sits on the numbers above it.
- Two stats per row (32-pixel cells): only fits in the smallest font, with 16 pixels per number, so `1,234` becomes `1.2K` and labels become `WKTS`/`STRV`/`MI`; with 5x8 numbers `1,2K` runs into `612`.
- Six beside-the-word rows, 8 apart: rows nearly touch and the bottom one sits on the week strip.
- A table (labels left, a column per rider, all tom-thumb, 7 rows) and tug-of-war bars (5 rows, a bar split by share) both work and could be a closing "scoreboard" frame, but everything is in the 3x5 font.

Fitting rules learned from the mock-ups:
- Measure by lit pixels, not `get_text_width`: the advance includes a blank column per character. In 5x8, `2,105` is 25 advance but 24 lit pixels; `1,480` lights 23 starting 1 in. Measuring by advance plus padding wrongly shortened calories to `2.1K`.
- Keep a 1-pixel margin at each panel edge; numbers flush to column 0/63 look clipped.
- Centre the word on the panel (x = 32 minus half its lit width), and only slide it into the gap between the numbers if it would come within 2 pixels of one. Centring in the gap put `KJ` right of centre beside `1,234 ... 612`.
- Fallback when the word doesn't fit, in order: the short label (`OUTPUT KJ` → `KJ`, `CALORIES` → `CAL`, `LONGEST MIN` → `LONG`); 1 pixel of space instead of 2; drop the commas (`9999` lights 19 vs 24); last, `10K`-style numbers. Never draw a row without its word (the mock-up's 9,999 vs 8,888 calories row lost `CAL` entirely).
- Typical weeks need no fallback beyond the short label: with two four-digit numbers there's 15 pixels between them, `CAL` is 11, `KJ` 7, `OUTPUT` 23 (too wide next to `1,234`). `WORKOUTS`, `MINUTES`, `STRIVE`, `MILES`, `ACTIVE DAYS` and `PRS` fit in full beside their usual numbers.

Notes:
- Skip a stat when both riders are 0, or when one rider's log can't supply it (e.g. no heart-rate strap, so no Strive score).
- Decide what crowns the week's leader (`weekly_leader`, the gold trophy): keep it on workouts → minutes → output so it doesn't change from frame to frame (recommended), or give each stat its own marker.
- This changes today's 64x64 page, so its byte-identical check doesn't apply to `versus`; check the other pages are unchanged and preview with `scripts/render_rotation.py --height 64 --rival <cache>`.
- 32 rows keeps one stat at a time (labels and big numbers already rotate there); the page's minimum duration grows with the number of stats shown, so pick a per-pass set there too.
- Optional: a settings-page choice of which stats compete (the Rotation card's Head to head row, or a small section).
- Depends on: nothing. Per-week and per-month figures come from a helper over the workout log in `peloton/workouts/activity.py`, fed via `WorkoutLog.derived` like `streak_week_workouts`; every candidate field is already in the log, so no `LOG_VERSION` bump. The facts engine's step 1 added `period_stats` / `frame_stats` in `peloton/workouts/activity.py` (per-window counts from the log, rolling windows, in `WorkoutLog.derived` as `time_frames`; Joel prefers a rolling 30 days to the calendar month); extend them rather than adding a new pass over the log.

### 2. Journey moments: arrival, turning for home, and the 32-row hand-off
The redesigned journey page (`display/ui/journey_screen.py`, 2026-11-08) opens each step with a fill, a count-up, a pulsing tip and the groups coming in. Joel chose these three for later:
- **Arrival.** Within about 1% of the destination, the bar's end glows gold. The first time the page shows after a leg is finished, a short confetti burst (reuse `celebration_screen`'s confetti) plays before `TRIP n` appears.
- **Turning for home.** The first time the page shows on a new leg, a small arrow sweeps along the bar in the new direction (toward `TO COLUMBUS` on the way home, back out on the next leg).
- **32-row hand-off.** Between the two steps, the orange bar splits in place into the BIKE / WALK/RUN / ROW colours, then the rows fade in, so the split reads as the same miles broken down. Today step 2 starts fresh with its own growing bar.

Notes:
- "The first time after" needs memory across passes: record the last leg shown (`trip`) in the dashboard cache, like `milestone_shown_at` / `acknowledge_milestone`, so a restart doesn't replay it and every pass after doesn't either. Per rider on multi-rider boards.
- Keep each effect inside the step's opening second (`INTRO_SECONDS`), or raise the journey's `least_seconds` for the showing that carries it; a 32-row step must keep at least 3 s still.
- The arrival confetti must stay off the text, like the milestone celebration's.
- Check both boards with `scripts/render_rotation.py` and frame strips (the journey's `frame_times` captures settled frames only); the other pages must stay byte-identical.
- Depends on: the journey redesign (branch `journey-mile-groups`).

### 3. Workout graphs: more of what Peloton records during a class
Peloton records heart rate, output, cadence and more every 5 seconds of a class, and the board draws only one of them. This item is to decide which of the others deserve a graph slide on the workout pages, then build those. Research first: a mock-up of each candidate at 64x64 and 64x32 from the saved real workouts in `perf_graphs/` (91 of them), and Joel picks.

**What the board draws today.** One graph slide per workout: output (W) when the workout has it, otherwise heart rate (BPM), then the heart-rate zones bar. `peloton/stats/summaries.py` `performance_graph` averages the series into 60 columns (`GRAPH_POINTS`, one per pixel column of a 64-px panel) and colours each column by heart-rate zone; `display/ui/last_workout_screen.py` draws it. `rotating_details` appends the slides (`kind`: `graph`, `zones`, `muscles`), each holds `GRAPH_FRAME_EXTRA_SECONDS` longer, and `build_rotation_pages` sizes the page from the same list. Everything else the workout pages show is a number.

**What Peloton sends that isn't a graph yet** (counts are of the 91 saved workouts, in `docs/DATA-POINTS.md` terms):
- Time series, one sample every 5 s: `cadence`, `resistance` and `speed` (bike, 13 workouts); `pace` (tread, 11) and `incline` (treadmill only, 7); `altitude` (outdoor, 3); `stroke_rate` and `split_pace` (row, 13). Heart rate (86) and output (33) are the two already used.
- `splits_data`: per-mile (or per-km) splits with elevation change (21 workouts): bars would show a negative split or a fading pace at a glance.
- `location_data`: GPS coordinates (3, outdoor only): a route outline.
- `segment_list`: the class's own structure (warm-up, climbs, cool-down; 84 workouts), which could shade the graph's background in bands.
- Not useful yet: `target_metrics_performance_data` is empty in all 91 saved workouts, so there is no target range to overlay; check a fresh Power Zone ride before ruling it out.
- Peloton also sends each stat's max, which the board doesn't show except max heart rate (`docs/DATA-POINTS.md`, "The gaps"); a graph's peak can be a caption.

**Candidates**, by equipment:
- Bike: cadence and resistance (the two a rider actually steers), speed; output with class segments shaded.
- Treadmill and outdoor: pace with incline, or elevation profile from altitude; per-mile split bars; the GPS route.
- Row: split per 500 m and stroke rate.
- Heart rate as its own graph on workouts where output is shown (today heart rate only appears as zone colours and the zones bar).

**Decisions to make first.**
- One slide per metric, or one slide that alternates metrics? Each slide adds `GRAPH_FRAME_EXTRA_SECONDS` (a bike page is 38 s today), so several more could make workout pages too long; some of the averages screens (avg cadence, avg resistance) could be replaced by their graph, since it shows the same figure and more.
- Which metric per equipment, and whether `MUSCLE_DISCIPLINES`-style per-discipline lists are the right pattern for choosing.
- 64x32 has half the height (about 15 usable rows with a title and caption), so a graph there may need to drop the zone colouring or the caption.

**Constraints.** 60 columns, no axes (a caption states the peak and unit; labels fit 15 characters of the `stats` font); workouts without a heart-rate monitor or without a series must drop the slide, as they do now (see "Why some workouts lack a stat" in `docs/DATA-POINTS.md`); the downsampling must stay in `peloton/stats/summaries.py` (business logic out of the screen) and be tested with real saved payloads.

**To do the work.** Extend `performance_graph` (or add siblings) to return any named series; add the slide `kind`s to `rotating_details`; drawing in `display/ui/`; update `docs/DATA-POINTS.md` (its "Output / heart-rate graph" row and stats-per-workout table) and the README's workout-page section. Preview with `scripts/render_rotation.py` at both heights; the other pages must stay byte-identical. Depends on: nothing.

A separate, later idea: charts of trends over time from the workout log (workouts per week as bars, this year against last year, the mix of disciplines by month, which weekdays and hours you work out), reusing `peloton/workouts/activity.py` windows the way the heatmap page does. Not part of this item.

### 4. Name page: together facts (was facts-engine step 7)
Facts about both riders on a two-rider board (`TOGETHER` / `31 WORKOUTS`, `BOTH TOOK` an instructor, `SAME CLASS`), from each rider's `period_stats`, shown once a cycle on the rider whose rotation gets `rivals`. Details: `docs/NAME-PAGE-FACTS.md` ("Step 7").
- Depends on: nothing (the facts engine is built). Shares figures with item 1 (Head to head).

### 5. Name page: facts settings and new log fields (maybe; was facts-engine step 8)
Settings-page switches for whole kinds of facts (no comparisons, no events), not one per fact; new log fields (live vs on-demand, class type) only if a fact needs them, with one `LOG_VERSION` bump. Ask before starting.
- Depends on: nothing (the facts engine is built).

### 6. Workout compare: Cardio classes (unlikely, kept; measured 2026-11-12)
Cardio (HIIT, Low Impact, Dance and Family Cardio) is outside workout compare today (`workout_compare.DISCIPLINES`). It has no output, speed, callouts or weights, only heart rate, so the one rule that could apply is the heart-rate effort one (`effort_insight`: Strive per minute against similar classes, "hardest" / "easiest of your last N").

**Status: unlikely, not dropped.** Every Cardio data point Peloton sends was measured on 2026-11-12 and none adds anything over Strive per minute; the limit is how few Cardio classes the riders take (about 10 a year each; none since 2026-09-27 for Joel, 2026-07-20 for Jen), so even the loosened rule would speak about 3 times a year for Joel and once for Jen. Revisit if Cardio becomes a regular part of either rider's week: re-run the counts below first.

Tried as-is on 2026-11-11, re-run 2026-11-12 with the same result (Cardio added to `DISCIPLINES` in a scratch run over the Mac's row stores, last 12 months):

| | Joel | Jen |
|---|---|---|
| Cardio classes | 13 (93 all time) | 11 (41 all time) |
| With Strive | 12 | 11 |
| Would get an insight | 1 (`effort_high`) | 0 |
| `too_few` | 5 | 10 |
| `nothing` | 4 | 1 |
| `freestyle` | 3 | 0 |

Too few peers: "similar" needs the same class type and a length within 30%, and these classes spread over five types (Joel) or several lengths (Jen's are nearly all Low Impact Cardio).

The idea: loosen "similar" for Cardio only, comparing every Cardio class with every other by Strive per minute, any type and length, so each gets "hardest / easiest Cardio class of your last N by heart rate" or an "about your usual effort" line.

The loosened rule, measured 2026-11-12 (each class against the rider's last 12 Cardio classes of any type and length, 365 days, 5 needed): Joel 2 hardest, 1 easiest, 7 about usual (of 10 with Strive); Jen 0 hardest, 1 easiest, 10 about usual. Leaving out warm-ups and classes under 8 minutes, or a two-year window, moves at most one class. Joel's one "easiest" was a 5-minute Family Cardio class: warm-ups and family classes run about 0.4 Strive per minute against 1.1-1.2 for HIIT, so mixed types add noise.

Every other Cardio data point, measured 2026-11-12 over all 134 Cardio workouts (93 Joel, 41 Jen; their performance graphs were fetched into `training-data/` that day, since the sync never asked for them). Correlations are with Strive per minute, Joel / Jen:

| Data point | Present | Verdict |
|---|---|---|
| Heart-rate series (every 5 s), average and peak heart rate | 134/134 | Same signal: average 0.89 / 0.93, peak 0.83 / 0.74. A peak-heart-rate rule gives the same extremes (Joel 2 highest, 1 lowest; Jen none). |
| Time in heart-rate zones 1-4 (zone 5 never appears) | 75 graphs | Same signal: zones 3-4 share 0.87 / 0.94. |
| Calories | 134/134 | No more insights (Joel 1 most, 1 fewest per minute; Jen none). Jen's track heart rate (0.91) and barely the class plan (0.12); Joel's are half heart rate (0.56), half class plan (0.51), and calories per minute per bpm jump by year (0.119 in 2021, 0.092 in 2023, 0.138 in 2024), which looks like changes to his profile weight, not effort. Totals mostly track class length. Calories belong in item 1 (Head to head), where a week of classes smooths the noise. |
| Planned intensity per segment (`intensity_in_mets`) | 127/134 | Weak: 0.43 / 0.19. |
| Class difficulty estimate | 127/134 | Partial (about 0.5): could make a cross-type comparison fairer, but doesn't make insights more frequent. |
| Heart-rate recovery | none | Not measurable: no Cardio class has a cool-down segment (69 are `Warm Up` + `Cardio`, the rest rounds or one block). |
| Class-average zone times (class details' `averages`) | 49 | Unusable: only 16 distinct values across all 3,203 class files, so not per class. |
| Muscle groups | 62/134 | Not a comparison; could feed the muscle-groups page (`MUSCLE_DISCIPLINES`), just as rarely. |

If it's built (the shape that measured best: loosened rule, extremes only):
- Decide first whether an "about your usual" line is worth showing (today `effort_insight` only speaks at the extremes, and the board shows nothing otherwise). It would be the only discipline that speaks when nothing stands out.
- Rules in `peloton/workouts/workout_compare.py` (a Cardio peer rule beside `is_peer`) and `peloton/workouts/workout_insights.py` (`NOUN`, and whatever the "usual" line needs); board wording in `peloton/workouts/insight_lines.board_view` (headline, sentence, `STRIVE PER MIN` bars, footer such as `12 CARDIO CLASSES`). Tests on hand-made rows, plus the real-row fixture if it gains Cardio workouts.
- Board rows: `build_board_rows.py` / `trim_for_board` keep only `DISCIPLINES`, so the boards need a re-push (`scripts/push_workout_rows.sh`) once Cardio is in. No `ROW_VERSION` bump: the rows already carry Strive and length.
- Depends on: nothing.

### 30. Weekly goals from Peloton's own Activity Goals
The Goals page (`display/ui/goal_screen.py`) reads its targets from config (`weekly_goals`: `workouts`, `minutes`, `active_days`; `peloton/config.py` `_validate_weekly_goals`, per-rider override) and works out progress itself (`peloton/feeds/goals.py` `weekly_progress`: local Monday 00:00 to now, completed workouts, minutes from duration, distinct local dates). Peloton's app has its own weekly "Activity Goals" card with the same three goals, so the rider sets them twice.

**The endpoint** (found 2026-11-15 in the members.onepeloton.com `_app` JavaScript bundle, `GetUserGoals`; every `api.onepeloton.com` goal path returns 404): `GET https://progress-tracking.prod.k8s.onepeloton.com/api/users/{user_id}/goals` (`users`, plural). It takes the board's bearer token and `peloton-platform: web`, and returns about 800 bytes:

```json
{"data": {"user_id": "…", "has_goal_inactivity": false, "goals": [
  {"type": "active_days", "target": 5,   "progress": 0, "units": "days",     "frequency": "weekly", "start_date": "2026-11-16", "end_date": "2026-11-22", "status": "active"},
  {"type": "time",        "target": 150, "progress": 0, "units": "minutes",  "frequency": "weekly", "start_date": "2026-11-16", "end_date": "2026-11-22", "status": "active"},
  {"type": "workouts",    "target": 6,   "progress": 0, "units": "workouts", "frequency": "weekly", "start_date": "2026-11-16", "end_date": "2026-11-22", "status": "active"}]}}
```

These were Joel's real targets: 5 days, 2h 30m, 6 workouts. `time` is in minutes, and the dates are the Monday and Sunday of the goal week. There is no percent or badge field: the app's "Completed 0 percent of badge 0" is built from `progress` / `target`.

**Plan.**
- A `get_user_goals(user_id)` in `peloton/api.py` on a `PROGRESS_TRACKING` host constant, like `MEMBERS_SCORE`.
- A parser that validates each goal (known `type`, numeric `target` above 0) and skips the rest.
- Fetch about once an hour (24 calls a day per rider) and cache it in the snapshot.
- Peloton's targets override config `weekly_goals`. Config stays the fallback when the call fails, returns 401/404, or has no goals.
- Keep progress local until it's checked against Peloton's `progress` over a normal week.
- Mock the call in tests, including a bad response, missing fields, an unknown `type` and an empty `goals` list.
- Document the endpoint in `docs/PELOTON-API.md` (it lists the hosts) and `docs/dev/DATA.md`.

**To check first.**
- **The week boundary (settled 2026-11-15).** Peloton's goal week turns over at UTC midnight on Sunday, 7 pm Eastern (8 pm in daylight saving time). At 22:59 and again at 23:11 Eastern on Sunday it returned the week starting 11-16 with progress 0. The web app sends `Peloton-Client-Date: 2026-11-15T23:06:28-05:00` (local time with its offset) and only `Accept-Language` besides; sending that header from the board changed nothing, and Joel's own browser got the same zeros. Also tried at 23:17 and no help: `?timezone=America/New_York`, `?tz=`, `?date=2026-11-15`, `?start_date=2026-11-09` and `?week_start=2026-11-09` all returned the 11-16 week, and `/goals/history` is a 404. The account has no time zone (`/api/me` `locale` is null; settings have none), and the web app's goals page makes only this one call. Joel saw the same zeros in the phone app, so it's Peloton's server: the board's own progress is the right one on Sunday evenings. At 23:20 the header was sent with made-up dates (Friday 2026-11-13 18:00 -05:00, Wednesday 11-11 noon, Friday 23:00 UTC), and every one still returned the 11-16 week, so the server ignores `Peloton-Client-Date` for goals. It's a Peloton defect; the board works around it.
- **Re-check during the week of 2026-11-16, before Sunday 11-22.**
  - On a weekday evening after a workout, call the endpoint and compare its `progress` with the board's `weekly_progress`: active days, minutes and workouts. This shows how Peloton counts.
  - On Sunday 11-22 between 7 pm and midnight Eastern, check whether it still rolls over early, in case Peloton fixed it.
  - Rebuild the probe from the request above: the board's session plus the `progress-tracking` URL, GET only. So the app itself shows 0 every Sunday evening. Take only the targets; keep progress on the board's local Monday-to-Sunday week.
- **How `progress` counts.** Which workouts count toward `time` and `active_days`: duration or active minutes, and whether imported or partner workouts count. Compare with `weekly_progress` and `/api/user/{id}/calendar`, which lists active days by month.
- **What comes back with no goals set,** and for a rider who never set them (try Jen's account).
- **Settings page.** Whether to say "from Peloton" beside the targets, and to stop asking for them when Peloton has them.
- Read only. The board never sets or changes goals.
- Depends on: nothing. Probe scripts and the saved responses from 2026-11-15 were scratch: rebuild the probe from the endpoint above.

## Ideas (not yet sized)

Brainstormed 2026-11-11, after workout insights ran on PelotonPi. Pick one, size it (a short plan in its own `docs/` file if it's big), then move it up to "Up next".

### 7. Workout insights, next steps
- **Seed and switch on every board.** Jen's board (`scripts/push_workout_rows.sh`, then the Workout insights switch); re-push after any `ROW_VERSION` bump.
- **Disciplines version 1 leaves out** (freestyle, stretching, yoga, meditation, cardio): decide which, if any, deserve peers. Measure first, as the bike fill-in did. Cardio was measured on 2026-11-12: unlikely (see item 6, "Workout compare: Cardio classes").
- **Learn from the boards.** The `changed while settling` and `insights changed` log lines were added to find out whether Peloton revises a finished workout; after a couple of weeks of PelotonPi logs, decide whether the settling hour is needed.
- **Walk + Run is split in two.** Jen's Walk + Run classes are logged as `walking` (57) or `running` (52), and peers must share the discipline, so each half compares with only its own. Decide whether a class type that appears under both should count as one.

### 8. Whose data is this? (multi-rider boards)
The username page names the rider, but once it's gone nothing says whose workout, goal, journey or milestone is on screen, which matters most on the pages that show what they did that day. Single-rider boards show nothing extra. Mocked up 2026-11-12 on Jen's real pages (a Tread Bootcamp workout, a goal, the journey) on both boards; Joel kept all five as options, undecided:
- **A. Initial in a corner** (`J` in the rider's colour, top-left): touches TREAD BOOTCAMP and TO COLUMBUS on both boards; hard to read.
- **B. Coloured dot in a corner** (3x3): same collisions as A, and means nothing until the colours are learned.
- **C. Coloured line along the top** (row 0): sits on the journey's and the 64x32 titles' top row; panel edges can look dim or sit under a bezel.
- **D. Coloured line down the left** (column 0). Measured on every page and frame: column 0 is empty everywhere except the 64x64 celebration confetti, so it covers nothing, but it touches Head to head (both boards) and the 64x64 PR star burst (content in column 1), and leaves one dark column beside the workout pages (heart, TREAD BOOTCAMP, stats), the name page, the journey's group squares and the heatmap (content in column 2); goals, countdown, streaks, lifetime and discipline pages have 2+ columns. It also makes centred pages look shifted right, runs into the stale-data clock (bottom-left), and moving content in a column breaks the 64x64 byte-identical rule on about six pages.
- **E. The rider's name over the top for the page's first second** (`JEN` in their colour above a coloured rule, then the page as usual): touches no layout, says the name rather than a colour to learn; hides the page title for about a second.
Open questions whichever is picked: which pages (personal ones: workouts, streaks, goals, journey, lifetime, heatmap, milestones, countdowns; not the name page, Head to head or the logo), every page or the first of each section, and a colour per rider (a setting beside each rider's name, with defaults). Draw it once on top of every page (like the padlock, in `ScreenManager`) so no screen changes. Mock-up script: ask Claude to regenerate (real screens over `cookies-jen-dashboard-cache.json`).

### 9. 64x64: a taller workout graph (was "less padding at the top and bottom")
Surveyed 2026-11-12 on every 64x64 page and frame (Jen's real data plus a Tread Bootcamp workout), blank rows at the top / bottom / biggest gap inside: celebration 3/0/4, workout pages 7/2/5, PR card 1/1/7, name page 8/5/6, streaks 3/4/7, Head to head 2/2/5, Total Workouts 9/8/10, countdown 3/3/6, lifetime 3/0/4, journey 1/3/9, heatmap 3/3/5, weekly goal 4/5/13. Findings:
- Most pages have 1-4 rows, normal margins (and the panel's outer rows can be dim or under a bezel): nothing to gain.
- The name page and Total Workouts have rows to spare, but their text is limited by the width (the name and `2,212` already use the biggest font that fits), so the rows can't make them bigger.
- The workout intro's 7 top rows only appear with one-line titles: they're the room a two-line title (BIKE / BOOTCAMP) uses, and they keep every workout page lined up. Leave them.
- The weekly goal's 13-row gap is around the big number by design (#91).
- **The graph frame has room to grow.** The graph is rows 32-53 (22 rows tall); between the discipline title and the `OUTPUT` / `210W` label there's a blank band of 11 rows with a one-line title (rows 12-22) and 9 with a two-line one (rows 16-24). Moving the label up under the title (and the graph's top with it) gives a graph about 30 rows tall, about a third taller, on both title lengths.

The work: in `display/ui/last_workout_screen.py` the 64-row stats phase places the graph from `mid_y` (`label_y = mid_y - 8`, graph `label_y + 4` to `last_row_y - 2`); give the graph frame its own `label_y` a fixed gap under the title (`block_y`), keeping the heart-rate row at the bottom. Mock up first with a one-line and a two-line title (Tread Bootcamp and Bike Bootcamp) and the heart-rate graph (no output), then Joel picks. The zones and muscles slides can stay where they are, or follow the graph so the slides line up; decide from the mock-ups. Only the 64x64 graph frames change: other pages and frames stay byte-identical; update the README's workout screenshots. 64x32 is unchanged (no spare rows). Depends on: nothing; goes with item 3, "Workout graphs" (more metrics) if both are done.

### 10. Trend charts from the workout log
Already named under item 3 (Workout graphs) as a later idea; make it its own item. Pages from `peloton/workouts/activity.py` windows, like the heatmap: workouts per week as 12 bars, this year against last year by month, discipline mix by month, weekday and hour-of-day pattern. 64x64 first; 64x32 needs one chart per page.

### 11. Yearly goal and pace
`ON PACE FOR 312` / `12 AHEAD OF LAST YEAR`: a yearly workouts (or minutes) target next to the weekly goals, from the log and `comparison_window`. Settings: a field on the Goals card per rider. Fits as a Goals-screen frame or a countdown page.

### 14. Weekly recap
A Monday page (and an optional Pushover) summing last week: workouts, minutes, best output, PRs, goal met or missed, streak. `frame_stats` already has "last week"; mostly a screen plus the Pushover text.

### 15. Weekly insights: looking back over the whole past week
Insights today compare one workout with similar earlier ones. This is the same idea for the week just finished: a page (or two) shown for the first day or two of the new week, then gone. Open-ended on purpose: first look through the data and see what's worth saying, then pick. Starting points:
- Run the checks over each past week of the workout log (`peloton/workouts/activity.py` windows; `frame_stats` already has "this week" and "last week") and the saved rows (`RowStore`), and see which weeks have something to say: more or fewer workouts, minutes or active days than the usual week, a PR, the most output in a week, a new discipline or instructor, a goal met or missed, a streak extended, a quiet week after a busy one.
- The private analysis prototype `weekly.py` (kept outside this repo) already walks the log by Monday week (running minutes and the longest steady stretch by pace); see whether any of its week-level measures are worth a board line.
- Rules only, like workout compare: a small set of findings, at most two or three, each with the figures it compared and a "nothing worth saying" state that shows nothing.
Decide before building: how long it shows (Monday and Tuesday? until the first workout of the week?), where it sits in the rotation, whether it's one page or a card plus bars like workout insights, and a settings switch (default off, like `workout_insights`) plus per-rider choice. Needs the week in the rider's timezone, and a memory of what was shown (like `milestone_shown_at`) so a restart doesn't replay it. Goes with Weekly recap above (the plain totals page and Pushover): decide whether this replaces it or adds the "what stood out" to it. Check both heights with `render_rotation.py`.

### 16. Pushover for the board's own events
`peloton/notify.py` sends token alerts only. Candidates, each rate-limited like those: milestone reached, PR set, streak about to break, data stale for 24 h (the dashboard already counts failures), display not beating `/run/peloton-led/health`. Settings card switches per kind. Compute calls/day before adding any poll (none needed: all from the refresh).

### 17. Settings page: preview of the rotation
Serve the `render_rotation.py` contact sheet from the settings page ("what will my board show"), from the saved config and the cached data, refreshed on save. Runs in the settings service, so check the Pi Zero's memory and render time first; Pillow is already in the venv.

### 18. Live workout
Research: does the API expose an in-progress workout (current output, heart rate, time left)? If so, a page that takes over the rotation while the rider is mid-class. If not, drop the item. Settings: on/off per rider.

### 20. Fitness trend page
The private analysis (kept outside this repo; effort over time by class type, 90 W hold by quarter) suggests a "stronger / flat / weaker than last quarter" page. Only if a measure survives the checks in the README (interval classes dominated the hold figure, so it isn't a fitness number as it stands). Joel decides whether a board should say this at all.

### 21. Housekeeping
- Drop the retired keys (`compact_workout_pages`, `last_workout_duration`, `screen_durations.latest_workouts`, `discipline_milestone_celebrate_within`, `font`) from the loader once every board's config has been saved through the settings page; keep `RETIRED_DISPLAY_KEYS` until then.

### 24. Challenge history: a trophy case
Finished challenges, from `GET /api/user/{user_id}/challenges/past?has_joined=true` (probed by hand on 2026-11-14). Each has the title, start and end, `challenge_type`, the final `current_tier` and `metric_display_value` / `metric_display_unit`. Ideas:
- A medal tally (Gold / Silver / Bronze, plus `Goal` and `2K`-style tiers) as a closing frame on the challenges page.
- Last month's results ("SEPTEMBER: ACTIVITY BRONZE, 12 DAYS").
- Runs of monthly Activity Challenge golds, the best year, and other name-page facts.

What to handle:
- **The whole list every time.** It's about 570 KB for a few hundred challenges going back to 2020, and `limit`, `page` and `start_time` are ignored (no paging: `next`/`previous` are empty). It only changes when a challenge ends, so fetch it once a day and keep a trimmed copy in the cache (title, end, tier, value, unit).
- **Patchy results.** Many are `Unearned` at 0 (joined, nothing counted). Some 2021 ones say `No Tier` (no result stored). Some months have none, so "last month" can be empty. Units come singular and plural (`workout` / `workouts`, `day` / `days`). There's one `community` challenge with the community's total, not the rider's.
- Validate every field read from the cache, as the challenges page does.

Depends on: nothing (the challenges page merged in #114).

### 25. Workout insight: coasting between efforts (bike)
Found 2026-11-15 while defining a missed cadence (log entries of that date in the private analysis README, `../Peloton-Data-Dump/private/README.md`). Joel's real cadence misses are mostly recoveries taken far deeper than the callout, not slow pedalling. An insight could name that directly ("you coasted between efforts: keep the legs at 60-70 rpm in the recoveries") instead of a general CADENCE LOW.

What the data shows (Joel's 34 bike classes with callouts, 2025-11-15 to 2026-11-15, each 5-second reading inside a callout in a work segment; "missed" is the new rule: cadence under the floor and `planned_watts(cadence, resistance)` under `planned_watts(cadence floor, resistance floor)`):
- **Coasting is a large share of his misses.** 39% of his missed readings are under 40 rpm. The median missed reading is 30 rpm under the floor (Jen's: 12 rpm, and only 3% under 40 rpm, so this is Joel's pattern, not hers).
- **Coasting gives up the power.** Coasting readings make about 0.21 of the callout-middle planned watts, against 0.56 for in-range-gear misses and 1.25 for heavy-gear ones.
- **It builds through the ride.** Missed share by quarter of the work: 3% / 6% / 8% / 8% (Jen flat at 7 / 6 / 7 / 7%).
- **Example**, 2026-11-15 20 min 2000s Ride (`26749e7c`): near-stops inside callouts at 9:31 (22 W, 29 rpm), 12:11 (29 W, 23 rpm), 13:11 (24 W, 19 rpm) and 16:16 (11 W, 19 rpm), each between blocks of 260-370 W. Of that ride's held misses (15 s+ at 5+ rpm under), 3 readings were coasting, 30 heavy gear, 15 other.

To decide when building:
- The rule. Candidates: share of work-segment callout time under 40 rpm (or under half the floor); or a count of coasting stretches of 10 s or more. Measure each on both riders' past year with the stored 5-second series, as the missed-cadence rule was, and pick a bar that fires on a sensible share of rides.
- Whether it replaces CADENCE LOW on a ride where most misses are coasting (they share the slot: `MAX_BOARD_INSIGHTS` is 2), or stands as its own code.
- The board wording (15 characters a line in the `stats` font; card plus bars on 64x64, bars plus words on 64x32), and what the bars show (for example, time coasting today against the usual).
- Needs a new row field (coasting share), which is only read for the workout itself, like the callout fields: no `ROW_VERSION` bump.
- Depends on: the missed-callout rule (branch `cadence-missed-rule`).

### 26. Workout insight: sprints under the callout (bike)
Same analysis, 2026-11-15. Jen's clearest pattern: she misses the sprint callouts (cadence floors of 90 rpm or more) a lot more than anything else, all year, without the heavy gear that excuses Joel's. An insight could say "sprints under the callout: spin up to 90+" instead of a general CADENCE LOW.

What the data shows (new missed rule; Jen 67 bike classes with callouts in the past year, Joel 34):
- **Jen:** sprint floors are 8% of her callout time and she misses 39% of it (climbs 4%, flats 4%). Steady across the year: 39% November-April, 38% May-November. Her missed readings sit about 12 rpm under the floor at the resistance floor (+1), so it isn't a gear trade. Fable's count: sprints supply about 42% of each rider's misses. Bike Bootcamps double her overall cadence misses (14% against 6% on rides); not caused by slow starts after floor blocks (0-3 misses in the first 30 s of a bike block).
- **Joel:** sprint floors are 14% of his callout time; he misses 19% of it, down from 23% (November-April) to 8% (May-November). Before the power test he was under 57% of sprint time; most of that was a heavy gear that kept the callout's power.
- **Bootcamps are where it bites (Fable 5.2's review, 2026-11-15).** 7 of Jen's 10 CADENCE LOW rides in the past year are Bike Bootcamps (13 of her 67 bike classes); plain rides fire on 3 of 54. In her bootcamps, callouts with a 90+ rpm floor are missed 33% of the time against 9-11% for the rest. Her cadence flags rise with the callout level (by thirds of rides, lowest to highest: 0 / 3 / 7), not with the class rating. So this item should come before any more tuning of the cadence bar.
- **Example:** on Joel's 2026-11-15 ride, 28 of 34 sprint readings were under the floor (16:37 averaged 72 rpm and 18:39 83 rpm against 90-120), mostly in a heavy gear at or above the callout's power, so the new rule doesn't count most of them.

To decide when building:
- The rule: missed share of sprint-callout time (floor 90+) with a minimum amount of sprint time in the class (short classes have one or two sprints), measured on both riders' past year; a bar that doesn't fire on nearly every ride for Jen.
- Whether it replaces CADENCE LOW when most misses are in sprints, or stands as its own code; how it ranks against the output insight for the two board slots.
- Whether to also say it as progress ("sprints: 8% missed, down from 23%"), which would need a per-rider history like the tough-class usual.
- Wording and bars, both heights. Needs a new row field (sprint missed share), only read for the workout itself: no `ROW_VERSION` bump.
- Depends on: the missed-callout rule (branch `cadence-missed-rule`).

### 27. Callout flags: show the rider's similar-class figure beside it (bike)
CADENCE LOW / RESISTANCE LOW fire on fixed bars (12% / 20% of the work missed; `workout_insights.CADENCE_UNDER_PCT`, `RESISTANCE_UNDER_PCT`). Add, as context only, the rider's usual for similar classes, the way the output insight shows today against the typical: "21% MISSED, YOUR USUAL FOR THIS CLASS 10%". It never decides whether the flag fires.

Why context and not the trigger (Fable 5.2, 2026-11-15, past year, the output insight's own peers via `workout_compare.baseline`, "worse than 80% of peers and 5+ points over their median"):
- Coverage: only 47 of Jen's 67 and 23 of Joel's 34 bike classes have 5 or more scored peers.
- It excuses a habit where it's worst: Jen's 50/50 bootcamps have a resistance peer median of 14-19, so her 2026-11-06 bootcamp at 22% would be silent.
- Without a floor it flags trivia: Joel at 6% and 9% against peer medians of 0 and 1.
- It does catch what a fixed bar can't: Jen's Intervals & Arms rides at 14-18% against her usual 10 for that class.
- A per-rider bar (the rider's worst 10% of their last 20 rides) was also tried and rejected: it changed 7 rides in a year, mostly for the worse (it drifted up after bad stretches; Jen's 21% on 2026-11-13 would have been silent).

To decide when building: show it only with 5+ scored peers; where it goes on the card and bars (the share figure today is one bar; a second "usual" bar like the output insight's), both heights; the Mac text. Needs `target_missed` on the peers, which every row built since branch `cadence-missed-rule` has (the boards' seeded rows don't until a re-push). Depends on: `cadence-missed-rule`.

### 32. Judge the bike on output against the class plan, not cadence and resistance
Joel's words, 2026-11-16, as he said them:

> I just want to add something to the roadmap while I'm thinking about it, but maybe how we should be judging people. Is around are you excelling at increasing your output? And projected output based on the class details versus whatever your getting out of the ride. So do cadence and resistance really matter if the combination of those two things is equal to or greater than the output that Peloton thinks you should be at? Does that make sense on how to add that in as a roadmap item?

In short: what matters is the power, not how the rider made it. A rider who runs a heavier gear at a lower cadence, or the reverse, and still makes the output the callouts ask for, did the class. So judge a bike class on output against what the class planned, and let cadence and resistance speak only when the output fell short.

Two parts:
- **Output against the plan, per class.** The row already has the plan: `bike_plan` turns each callout's cadence and resistance into `planned_watts` through `BIKE_CURVE` (Peloton's power from cadence and resistance), with `planned_watts` (mean) and `planned_watts_high` in `row['plan']`. Compare the rider's actual watts over the same callout seconds (work segments only, as `_callouts` counts them) with the planned watts: "you made 112% of the class's plan". When it's at or over the plan, drop CADENCE LOW / RESISTANCE LOW for that class (or turn them into praise for the trade: "heavy gear, same power"); when it's under, the callout flags explain where the power went.
- **Are you getting better at it?** The rider's share of plan over time, against their own recent bike classes (like `callout_best`'s last 20 rides in 90 days): "best share of plan in 20 rides", or a trend ("up from 94% to 103% over 3 months"). This is the "excelling at increasing your output" side, independent of class length or difficulty, since the plan scales with the class.

Already part-way there: the missed-callout rule (#123) applies the idea per reading (a reading under the range only counts as missed when its `planned_watts` are also under the callout floors'). This item takes it to the whole class and makes it the headline.

To decide when building:
- Plan level: the callout floors, the middle of each range, or the top; and whether non-callout seconds (recoveries, arms, warm-up and cool-down segments) count. Measure each against both riders' past year, as the callout bars were, and see how often a rider beats each.
- How `BIKE_CURVE` holds against real readings at the extremes (very heavy gear, very high cadence), since a heavy-gear rider's actual watts can run above the curve.
- Power Zone classes have no cadence/resistance callouts (zones from FTP); leave them out or plan from the rider's FTP.
- Where it sits beside `output_up` / `output_down` (against similar classes) in `insights()` order and the board's slots; whether it replaces the callout scolds outright or only gates them.
- What it does to items 25-27 (coasting, sprints, similar-class figure): each becomes the reason under a short-of-plan class, not a flag of its own.
- Wording and bars, both heights (`TOP RESISTANCE`-style headlines are 14 characters on 64x32). New row fields (actual callout watts, share of plan) are only read for the workout and its recent rides; check whether the trend needs older rows rebuilt (a `ROW_VERSION` bump and a re-push).
- Depends on: the missed-callout rule (#123, merged); measure before choosing.

### 29. Re-measure the callout bars (from 2027-02-15)
The bars were set on 2026-11-15 from the past year (cadence 12, resistance 20: the 90th percentile of both riders). About 90 days on, re-run the measurement (fires per rider; Jen's resistance median, 14 at the time): step resistance down to 17 by hand when her median is near 10 (in her good quarter, 17 fired on 3 of 13 rides; today it would fire on 10 of her last 36). The scripts were scratch (Fable's `sim.py` / `trend.py`); rebuild them from the private README's 2026-11-15 log entries. Depends on: nothing.

### 31. Redraw the 64x32 contact sheets
`docs/screenshots/64x32/` (`joel-rotation.png`, `jen-rotation.png`, `demo-rotation.png`; `docs/64x32-NOTES.md` points readers to them) was last drawn on 2026-10-18, before the challenges, next-class and Club Peloton pages and the workout insights, so it no longer shows the whole 32-row rotation. Redraw all three with `scripts/render_rotation.py --height 32` (the demo one with `--demo --insights`; Joel's and Jen's from their caches with `--config config.local.json`, never committing the caches), check every page against the 64x64 sheets, and fix anything that looks wrong as its own item. Found 2026-11-15 while redrawing the challenges screenshot. Depends on: nothing.

### 34. Workout insight: running efficiency against your usual (Tread)
Joel's words, 2026-11-22, as he said them:
> I understand the efficiency insight and that it needs more data, so we should add that to the roadmap.

The running-form slide (2026-11-22) shows a Tread run's efficiency score, steps a minute and stride on their own; this would say how the score compares with the rider's usual, like the other workout insights. Needs about five Tread runs per rider first (Joel's first was 2026-11-22; Jen hadn't used the Tread yet). The score is in the performance graph's `running_form_summary` (`docs/dev/DATA.md`, Running form), which the workout log doesn't keep yet: add it to the row (a `ROW_VERSION` bump) before the insight. Only runs scored on the Tread count; walks and the old Bluetooth treadmill have no score. Depends on: enough runs; the row field.

### 35. Workout log: key `pace_plan` by level name (before any pace-plan insight)
`workout_features` records how long a class planned at each pace level, keyed by Peloton's raw level number. The Peloton app's scale ran Recovery -1 to Max 3 (5 levels); the Vision Tread's runs Recovery 0 to Max 6 (7 levels), so the same number means different paces on old and new rows (3 is Max before 2026-11-22, Challenging after). Nothing reads `pace_plan` yet, so nothing is wrong on screen. Key it by the level's name instead, bump `ROW_VERSION` and rebuild the rows (`import_raw`) before anything compares classes by pace plan. `pace_fit` (Peloton's own percentages) is unaffected. Found 2026-11-22. Depends on: nothing; do it with the first feature that reads `pace_plan`.

### 36. Personal Bests page
Joel's words, 2026-11-22, as he said them:
> Also, can we look into other PRs, like mile? Today I had 3 different personal bests. Maybe they're not PRs, but we should maybe create a section for personal bests.

The first half is built: the PR card now lists every record a workout broke, the Tread's and the Row's Best Times included (#156, 2026-11-22). This is the second half, a rotation page of the rider's bests. Mocked with real data the same day (`pb-page.png`, not in the repo): P1 Best Times only (the Tread distances with the date each was set; up to 6 on 64x64, 4 on 64x32, so more take turns), P2 one page per discipline of its output record by class length (up to 7 pages for Joel), P3 the newest bests across everything (compact, but labels like `ROW BC 30` read badly). Recommended P1; Joel hasn't picked. Data: the board reads `/api/user/{id}/personal_records` every refresh (since 2026-11-22, #156), which has both Best Times groups (`running_metric_splits`, `rowing_metric_splits`: `peloton/stats/records.py` `is_best_times_group`), and saves every record, Best Times included (`seconds`, `label`, the `previous` one), in the snapshot's `personal_records`: the page can read that table, no new persisted key. Size it for the longest labels (`HALF MARATHON`, `MARATHON 4:59:59`) on both heights. Depends on: nothing.

### 38. Shoutout card: the instructor called you out in a live class
Joel's words, 2026-12-21 and 2026-12-22, as he said them:
> Is there a way to tell who got called out in the class in the api
>
> Jen got one today in her bike bootcamp
>
> do it

No API field or GraphQL query names who an instructor called out, but the class's closed captions do, and they write a leaderboard name as an `@handle`. Checked on 2026-12-22 on Jen's live 45 min Bootcamp with Jess Sims: at 18:32 the captions read "@<her name>, holy hip-hop, 50 bootcamps, y'all. Congrats on that first official milestone." The steps (from the web player's code, tried once on Joel's account, all 200) are in `docs/PELOTON-API.md`, "Class captions (shoutouts)". Open a stream with `POST /api/ride/{ride}/stream?content_type=video`. Read the signed master manifest and its English `TYPE=SUBTITLES` playlist, then fetch the WebVTT file (one segment, ~57 KB for 45 min). Close the stream with `DELETE /api/stream_history/{id}`. Never call `POST /api/v2/workout`, which starts a workout. A stream counts toward the account's stream limit (error 3032), so it is opened only for a few seconds and retried later when the limit is reached.

Only a class taken live can hold your shoutout; an on-demand replay holds other people's. "Live" here means the workout started 15 minutes before to 10 minutes after the class's `scheduled_start_time`. That was 8 of Joel's 229 classes and 12 of Jen's 521 over the past year, all but one with captions, so about 20 checks a year. The replay posts a few hours after the class (`vod_stream_url` is null until then): ask the class about hourly and give up after a day. That's about 10-15 requests per live class, around 300 a year. Shape, like the Lanebreak stats (`dashboard_lanebreak.py`):
- **API calls** in `peloton/api.py`: open and close a stream, fetch the manifest, playlist and captions.
- **Caption parser** in a stdlib-only `peloton/feeds/` module: match the rider's username loosely (see "Matching" below), and keep the cue, the next one (it usually holds the reason) and the time in class.
- **Dashboard mixin:** cached per workout; never fails a refresh, and a 401 from the main API keeps its usual meaning.
- **Summary key:** `summary['shoutout']`, present only when found, so other summaries and the cache's bytes don't change.
- **The card** (Joel's pick from real-data mock-ups, 2026-12-22): the PR card's entrance (confetti, a megaphone rising in the trophy's place), then the instructor in gold, `SHOUTED / YOU OUT` and `AT 18:32` (time in class) in grey; on 64x32 a 14 px megaphone on the left, the lines beside it. Then the quote, signed: a small quote mark, the caption from the matched name through the next cue, wrapped and centred, the rider's own name in gold, `- JESS SIMS` on the bottom row; no confetti behind it (specks in the 4x6 letters on 32 rows). Quote pages split evenly (7 lines on 32 rows: 3, 2, 2, never an orphan word; a one-page quote doesn't repeat). Card 3 s, each quote page 4 s (Jen's 50 bootcamps: 11 s on 64x64, 15 s on 64x32). Sized for the longest lines on both heights (instructor falls back to the first name: `CHARLOTTE`). Mock-up scripts and the matcher prototype (`sb_matcher.py`): `.claude/previews/sb_*.py` (git-excluded: real lines).
- **How long:** like the PR card's rolling window, but a settings value (Joel, 2026-12-22: "lets let the user define it in the settings... default of 48 hours... because it doesn't happen very often"); shown every pass from its first showing until the window ends, uninterrupted like the PR card. It can only appear once the replay posts, a few hours after the class.
- **Settings page** (Joel, 2026-12-22: "save a section of shoutouts and just put a count of how many shoutouts and what they said, and then also give the user the ability to add more than one username in case they've switched"): a Shoutouts card per rider with the count and one row each (date, instructor, class, time in class, quote); per rider, other usernames to match besides the current one. Open: start at zero, or look back through past live classes once (about 315 for both riders since 2020, 16 retired; one stream each, spread out under the stream limit), which is the only way an old username finds anything.
- **Tests:** no replay yet, no captions, 403 or an expired link, stream limit, name not found, a name only spoken (no `@handle`), several caption segments.

**Matching** (sweep of 2026-12-22): the riders have 315 live classes between them since 2020, 37 of them on a discipline milestone. The 22 live classes of 2026 and the 35 milestone classes were checked, one stream each. 16 of the milestone classes, all from 2020-22, answered `403` with `error_code` 3030 "Content is Not Available": Peloton retired them. Five shoutouts were found, and **only one had the handle written as an `@handle`**. In the other four the captions spelled out what the instructor said, and two came out garbled:
- the handle's letters with a space and its digits split up (shaped like "K Ray, 45, 67" or "Katie, 4, 567" for a made-up `kray4567`);
- sound-alike spellings (shaped like "XXMarkSunX" or "the Mark sun" for a made-up `xxmarksonxx`).

A plain `@handle` match finds 1 in 5. So the parser matches:
- the handle's letters with any spaces or punctuation between them;
- its digits in any grouping, near a letters match;
- a near spelling of the letters part.

A stdlib prototype (difflib, 2026-12-22, 42 caption files) found all five with these rules: an exact `@handle`; the whole handle spelled out (8+ letters); the digits in any grouping right after a word sharing the handle's first letter (`Jamie, 7, 690`); a near spelling (ratio 0.8+, 5+ letters, `XX`/`X` decorations stripped) only when the class's milestone number is in that cue or the next. Without the milestone rule, `Jill` matched `jmill` and `Kelly Clarkson` a made-up `xxmarksonxx`; with it, no false hits for six handles across all 42 files. So a misspelled shoutout in a non-milestone class is missed on purpose. It needs tests that catch all five without matching other members' names nearby that share the rider's first name or part of the handle. The milestone or reason is usually in the same cue ("200 walks", "knocking out 100 bootcamps"), but not always: Cody read one off a list with no reason. The real lines name the riders, so they stay out of the public repo, in a gitignored fixture like `tests/fixtures/workout_compare/real-rows.json`. Committed tests use made-up names shaped the same way.

Not covered: shoutouts said aloud by first name and city alone ("Becca Boo in Palm Harbor, Florida"). Matching first name plus city might catch them, but could misfire. Risk: these are the website player's steps, not a published API, so they can change without notice. Any failure just means no card. Depends on: nothing.

## Joel, by hand

### 22. Touch up the discipline icons
Some of the 26x24 discipline icons (`DISCIPLINE_ICON_ROWS` in `display/ui/discipline_icons.py`, rasterized from the supplied SVGs) need pixel-level touch-ups. Joel will edit these by hand: each icon is a grid of `#`/`.` strings, so it's hand-editable.
- Preview with `scripts/render_rotation.py --height 64` and `--height 32` after each edit.
- Depends on: nothing.

## If it ever happens

### 23. Updater: git run as root in the user's checkout
Not a task now. Lightning Lane LED's updater hit it (PR #214 there, `self_update/board.py`); this repo's can't, because `peloton-install.sh` never runs git in the checkout or edits a tracked file (it only reads `$SOURCE_DIR` and copies into `/opt/peloton-led`). If the installer ever does either, two things go wrong on a board:
- `self_update` runs the installer as root from systemd, with no `SUDO_UID` (which a hand `sudo` sets, and git takes as the reason to trust the checkout). A `git` call in it fails with "detected dubious ownership" and exits 128, so the update fails.
- A tracked file the installer edited (Lightning Lane's put a shebang on `disney.py`) stays dirty when the install dies, so the rollback's `git checkout` refuses to overwrite it, and the board is stuck half-updated.

The fix there, to copy: `Board.install` passes `SUDO_UID`, `SUDO_GID` and `SUDO_USER` of the checkout's owner in `env` (still root), and `Board.checkout` first discards the file's change when the whole diff is the installer's added line. Add a test for each. Better still: don't write to the checkout at all.
