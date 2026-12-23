# Peloton LED Dashboard

![Peloton LED](docs/logo.png)

![Tests](https://github.com/jc214809/Peloton-LED/actions/workflows/tests.yml/badge.svg) [![codecov](https://codecov.io/gh/jc214809/Peloton-LED/graph/badge.svg)](https://codecov.io/gh/jc214809/Peloton-LED)

A Python dashboard for a Raspberry Pi RGB LED matrix (64×64 or 64×32), with a desktop browser emulator. It shows every completed workout from your latest active day (with personal-record celebrations and optional insights against your similar workouts), your name with rotating highlights, streaks, a household head-to-head, lifetime counts by discipline, milestone countdowns and celebrations, your lifetime miles as a trip, a 12-week heatmap, weekly goals, your progress in Peloton challenges, the next live class you booked and your Club Peloton level. Each board has a settings page and updates itself.

## Setup

Quick start for local development:

```bash
git clone https://github.com/jc214809/Peloton-LED.git
cd Peloton-LED
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp config.json-example config.json
# Runs in the foreground at http://localhost:8888 — Ctrl+C to stop
python peloton_led.py --emulated
```

Run commands from the project directory. The default panel is 64×64. The browser emulator is available at http://localhost:8888 while running; its settings are in `emulator_config.json`.

### Running on your Mac with real data

`config.json` is the Pi's config (token and cache paths under `/var/lib/peloton-led`, which a Mac doesn't have), so run locally against a separate `config.local.json`. It is gitignored like `config.json`.

1. Log in once per rider (opens a browser; saves the token plus a refresh token beside it):
   ```bash
   python3 scripts/refresh_cookies.py --cookies cookies-joel.txt --no-headless
   ```
   Check it with `--status` or `--verify-only`. Keep these tokens on the Mac: Auth0 refresh tokens are single-use, so a board gets its own login from `scripts/seed_board.sh user@board`, never a copy of these.
2. Copy `config.json` to `config.local.json` and change each rider's `token_path` and `cache_path` to repo-relative files (`cookies-joel.txt`, `cookies-joel-dashboard-cache.json`), the `display.cache_path` to `dashboard-cache.json`, and remove `matrix.gpio_mapping`.
3. Run it, then open http://localhost:8888 (the VS Code "Peloton LED Emulator" launch entries pass `--config` for you, and first run the "Refresh Peloton tokens" task, `scripts/refresh_cookies.py --ensure --all-users --config config.local.json`, which renews any rider's token that is rejected or within 12 hours of expiry):
   ```bash
   ./peloton_led.py --emulated --config config.local.json   # add --led-rows 64 for the 64-row view
   ```

The first run downloads each rider's full workout history in the background, so the name page shows few facts until it finishes. To preview the whole rotation as a picture instead: `python scripts/render_rotation.py --height 64 --cache cookies-joel-dashboard-cache.json --config config.local.json --out /tmp/joel-64.png`.

For every install option — the full `peloton_led.py` flag reference, getting a Peloton access token, the Raspberry Pi managed installation (`peloton-install.sh` and its flags, directory layout, automatic token renewal), upgrading, uninstalling, and troubleshooting — see the **[Installation Guide](docs/install.md)**.

## Authentication

Despite its name, `cookies.txt` contains a bearer access token, not a cookie export. See the [Installation Guide](docs/install.md#getting-a-peloton-token) for how to generate one.

An **amber padlock in the bottom-right** means the token is missing, empty, unreadable, or rejected with HTTP 401, or that the hourly renewal job found the rider needs a fresh login (for example Peloton rejected the refresh token). In that last case the current token still works for a while and data keeps updating; the padlock is the early warning. Refresh the token file and the running display automatically reloads it. It checks for file changes approximately once per second between requests. Network errors alone do not trigger the padlock.

## Refresh behavior

- Overview totals and your newest workouts refresh in the background every **300 seconds** by default, measured after the previous successful refresh finishes. A normal refresh is 2 API calls (overview plus the newest 20 workouts, about 0.3 MB); the profile is read at startup and then once a day.
- **Workout log.** Each rider has a log of every workout (`<cache name>.workouts.json` beside the cache, about 1 MB for 2,000 workouts) holding only what the screens need: no bios, images or profile details. The first time a rider is seen, the board downloads the full history into it in batches of 100 (`history_batch_size`), about one a second, in the background: the latest workout, totals and streaks show within seconds; instructor and journey figures appear when the download finishes. Progress is saved after every batch, so an interrupted download resumes. After that, each refresh merges the newest workouts by workout ID, so finished, edited and repeated workouts are never double counted, and instructor counts, journey miles and "this week" are recomputed from the log (changing the journey `start_date` costs no downloads).
- **Self-check.** Every refresh compares the log with Peloton's own workout count. If they disagree three refreshes in a row, the board walks the full history again (at most once a day, and inside `refresh_schedule` quiet hours if you set them), adding anything missing and dropping workouts deleted in Peloton. Mismatches and repairs are logged.
- New data becomes visible on the next screen rotation. Authentication indicator changes can repaint the current screen.
- Performance data is held in a bounded in-memory LRU cache keyed by workout ID. Workouts less than one hour old are fetched each refresh to allow metrics to settle; changed workout metadata and missing performance data also cause a refetch.
- Rendering does not make API calls. Slow requests do not pause screen rotation.
- Each atomic snapshot includes connection state, refresh progress, last attempt/success times, refresh duration, next scheduled attempt, a sanitized error type, and a generation counter.
- Network failures preserve the previous successful snapshot in memory and retry after 15, 30, 60 seconds, etc., up to the configured interval. Rate-limit `Retry-After` values can extend that delay.
- A rejected token pauses further requests until the token file changes.
- The last successful display snapshot is saved atomically in `dashboard-cache.json` beside the token by default, with owner-only permissions. It is loaded before the first network request after a restart. Only the profile fields the board uses are kept (ID, username, timezone, unit system, the date the account was made).
- A **blue clock in the bottom-left** appears after three consecutive refresh failures and means the board is showing saved data. The first two failures remain quiet, and any successful refresh resets the counter and clears the clock. Corrupt, incomplete, and unsupported cache files are ignored safely.

Override the interval:

```bash
python peloton_led.py --emulated --refresh-interval 300
```

## Screens and rotation

The board shows the logo at start-up and between riders, and loops through the sections listed in `display.rotation`, in that order, forever. Each section is one or more screens. A section with nothing to show is skipped for that pass; for example, `streaks` is skipped while you have no weekly or daily streak. Leave a section out of `rotation` to hide it.

Default order:

```json
"rotation": ["latest_workouts", "username", "streaks", "versus", "total_workouts",
             "next_milestone", "lifetime", "journey", "heatmap",
             "milestones", "goals", "challenges", "next_class", "club"]
```

| Section | What it shows | Shown when | Time on screen |
|---|---|---|---|
| [`latest_workouts`](#latest_workouts--last-active-days-workouts) | Every workout from your most recent active day, then a PR celebration after a record-setting one and a shoutout card when an instructor called you out in a live class; optionally insights comparing it with your similar workouts | Always (a status screen stands in when there's no workout data) | `last_workout_detail_interval` × (1 + number of stats), plus 1 s each for the graph, zone bar and each insight frame, per workout; then the PR card when there is one |
| [`username`](#username--rider-name-and-highlights) | Your name over rotating highlights: total workouts, the two most interesting facts right now, then an instructor top 3 | Always | `duration`, shared by the highlights (at least 5 s each) |
| [`streaks`](#streaks--weekly-and-daily-streaks) | Current weekly streak and your best, or your daily streak on alternate passes; or a weekend reminder when this week has no workout yet | Weekly streak above 0 or daily streak of 2+ days | `overview_duration` |
| [`versus`](#versus--household-head-to-head) | Two riders side by side for this week | 2+ riders configured under `users` | `overview_duration` (64×32: shared by its 3 stats, at least 12 s) |
| [`total_workouts`](#total_workouts--lifetime-total) | Lifetime total workout count | Profile totals available | Same as `lifetime` (at least 5 s) |
| [`next_milestone`](#next_milestone--countdown-to-the-next-milestone) | A countdown to your next milestone, all workouts' or a discipline's (`4 TO GO / TILL YOUR / 500TH / STRENGTH`), closest first | Something is within 5 workouts of its milestone | `overview_duration` per page (up to 3) |
| [`lifetime`](#lifetime--per-discipline-totals) | Every discipline's lifetime count, with icons | Profile totals available | `overview_duration` per page (at least 5 s) |
| [`journey`](#journey--lifetime-miles-as-a-trip) | Lifetime miles as a trip between two places, split into bike, walk/run and row | Some distance has been tallied | `overview_duration` |
| [`heatmap`](#heatmap--last-12-weeks) | One cell per day for the last 12 weeks, shaded by minutes | The full history is in the workout log and has a workout in those weeks | `overview_duration` |
| [`milestones`](#milestones--milestone-celebration) | A trophy and confetti for a lifetime milestone you just reached (all workouts, or one discipline's), ahead of the rest of the rotation | A milestone is reached, until midnight on the day it first shows | `overview_duration` (at least 5.8 s) |
| [`goals`](#goals--weekly-goals) | Progress bar toward each weekly goal | `weekly_goals.workouts`, `.minutes` or `.active_days` is above 0 | `overview_duration` per goal |
| [`challenges`](#challenges--peloton-challenges) | Each Peloton challenge you joined: your number and how far to its next tier, or the top tier you earned | A challenge is running and has some progress | `overview_duration` per challenge |
| [`next_class`](#next_class--next-booked-class) | The next live or encore class you booked: the time (a countdown in the last hour), the day, the class and the instructor | A class is booked, until 10 minutes after its start | `overview_duration` |
| [`club`](#club--club-peloton-level-and-points) | Your Club Peloton level as a gem, your points, a bar across the tier and how far to the next level | Peloton has a Club Peloton score for you (the level alone until the first one arrives) | `overview_duration` |

Any section's time can be overridden with `screen_durations.<section>`. A time is never `0`: to hide a section, leave it out of `rotation` (the settings page's Show switch). An older config's `0` still loads: the board treats it as switched off (that section leaves `rotation`, and a `0` fallback such as `overview_duration` switches off the sections using it) and logs what it did; saving the settings page writes it that way. Where a page has several frames (`username`'s highlights, `versus` on 64×32), more time makes each frame stay up longer instead of starting over. The one exception is `total_workouts`: it has no key of its own and follows `screen_durations.lifetime`, so the two stay in step.

**About the screenshots.** Every image below is real data from a two-rider household, rendered by the app's own screen code. The top row is a 64×64 panel and the bottom row is 64×32. Animated screens are shown as a strip of frames, left to right, in the order they appear. Jen is the featured rider and Joel is her rival on the versus screen. Sample settings: `weekly_goals` 3 workouts / 300 minutes, `milestones` `[250, 500, 1000, 2000]`.

Data refreshes in the background (see [Refresh behavior](#refresh-behavior)), but each pass through the rotation uses one consistent snapshot. New workouts and totals appear at the start of the next pass. The login padlock is the one exception: it can appear or disappear mid-screen.

### Logo

![Logo](docs/screenshots/rotation/logo.png)

Shown at launch for `logo_duration` seconds (default 5), then again before each rider's rotation (once per cycle on a single-rider board; not straight after the launch logo). `show_logo: false` turns off both (the settings page's *Show the logo* switch; an older `logo_duration: 0` loads as that). It is the red Peloton mark, PELOTON, a bar in the five heart-rate zone colours, and LED. A 64x64 panel stacks them; a 64x32 panel puts the mark on the left and the rest beside it. The board draws it in its own pixel font, so it needs no image file. Set `logo_path` to show an image file instead; if that file is missing, the built-in logo is shown. The settings page's icons (page header, browser tab, phone home screen) are the same mark and zone bar. `python scripts/render_logo.py` redraws this screenshot and the wordmark at the top of this README.

### `latest_workouts` — last active day's workouts

One screen per completed workout on your **most recent active day**, newest first. That means the newest calendar date (in your timezone) with at least one completed workout. If you worked out today, you see today's workouts; if your last workout was a week ago, you see that whole day. In-progress workouts are left out, and so are workouts under a minute (a start tapped by accident), which still count in your totals and streaks. A day whose only workout is under a minute doesn't count as your latest day.

The intro shows the title without the length Peloton puts at its front, since the length is shown above it: "60 min 11 sec Just Walk" shows as 60 MIN / Just Walk. Class-free workouts (Just Walk, Just Ride, free outdoor sessions) have no instructor, so none is shown.

Each screen opens with an **intro**: the discipline name in its color, class length, class title and instructor. It then shows **each stat once, one at a time**, finishing with the **output (or heart-rate) graph** and the **heart-rate zone bar** when the workout recorded them. Average heart rate and calories stay along the bottom. Each frame holds for `last_workout_detail_interval` seconds (default 4), and the graph and zone bar hold one second longer, so a cycling class with 8 stats (6 numbers, the graph and the zone bar) stays up for 38 s. On 64×32 there's no room for the instructor in the intro, so the instructor becomes the first stat instead.

![Cycling workout screen](docs/screenshots/rotation/workout-cycling.png)

On 64×32 the intro shows heart rate and calories under a title that fits on one line; a title that takes two lines uses that row, so the intro shows none (they appear from the first stat on).

![64x32 intro: one-line title with heart rate and calories, two-line title without](docs/screenshots/rotation/workout-intro-64x32.png)

Which stats appear depends on the discipline. A stat Peloton didn't record is simply skipped.

| Discipline | Stats, in order |
|---|---|
| Cycling, Bike Bootcamp | Total output, Strive score, avg speed, avg cadence, avg resistance, distance |
| Running, Walking, Tread Bootcamp (and outdoor/hiking) | Distance, avg pace, elevation gain, avg incline |
| Rowing, Row Bootcamp | Distance, stroke rate, split per 500 m, avg output |
| Strength | Strive score, total reps, total volume (weight x reps), targets hit, max heart rate |
| Everything else (Yoga, Stretching, Meditation, Cardio, and any future discipline) | Strive score, max heart rate, distance, avg output |

Every discipline then adds the graph and zone bar if they're available. Strength then shows its top lift (the movement Peloton says moved the most weight, as reps x heaviest weight); the reps, volume, targets and top lift come from Peloton's movement tracker, so a class it didn't track shows the muscles worked instead. A Tread Bootcamp on the Vision Tread gets the same reps, volume, targets and top lift for its floor blocks (or the muscles worked when Peloton didn't count them). A Lanebreak, whose title is only its track (`15 min Pop Punk`), is headed **Bike Lanebreak** or **Tread Lanebreak** in its discipline's colour, and its PR card gives the length without calling it a class. Its page then leads with what Lanebreak itself scores: the difficulty in the intro, the **Lanebreak score**, the share of **beats hit**, your **leaderboard place** on that track at that difficulty (`#729 OF 1,630`) and a bar of the **time in each lane**. These come from a part of Peloton's API that isn't documented: about 3 small requests per new Lanebreak, none on other days. An older bike ride titled only "Lanebreak Ride" names no track, so it shows everything but the place. Targets hit is the share of movements where you hit the rep target, in gold, silver or bronze for the medal Peloton gave the class.

<details>
<summary>Screenshots for every discipline</summary>

**Bike Bootcamp**
![Bike Bootcamp](docs/screenshots/rotation/workout-bike-bootcamp.png)

**Running**
![Running](docs/screenshots/rotation/workout-running.png)

**Walking**
![Walking](docs/screenshots/rotation/workout-walking.png)

**Tread Bootcamp**
![Tread Bootcamp](docs/screenshots/rotation/workout-tread-bootcamp.png)

**Rowing**
![Rowing](docs/screenshots/rotation/workout-rowing.png)

**Row Bootcamp**
![Row Bootcamp](docs/screenshots/rotation/workout-row-bootcamp.png)

**Strength**
![Strength](docs/screenshots/rotation/workout-strength.png)

**Cardio**
![Cardio](docs/screenshots/rotation/workout-cardio.png)

**Stretching**
![Stretching](docs/screenshots/rotation/workout-stretching.png)

**Yoga**
![Yoga](docs/screenshots/rotation/workout-yoga.png)

**Meditation**
![Meditation](docs/screenshots/rotation/workout-meditation.png)

</details>

**PR celebration.** When a workout set a personal record, a gold trophy marks it in the intro and beside the record-setting value. The **first time** that PR is displayed, the workout is followed by the PR card: confetti and a rising trophy, as on the milestone celebration, then every record the workout broke, one at a time: its output, a rowing split, and each **Best Time** on the Tread (1K, 1 mile, ...) or the Row (500M, 1K, 2K, 5K). Each shows the discipline, the record, its value and how much it improved when the app knew the previous record: an output record `+14 KJ`, then its class length; a Best Time `0:32 FASTER`, then the time it beat (`WAS 10:33`). A record the app hasn't seen before (a fresh install, or a first 5K) shows the class length or `BEST TIME` instead. On 64x64 a dot per record marks which one is showing. On 64x32 the trophy sits on the left with the text centred beside it. The card takes 0.8 s for the trophy, then one `last_workout_detail_interval` (4 s by default) plus 2 s (`CARD_HOLD_SECONDS`) per record: 6.8 s for one, 18.8 s for three. A PR keeps celebrating on every rotation for 24 hours after it was first shown, then retires; the clock is saved in the dashboard cache, so a restart neither replays an old one nor cuts a current one short. Set `display.pr_max_age_days` to skip PRs from workouts older than that many days (default: off). `python scripts/render_pr.py --cache <dashboard cache>` redraws this screenshot from the screen code.

![PR workout followed by the PR celebration](docs/screenshots/rotation/pr-celebration.png)

**Shoutout card.** When an instructor calls you out in a class you took live (your milestone, usually), the board shows it after that workout: a megaphone rises through the confetti with the instructor's name, `SHOUTED YOU OUT` and the time in class (`AT 18:32`), then what they said, a page at a time, your name in gold and signed `- JESS SIMS`. Peloton has no field for this, so the board reads the class's closed captions once the replay is up, a few hours after the class: about 5 small requests per live class, none on other days. Instructors often say a name rather than spell it, so the board also matches a handle spelled out or with its digits read in pieces (`K Ray, 45, 67` for `kray4567`); a near spelling counts only on a milestone class (your 1st, 10th, 25th, 50th, 75th, 100th, then every 50th of that discipline; the instructor needn't say the number), or beside "happy birthday" in a class on your birthday (read from your Peloton profile, month and day only, never saved), so other members' names nearby aren't mistaken for yours. A shoutout by first name and city alone isn't found. The card shows on every pass for `shoutout_hours` (48 by default) from its first showing, like the PR card; the card itself is 5 s, then 4 s per page of the quote. The settings page's Shoutouts card lists every one found and takes usernames you had before. The board also looks back once by itself through your past live classes that were a milestone (1st, 10th, 25th, 50th, 75th, 100th, then every 50th of that discipline) or on your birthday, one class every 20 seconds, and again when you add an old username; what it finds goes on the settings page's list, not the board. Other past classes aren't looked at.

**Workout insights** (off by default). After a workout's stats and charts, the board can say how it compared with your similar earlier workouts, in up to four insights (usually none, one or two). The comparisons work for Cycling, Bike Bootcamp, Rowing, Row Bootcamp, Running, Walking, Tread Bootcamp and Strength; instructor milestones work for every discipline. Every insight comes from fixed rules over your own numbers (no AI model), and a workout with nothing worth saying shows none.

![Cycling insights: output down, then hardest ride by heart rate](docs/screenshots/rotation/insights-bike.png)

![A tough class with an output insight behind it: the cheer, then the output bars with the rating against your usual](docs/screenshots/rotation/insights-tough-class.png)

![A tough class with no output insight behind it (a first Sims 60): the cheer, then the two ratings as bars](docs/screenshots/rotation/insights-tough-class-ratings.png)

![Your best resistance in 20 rides (Jen's 15 min Low Impact Ride): 3% of the callout time missed against her usual 14%](docs/screenshots/rotation/insights-callout-best.png)

![Strength insights: go up a weight, then three classes in a row over target](docs/screenshots/rotation/insights-strength.png)

![Instructor milestones: your 200th class with Jess Sims, your first class with Zacharias Niedzwiecki, on both boards](docs/screenshots/rotation/insights-instructor.png)

"Similar" means the same discipline, class type and mode (plain, arms or floor), indoor or outdoor, completed, and within 30% of the length, from the last year (two years if the last year has too few). Your typical figure is the middle of those workouts. What it can say, in the order it's chosen:

| Insight | Colour | Example |
|---|---|---|
| A tough class: rated 1+ point above the middle of your usual, your last 12 classes in that discipline from the past year (any class type or length, indoor or outdoor; warm-ups, cool-downs and classes under 10 minutes left out; needs 5). It takes the output insight's place, or stands alone when there's none, so a first class of a harder kind counts too; an easier class says nothing | Green | `WAY TO CHALLENGE YOURSELF!`, `YOU TOOK ON A 8.6 CLASS, YOUR USUAL IS 7.0.`, `LAST 12 ROWS`; bars `TOUGH CLASS` with the output and `8.6 → USUALLY 7.0`, or with no output insight the two ratings and `CLASS RATING` |
| Output (bike, rower) or speed (tread, walk, run) against your typical | Green up, amber down, white when it's in your typical range | `OUTPUT DOWN VS YOUR TYPICAL / 124 W VS 188 W`; `SAME HEART, MORE POWER.` when your heart rate was within 3 bpm of typical, else `MORE WATTS PER HEARTBEAT.` |
| Instructor callouts you missed (bike resistance or cadence, rower or tread pace) | Amber | the share of the callout time spent under the range |
| Your best bike callouts: the least resistance or cadence callout time missed of your last 20 bike classes (none older than 90 days, needs 8), strictly, in a class of 15 minutes or more, when the middle of those 20 is 10% or more (so only where there's a habit to change) | Green | `YOUR BEST RESISTANCE IN 20 RIDES`, `3% MISSED`, `USUALLY 14%.`, `LAST 20 RIDES`; bars `TOP RESISTANCE`, today against `USUAL`, `TIME MISSED` |
| Strength weights, from that movement's history, else the weight category's | Green, or amber for missed targets | `GO UP A WEIGHT ON BENT OVER ROW`, `WENT HEAVIER`, `GO UP FROM 40LB ON HEAVY: 3 CLASSES IN A ROW OVER TARGET`, missed rep targets |
| Effort by heart rate | Red hardest, green easiest | `HARDEST RIDE OF YOUR LAST 12 BY HEART RATE`, `STRIVE PER MIN` |
| Instructor milestone: a first class with an instructor, or your 5th, 10th, 25th, 50th, 100th, then every 100th (any discipline, from your workout log) | Gold | `YOUR 200TH` / `CLASS WITH` / `JESS SIMS!` and `SINCE MAR 2019`; `YOUR FIRST` / `CLASS WITH` / `ZACHARIAS` / `NIEDZWIECKI!` and `WELCOME!` |

An instructor milestone is words only: one card on 64×64 and one page on 64×32 (`YOUR 200TH CLASS` / `WITH JESS SIMS!`), no bars. It comes after the output insight (or a tough class), and it needs your complete workout log (a class taught by two instructors counts for each). On 64×64 each other insight is a card (the sentence, and what it was compared with along the bottom: `9 SIMILAR RIDES`) and then bars (today against your typical, a share, or blocks for classes in a row). On 64×32 the bars come first, then the sentence on one or two pages of three lines. Each frame holds like a chart, `last_workout_detail_interval` plus one second, and adds to the workout page's time.

Turn it on with `"workout_insights": true` under `display`, or the settings page's **Workout insights** card. The board needs your workout history to compare with: copy it once from a Mac that has it with `scripts/push_workout_rows.sh user@board`. After that the board adds each new workout itself, with one extra Peloton request per new workout. The card shows how many workouts each rider has on the board, and warns when the switch is on and a rider has none (that rider just gets no insights). With the switch off the board makes no extra requests and doesn't load the history. Preview them with `python scripts/render_rotation.py --height 64 --demo --insights`.

Options:

- `last_workout_detail_interval` (default `4`): seconds per intro/stat frame.
- Each workout page lasts exactly one pass through its stats, so it has no time setting of its own. To hide the section, leave it out of `rotation`.
- `timezone`: decides which calendar day counts as "most recent".
- `recent_fetch_size` (default `20`): workouts read per refresh. The board reads more pages only when the latest day continues past them.

### `username` — rider name and highlights

![Username screen](docs/screenshots/rotation/username.png)

Your name stays fixed at the top in the largest font that fits, above a blue underline. The panel below rotates through up to six highlights, 5 s each: **Total Workouts** (in large gold digits), then **two headline facts** and an **instructor top three**. The headlines are chosen by score each pass from every fact the board can tell (below), never two of the same kind (two records, say), and a fact just shown scores lower for the next 20 name pages (the count is saved with the cache, so a restart doesn't repeat it), so the best facts take turns. Rarer news scores highest: **A Year Ago**, a **Welcome Back**, a **New Discipline**, a rank among your last blocks, a big change on the time before, a best set in the last two weeks. The top three belongs to a discipline's headline when one is chosen (`CYCLING` / `50 WORKOUTS` / `IN 2026`, then `TOP CYCLING`), otherwise the general ones take turns (all time, 30 days, this year, 90 days, last year, last week). This Week is no longer here: the Goals screen covers it, so a board with no weekly goals doesn't show the week's count. The facts: **Top Discipline**; a frame's workouts and time (**Last 30 Days**: `19 WORKOUTS / 465 MINUTES`; a year or 90 days is told in hours), its most-done discipline (**Most in 30 Days**, only when it isn't your all-time top), **Active Days** (`19 OF 30`), and how many unique instructors you've taken classes with; a long discipline name such as Tread Bootcamp shortens to **Top Bootcamp**. A fact is skipped when there's too little to say: a top three needs three instructors with at least 2 classes each in that frame, and counts below 2 aren't shown. The windows are rolling (the last 30 days is today and the 29 before, never the calendar month, which would be nearly empty on the 1st), in the display timezone. The time-frame and per-discipline figures, like the instructor counts, appear once the workout log has your whole history. `python scripts/list_facts.py --log <workout log> --cache <cache>` (or `--demo`) prints every fact a log has, each one's score, and the first passes with the cool-down. The instructor counts come from the [workout log](#refresh-behavior), so a workout still in progress is counted once it finishes. Only real instructors count: workouts without a class (Just Walk, Just Ride, Lanebreak, ride goals, free outdoor sessions) are left out, and a class with two or more instructors counts once for each of them. Every frame also has **discipline pages**: a discipline's workouts in that frame (`CYCLING` / `50 WORKOUTS` / `IN 2026`; never for lifetime, since the Lifetime pages already show those counts, but each discipline's all-time top three still takes its turn) followed by that discipline's own instructor top three (`TOP CYCLING`), for its most-done disciplines with a whole top three, and **instructor facts** (the frame's most-seen instructors with the time spent with them). Frames also say **averages and bests**: **Average Class** (minutes) and **Average Week** (workouts, from 4 weeks of frame), the share of your most-done discipline (`38% CYCLING` / `OF WORKOUTS`, from 10 workouts), how the last 30 or 90 days rank among the equal blocks before them (`3RD BEST EVER`, top five only, from six blocks of history), your **Busiest Day / Week / Month** (a day needs 2 workouts, a week or month 3; the month only for year and all-time frames), **Longest Workout**, **Highest Output** (bike, in kJ) and **Best Strive** (real classes only, never a Just Ride or Just Walk), and, for all time, your best weekly streak (`74 WEEK STREAK` / `YOUR BEST`, from 4 weeks). A frame with under 5 workouts has none of these. The last 30 days, last 90 days and this year also say how they compare (`LAST 30 DAYS` / `19 WORKOUTS` / `UP FROM 12`, or `THIS YEAR`), against the same number of days just before, or last year up to today's date, so it's always a fair comparison. It shows only when both sides have 5+ workouts and the count changed by at least 20% and 3 workouts. Every so often a page is about a date instead of a time frame (only when there's something to say): your **Anniversary** on Peloton (`6 YEARS` / `ON PELOTON`: on the day, it's the first headline of every page, all day), **A Year Ago** (a workout on this date in an earlier year: `YOU HAD 812` / `NOW 1,067` workouts), a **Welcome Back** (`STRETCHING` / `1ST IN 286 DAYS`: a discipline you're back to after 60+ days), a **New Discipline** (first time in the last 14 days), **Last** (`LAST STRETCH` / `49 DAYS AGO`, for a discipline you used to do; a bootcamp is `LAST` / `TREAD BOOTCAMP` / `49 DAYS AGO`) and **Last Class With** a favourite instructor (`74 DAYS AGO`, 30+ days).

Options: `duration` (or `screen_durations.username`) is the page's time, shared by its highlights, each at least 5 s: 30 s with 6 highlights is 5 s each, and a page with fewer facts (a board whose log is still downloading) is shorter, each at least 5 s. Each highlight shows once. The name comes from `--username`, then `users[].username`, then your Peloton username, then `display.username`. `color` colours the name (*Text colour* on the settings page). The name always takes the largest font that fits, so `font` no longer does anything. A highlight's line wider than the panel (a long instructor name such as `CHELSEA JACKSON ROBERTS`) scrolls instead of being cut off: it holds, glides to the end and holds, so the whole name is read within the 5 s; given 8 s or more it glides back too. Lines that fit don't move.

### `streaks` — weekly and daily streaks

![Weekly and daily streak](docs/screenshots/rotation/streaks.png)

A burning pixel flame, your current **weekly streak**, and either `PERSONAL BEST` (when the current streak is your best) or `BEST N WEEKS`. When you also have a **daily streak** of 2 days or more, every other pass through the rotation shows it instead: `N DAY STREAK` and the day it started (`SINCE OCT 30`, or `SINCE DEC 2024` once it's over a year old; Peloton reports no best daily streak). The start date is Peloton's own (`start_date_of_current_daily`), on the display timezone's calendar; if the overview doesn't include it, it's counted back from today, or from yesterday when the workout log has nothing for today yet. Both come from Peloton's profile overview, so they cost no extra API calls. A daily streak shows alone if the weekly streak is 0; the page is skipped when neither is showing.

![Streak reminder](docs/screenshots/rotation/streak-risk.png)

**Streak reminder.** From Saturday on, if this week (since Monday, display timezone) has no workout that counts toward Peloton's streak, the page becomes a reminder instead: `1 WORKOUT KEEPS YOUR N-WEEK STREAK`, with `2 DAYS LEFT` or `LAST DAY`. Like Peloton, it ignores workouts synced from other apps (for example Apple Watch walks), so those don't hide the reminder. `streak_reminder_day` sets the first day to remind (`0` Monday … `6` Sunday, default `5` Saturday); `null` turns the reminder off.

### `versus` — household head-to-head

![This week head-to-head](docs/screenshots/rotation/versus.png)

Two riders compared on **workouts, minutes and output (kJ)** for the current week, Monday to now. The rider who's ahead gets a gold trophy; ties are broken by workouts, then minutes, then output, and a full tie shows no trophy. On 64×64 all three stats fit on one page; on 64×32 they show one at a time, sharing the page's time (`screen_durations.versus` / `overview_duration`, at least 12 s): 24 s is 8 s a stat, each shown once.

Only shown when `users` lists two or more riders (see [Two users on one board](#two-users-on-one-board)). It appears **once per full cycle**, during the first rider's turn, and compares the first two riders.

### `total_workouts` — lifetime total

![Total workouts](docs/screenshots/rotation/total-workouts.png)

A full-size page with your lifetime workout count: the title in `color`, the number large and in gold. Its time on screen follows `screen_durations.lifetime` / `overview_duration`, with a minimum of 5 s.

### `next_milestone` — countdown to the next milestone

![Next milestone countdown](docs/screenshots/rotation/next-milestone.png)

A countdown in big type when you're close to a milestone: how many to go (`3 TO GO`, then a small `TILL YOUR`; with one left, `NEXT ONE` then `IS YOUR` instead), the milestone in gold with a raised ending (`2,200TH`), and what it counts (`WORKOUT`, or the discipline's noun in its colour from the `lifetime` page: `RIDE`, `RUN`, `WALK`, `ROW`, else its name), over a progress bar from the previous milestone. On 64x32 it reads `3 AWAY FROM / YOUR 2,200TH / WORKOUT`, with no bar: the count and the milestone in gold, the words in white and the name in its colour, the same nouns as 64x64. A bootcamp's name is drawn as on 64x64 and its page closes up around it. `python scripts/render_countdown.py` redraws this screenshot from the screen code.

Your total and each discipline follow the same rule: a page appears only when it's 5 or fewer workouts away (`milestone_within`), closest first and at most 3 pages (`milestone_pages`), so most of the time this section shows nothing. Your total's milestone is the next value in `milestones` above it, else the next multiple of `milestone_step` (default `100`). A discipline's are picked automatically: 25, 50, 100, then every 100. Discipline counts are Peloton's own per-discipline totals, the ones on the `lifetime` pages, so Bike, Tread and Row Bootcamp count separately from rides, runs and rows. Options: `screen_durations.next_milestone` / `overview_duration`, per page.

### `lifetime` — per-discipline totals

![Lifetime discipline totals](docs/screenshots/rotation/lifetime.png)

Every discipline you've done gets its own colored pixel-icon tile with its exact lifetime count, biggest first. That's four tiles per page on 64×64 and two on 64×32, with as many pages as needed. Disciplines are never merged: Bike, Tread and Row Bootcamp each keep their own tile, and their icons alternate with a strength dumbbell. All tiles on a page appear in the same frame. `python scripts/render_lifetime.py` redraws this screenshot from the screen code.

Options: `screen_durations.lifetime` / `overview_duration`, per page, minimum 5 s.

### `heatmap` — last 12 weeks

![Activity heatmap](docs/screenshots/rotation/heatmap.png)

A GitHub-style grid: one column per week (oldest on the left, this week on the right), one row per day (Monday at the top), each day shaded by its workout minutes: grey for none, then pale to deep green at under 6, 6–20, 21–38, 39–59 and 60+ minutes. Days after today are left blank. It comes from the [workout log](#refresh-behavior), so it costs no API calls, and it appears once the first full-history download has finished. Options: `screen_durations.heatmap` / `overview_duration`.

### `journey` — lifetime miles as a trip

![Journey page](docs/screenshots/rotation/journey.png)

Your lifetime miles as a trip: where you're headed, your total miles, how far is left on this leg and the percent done, a progress bar, and the miles split by how you covered them: **BIKE** (Cycling, Bike Bootcamp), **ROW** (Rowing, Row Bootcamp) and **WALK/RUN** (everything else: tread, outdoor, hiking). 64x64 shows it all on one page. 64x32 shows the trip, then *Miles by type*, sharing the screen's time (at least 4 seconds each; with only one type of miles it stays on the trip). Each step opens with about a second of motion, then holds still: the bar fills while the miles count up across this leg, the bar's tip then pulses gently, and the types come in one after another. Reaching the destination turns you around for the trip home (`TO COLUMBUS`), and so on forever. `TRIP 4` means you're on your fourth one-way leg. The total shows a tenth of a mile (`741.6`) on both boards, dropping it only where it won't fit; each type's miles show two decimals (`612.40`), fewer where they won't fit, and always add up to the total. The route's `miles` can be a decimal too, e.g. `26.2`.

The default route is Columbus → Disney World, 880 miles, counting every workout that has a distance. Set your own:

```json
"journey": {"from": "Columbus", "to": "Disney World", "miles": 880,
            "start_date": "2026-01-01"}
```

**What counts.** Every completed workout that Peloton reports a distance for:

| Counts toward the trip | Doesn't count (no distance) |
|---|---|
| Cycling, Bike Bootcamp (bike segments) | Strength |
| Running, Outdoor Run, Tread Bootcamp (tread segments) | Yoga, Stretching, Meditation |
| Walking, Outdoor Walk | Cardio |
| Rowing, Row Bootcamp (meters converted to miles) | Any class Peloton records without a distance, and incomplete workouts |

To count only some of them, add `"disciplines"` with the names from the left column, e.g. `"disciplines": ["Cycling", "Running", "Outdoor Run"]`. Each name is matched exactly, so `"Running"` does not include Outdoor Run or Tread Bootcamp; list those too if you want them. Listing a type from the right column logs a warning, since it never adds miles. The optional `start_date` counts only miles from that day on; changing it takes effect on the next refresh with no extra downloads. The journey can also be set per rider under `users[]`. Miles come from the [workout log](#refresh-behavior); the screen is skipped until the first full-history download finishes and there's at least some distance.

### `milestones` — milestone celebration

![Milestone celebration](docs/screenshots/rotation/milestones.png)

A gold trophy rises through falling confetti, then the milestone (`2,000` with a small raised `TH`), `WORKOUT` and the rider's name appear under it (on 64x32, beside it, with the name on top), when your lifetime total reaches a value in `milestones` (e.g. `[100, 250, 500, 1000]`). It also appears for a multiple of `milestone_step`, but only if you crossed it within your last 10 workouts, so turning the feature on doesn't celebrate something you passed years ago. It opens the rider's rotation (after the logo) wherever `milestones` sits in `rotation`, and keeps doing so for the rest of the day it first shows (until midnight in `timezone`, else the rider's Peloton time zone), so a rider who missed that cycle still sees it. If the board is off when you reach it, its day starts when the board next shows it. Only the newest milestone is celebrated: reaching several at once (e.g. setting `[100, 250, 500]` at 600 workouts) shows just 500. The page lasts its `screen_durations.milestones` / `overview_duration`, but at least 5.8 seconds (0.8 s for the trophy to rise, then the text). Celebrated milestones are saved in the dashboard cache. `python scripts/render_celebration.py` redraws this screenshot from the screen code. `milestones` can be set per rider under `users[]`.

Each discipline's round numbers (25, 50, 100, then every 100, as on the `next_milestone` page) are celebrated too, with no setup: `200TH WALK`, `600TH RIDE`, `500TH STRENGTH`. Like `milestone_step`, only one crossed within that discipline's last 10 workouts counts, so one you passed long ago isn't celebrated. (An older `discipline_milestone_celebrate_within` setting is ignored.) When more than one celebration is due on the same day (say 2,100 workouts and a 500th strength class), they take turns, one per pass through the rotation.

#### Which workouts count

Peloton's overview has two sets of counts: Overall (every workout, imported ones too) and Peloton (leaving out workouts imported from apps that aren't Peloton partners, such as walks synced from a watch). Peloton's own milestone badges use the Peloton count, so a rider with imports can see the board say 211 walks while the app says "1 away from 200". `workout_counts` (the settings page's *Which workouts count*, in the Milestones card, for everyone and each rider) picks one for the `total_workouts` and `lifetime` pages, the `next_milestone` countdown and these celebrations together, so they never disagree. Switching to `"peloton"` forgets a milestone the Overall count already celebrated but the Peloton count hasn't reached, so it celebrates again when the Peloton count gets there; switching back celebrates nothing twice. The board saves both counts, so a switch shows at once, with no extra calls.

### `goals` — weekly goals

![Weekly goals](docs/screenshots/rotation/goals.png)

One page per weekly goal, showing current / target and a progress bar: **workouts**, **minutes** and/or **active days** completed since Monday at midnight in your timezone. An active day is a day with at least one completed workout, so two workouts on Tuesday count once (`3/5 ACTIVE DAYS`); its goal is 1 to 7. Turn a goal on by giving it a number above 0:

```json
"weekly_goals": {"workouts": 3, "minutes": 300, "active_days": 5}
```

`0` (the default) hides that goal. Goals can be set per rider under `users[]`.

### `challenges` — Peloton challenges

![Challenges](docs/screenshots/rotation/challenges.png)

One page per Peloton challenge you joined (the monthly challenges, The Annual, a series countdown), showing how far you are from the current tier to the next one. On 64x64 the title is gold, a ring fills clockwise in the next tier's colour (bronze, silver, gold; numbered tiers like `6K` in gold), your number and its unit sit inside it, and `497 TO 6K` runs along the bottom. Once you reach the top tier (say Gold in the monthly Activity challenge) the ring is full in that tier's colour, `GOLD EARNED` runs along the bottom, the whole ring flashes as it lands, and little stars twinkle round it (beside the number on 64x32) while the page is up. On 64x32 it's the title, your number, a bar from tier to tier in the same next-tier colour, then `497 TO 6K` centred. Titles are shortened (`The Countdown to Turkey Burn Challenge` is `TURKEY BURN`, `November 2026 Rep Goal Challenge` is `NOV REP GOAL`: a monthly challenge keeps its month, abbreviated and in front, without the year), and `workouts` reads `CLASSES`.

Each page opens with about a second of motion, then holds still: the ring (or the bar) fills from empty while the number counts up with it, and on 64x64 the ring's end flashes once as it lands. The screenshot shows the settled page.

A challenge gets a page while it's running and has some progress, soonest-ending first. Some challenges count only their own series' classes, so they can sit at 0 for a while and stay hidden. The board asks Peloton for them once an hour (24 calls a day per rider), only while `challenges` is in `rotation`; join or leave challenges in the Peloton app. Options: `screen_durations.challenges` / `overview_duration`, per challenge. `python scripts/render_challenges.py` redraws this screenshot from the screen code.

### `next_class` — next booked class

![Next booked class](docs/screenshots/rotation/next_class.png)

The soonest live or encore class you booked in the Peloton app. On 64x64, top to bottom: the discipline's icon, a `LIVE` (red) or `ENCORE` (blue) tag, the time (`10:00 AM`), the day in gold (`TODAY`, `TOMORROW`, the weekday, or the date a week or more out), the class in the discipline's colour (`20 MIN RIDE`; the noun alone where the length doesn't fit, as for the bootcamps) and the instructor (`WITH BEN`; the full name for a first name more than one instructor has, like `JESS SIMS`). In the last hour the time is a countdown (`45 MIN`, `AT 12:45 PM`); from the start it's `NOW` / `STARTING`, for 10 minutes. On 64x32 the icon is on the left and the tag, time, day and first name are beside it. Times are in `timezone` (else the profile's).

The board asks Peloton for your bookings on every refresh while `next_class` is in `rotation` (a call of a few hundred bytes: 288 a day at the default `refresh_interval`), plus one call per newly booked class for its details. In the last 10 minutes before the class starts the `LIVE` / `ENCORE` tag pulses gently (its colour only), flagging that class is about to begin; otherwise the page is still. Takeover: from `next_class_takeover_minutes` (default 5; `0` turns it off) before the start until 2 minutes after, the board drops the rotation and holds this page with a live countdown (`5 MIN`, `4 MIN` ... `NOW`), then carries on with the rotation. Either rider's booking triggers it on a two-rider board, whoever's pages are showing (the sooner class wins); a celebration finishes first, and a cancelled booking ends it. Set on the settings page under Timing. No booking, no page; book or cancel in the Peloton app. Options: `screen_durations.next_class` / `overview_duration`. `python scripts/render_next_class.py` redraws this screenshot from the screen code.

### `club` — Club Peloton level and points

![Club Peloton](docs/screenshots/rotation/club.png)

Your Club Peloton level. On 64x64: the level's gem (bronze, silver or gold hexagon, the Champion octagon, the Legend diamond), the level in its colour (`GOLD III`), your points (`13,659 PTS`), a bar across the tier (Gold runs from 2,000 to 15,000 points, with a gap where Gold II and Gold III start), then `1,341 TO` over the next level in its colour (`CHAMPION`), or `TOP LEVEL` for a Legend. `2X` shows in gold in the bottom left corner while Peloton runs a double-points boost. On 64x32 the gem is at the left with the level and points beside it, then the bar and `1,341 TO GO` (`14334 TO LEGEND` where the next level's name fits; `CHAMPION` never does), with `2X` at the left when there's room.

The board asks Peloton for your score when it sees a new workout and every 6 hours (about 4-10 calls a day per rider), only while `club` is in `rotation`. The score comes from a Peloton address the app uses but doesn't document, so if it fails the page keeps the last figures; until the first score arrives the page shows the gem and level from your profile. A rider Peloton has no score for (a free trial, say) gets no page. Options: `screen_durations.club` / `overview_duration`. `python scripts/render_club.py` redraws this screenshot from the screen code.

### Status screens

When there's no workout data to show, a short status screen takes the place of the `latest_workouts` section. It stays up for the smaller of 2 s and the workout duration.

| Loading | Login needed | Offline | No workouts |
|---|---|---|---|
| ![Loading](docs/screenshots/rotation/status-loading.png) | ![Login needed](docs/screenshots/rotation/status-login-needed.png) | ![Offline](docs/screenshots/rotation/status-offline.png) | ![No workouts](docs/screenshots/rotation/status-empty.png) |
| Before the first successful refresh, with no saved cache | Token missing, empty or rejected; see [Authentication](#authentication) | Requests are failing and there's no saved data | Logged in, but no completed workouts yet |

### Indicators

Two small icons can appear on top of any screen:

| Login padlock (bottom-right, amber) | Stale-data clock (bottom-left, blue) |
|---|---|
| ![Login padlock](docs/screenshots/rotation/indicator-login.png) | ![Stale-data clock](docs/screenshots/rotation/indicator-stale.png) |
Peloton rejected the token or it's missing, or renewal found the rider needs a fresh login. The board keeps showing data; replace or re-seed the token and the padlock clears on the next refresh, even mid-screen. | Three refreshes in a row have failed, so you're looking at saved data. The first two failures stay quiet; any successful refresh clears it. |

## Phase 6 customization

Weekly goals are optional. Set `weekly_goals.workouts`, `weekly_goals.minutes` and/or `weekly_goals.active_days` (at most 7) to a positive number to add progress screens; zero disables that goal. Progress counts completed workouts from Monday at midnight in the configured/profile timezone. Set `milestones` to lifetime Total Workouts thresholds such as `[100, 250, 500, 1000]`. Each reached threshold celebrates for the rest of the day it first shows (see [`milestones`](#milestones--milestone-celebration)).

Set `brightness_schedule` to `null` to retain command-line brightness, or use a day/night schedule:

```json
"brightness_schedule": {
  "day": 80,
  "night": 15,
  "day_start": "07:00",
  "night_start": "22:00"
}
```

Times use the configured/profile timezone and brightness ranges from 1 through 100.

Set `refresh_schedule` to poll Peloton less often overnight, when nobody's likely to be working out:

```json
"refresh_schedule": {
  "quiet_start": "23:00",
  "quiet_end": "05:00",
  "quiet_interval": 1800
}
```

Between `quiet_start` and `quiet_end` (wraps midnight; uses the configured/profile timezone, or `refresh_schedule.timezone` to set its own), refreshes use `quiet_interval` seconds instead of `refresh_interval`. A workout started during the window shows once normal polling resumes at `quiet_end`, not immediately. Failure backoff (after a failed request) always uses `refresh_interval`, not the quiet interval, so a real outage still retries promptly. `refresh_schedule: null` (the default) disables this and always uses `refresh_interval`.

## Offline demo and checks

Demo mode uses five synthetic API-shaped workouts, including a PR, long title, metric/imperial distances, and missing metrics. It does not read credentials or call Peloton. If no config exists, defaults are used.

```bash
python peloton_led.py --emulated --demo --cycles 1
python peloton_led.py --emulated --demo --demo-login-needed --cycles 1
python scripts/render_demo.py /tmp/peloton-demo.png
python -m pip install -r requirements-dev.txt
python -m pytest tests/ -q
python -m pytest tests/ --cov --cov-report=term-missing   # with coverage
ruff check . && lint-imports                              # lint and import layers (CI runs both)
pre-commit install                                        # run ruff on every commit
```

GitHub Actions runs `ruff check .` and `lint-imports` on Python 3.11, and the tests with coverage on Python 3.11 and 3.13, for every pull request and every push to `main` and `develop-beta`, and uploads the report to [Codecov](https://codecov.io/gh/jc214809/Peloton-LED) (the badges at the top).

`--cycles 1` stops after one full rotation. Omit it to run continuously. Durations come from configuration; `--display-duration` overrides only the username screen. The PNG preview uses the same emulator text drawing and screen code, without starting a browser server.

## Configuration

Settings live under `display` in `config.json`. Invalid values produce a startup error before hardware or network initialization. Every setting below is optional — an absent key falls back to its default, so a minimal `{"display": {}}` (or even `{}`) is a valid config.

| Setting | Default | Meaning |
|---|---|---|
| `username` | Peloton Member | Fallback if profile is unavailable; `--username` takes precedence |
| `font` | stats | No longer used: the name takes the largest font that fits. Kept so older configs still load |
| `color` | white | Text colour for your name and the per-discipline pages: white, gold, red, disney_blue (blue on the settings page), or down (a darker red, kept for older configs) |
| `duration` | 4 | Username screen seconds |
| `overview_duration` | 4 | Per-discipline and PR screen seconds |
| `last_workout_detail_interval` | 4 | Seconds each stat (and the intro) holds for during the workout screen's rotation; the graph and zone bar get one second more |
| `logo_duration` | 5 | Logo seconds, at start-up and between riders (above 0) |
| `show_logo` | `true` | `false` hides the logo at start-up and between riders |
| `logo_path` | Built-in logo | Optional image file shown instead; if it's missing, the built-in logo is shown |
| `timezone` | Profile, then system local | Calendar-day grouping; explicit config must be a valid IANA zone |
| `refresh_interval` | 300 | Positive integer seconds |
| `recent_fetch_size` | 20 | Workouts read per refresh |
| `history_batch_size` | 100 | Workouts per request when downloading or re-checking the full history |
| `history_days`, `history_limit`, `history_page_size`, `history_max_pages`, `instructor_tally_max_pages` | — | Retired by the workout log; still accepted, ignored with a warning |
| `log_path` | Beside the cache | Workout log file (single-rider; per rider use `users[].log_path`) |
| `performance_cache_size` | 32 | Maximum in-memory performance records |
| `cache_path` | Beside token | Optional persistent snapshot and PR-state file |
| `rotation` | See below | Screen sections to show, and their order |
| `screen_durations` | `{}` | Per-section seconds, overriding the individual duration settings above; above 0 (leave a section out of `rotation` to hide it) |
| `weekly_goals` | `{"workouts": 0, "minutes": 0}` | Weekly workout, minute and active-day targets (`active_days` optional, 0-7); `0` disables that goal. See [Phase 6 customization](#phase-6-customization) |
| `milestones` | `[]` | Lifetime Total Workouts thresholds that celebrate once each, e.g. `[100, 250, 500]` |
| `streak_reminder_day` | `5` (Saturday) | First weekday (`0` Monday … `6` Sunday) the [streak reminder](#streaks--weekly-and-daily-streaks) can replace the streak page; `null` turns it off |
| `milestone_step` | `100` | Also count down to (and celebrate) every Nth lifetime workout, e.g. 2,200 after 2,100; `0` turns this off |
| `milestone_within` | `5` | A `next_milestone` page appears when your total or a discipline is this many workouts or fewer from its next milestone (at least 1) |
| `milestone_pages` | `3` | At most this many `next_milestone` pages, closest first (at least 1) |
| `workout_counts` | `"overall"` | Which of Peloton's two counts the lifetime totals, the milestone countdown and the celebrations all use: `"overall"` (every workout, imported ones too, like the app's Overall section) or `"peloton"` (leaves out workouts imported from apps that aren't Peloton partners, such as watch-synced walks, like the app's Peloton section and its milestone badges). See [Which workouts count](#which-workouts-count); also settable per rider under `users[]` |
| `journey` | Columbus → Disney World, 880 mi, every workout with a distance | Lifetime miles shown as a trip: `{"from": "Columbus", "to": "Disney World", "miles": 880}`. Any places and distance; optional `"disciplines"` list narrows which workouts count (see [`journey`](#journey--lifetime-miles-as-a-trip)); also settable per rider under `users[]`. Optional `"start_date": "YYYY-MM-DD"` counts only miles from that day on (display timezone); changing it recounts the full history once on the next refresh |
| `next_class_takeover_minutes` | `5` | The [`next_class`](#next_class--next-booked-class) page takes over the panel this many minutes before a booked class starts (whole number, `0` off, at most 10; only with `next_class` in `rotation`) |
| `pr_max_age_days` | `null` | Skip PR celebrations for workouts older than this many days; `null` celebrates any PR not yet shown |
| `shoutout_hours` | `48` | How long a [shoutout card](#latest_workouts--last-active-days-workouts) shows, in hours from its first showing (1 to 336) |
| `shoutout_usernames` | none | Leaderboard names you had before, matched in class captions as well as your current one (one-rider boards; per rider use `users[].shoutout_usernames`) |
| `workout_insights` | `false` | After the latest workout, comparisons with your similar earlier workouts. See [Workout insights](#latest_workouts--last-active-days-workouts) |
| `brightness_schedule` | `null` | Optional day/night brightness schedule. See [Phase 6 customization](#phase-6-customization) |
| `refresh_schedule` | `null` | Optional overnight quiet-hours polling schedule. See [Phase 6 customization](#phase-6-customization) |

`rotation` accepts any subset of `latest_workouts`, `username`, `streaks`, `versus`, `total_workouts`, `next_milestone`, `lifetime`, `journey`, `heatmap`, `milestones`, `goals`, `challenges`, `next_class`, `club`, each at most once. See [Screens and rotation](#screens-and-rotation) for what each one shows. `screen_durations` keys are `latest_workouts`, `username`, `streaks`, `versus`, `next_milestone`, `lifetime`, `journey`, `heatmap`, `milestones`, `goals`, `challenges`, `next_class`, `club` — `lifetime` controls both Total Workouts and lifetime discipline pages so their timing stays synchronized.

Each full-board workout screen shows a discipline/duration/title intro, then shows each of that discipline's stats once, one at a time, each held for `last_workout_detail_interval` seconds, with one extra second for the graph and the zone bar. The page lasts exactly that long (`last_workout_detail_interval * (1 + stat count)`, plus 1 s per graph or zone bar), so every stat gets one full turn with no cut-offs and no repeats. A workout with no stats shows its intro for one interval. The two-page "compact" 64×32 layout is gone: an older config's `compact_workout_pages`, `last_workout_duration` and `screen_durations.latest_workouts` still load and do nothing, and saving the settings page removes them.

Legacy `ride` and `park` font names map to `discipline`. `per_workout_duration` is accepted for older configs but is not used in the current rotation.

History fetches stop on the date cutoff, end of results, repeated pages, or configured limits. A warning is logged when a limit prevents a complete search. Explicit incomplete workouts are excluded; older payloads without a status remain usable. If no workout matches the selected discipline, the latest completed workout is shown and the fallback is logged.

Timestamps accept Unix seconds/milliseconds and ISO dates with offsets. Date-only values can be grouped into days but never establish which workout occurred last. Explicit API metrics take precedence over derived averages, including rowing split values supplied in minutes per 500 m. Missing metrics remain blank; zero is preserved. Output PRs and splits PRs share a badge, but only output PRs receive the output star.

Each refresh saves Peloton's output personal-records table (one record per discipline and class length) in the dashboard cache, from one small extra call (about 6 KB) to Peloton's personal-records list; if that call fails, the same table from the profile overview is used. Peloton only reports the current record, so when a record's workout ID changes, the saved value is kept as the record it replaced, and the PR screen shows the gain (e.g. `+14 KJ`). A PR set before the app first saw the old record, such as on a fresh install, shows the class length instead. The same list's Best Times (the Tread's distance records, and the Row's 500M, 1K, 2K and 5K) say which times a workout set, and are saved the same way, so a new Best Time shows how much faster it was.

### Full example: every option set explicitly

[`config.json-example`](config.json-example) and [`config.dual-users-example.json`](config.dual-users-example.json) are intentionally minimal — anything left out just uses its default. The example below sets every `display` option and every per-user option at once, purely as a reference for what exists; it isn't meant to be used verbatim or copied as a starting point.

```json
{
  "debug": false,
  "users": [
    {
      "name": "Joel",
      "email_env": "PELOTON_EMAIL_RIDER_ONE",
      "password_env": "PELOTON_PASSWORD_RIDER_ONE",
      "token_path": "cookies-joel.txt",
      "cache_path": "dashboard-cache-joel.json",
      "username": "Joel",
      "weekly_goals": { "workouts": 5, "minutes": 0 },
      "milestones": [100, 250, 500],
      "journey": { "from": "Columbus", "to": "Disney World", "miles": 880 }
    }
  ],
  "display": {
    "font": "stats",
    "color": "white",
    "duration": 30,
    "overview_duration": 4,
    "last_workout_detail_interval": 4,
    "logo_duration": 5,
    "show_logo": true,
    "logo_path": null,
    "timezone": "America/New_York",
    "refresh_interval": 300,
    "recent_fetch_size": 20,
    "history_batch_size": 100,
    "performance_cache_size": 32,
    "rotation": ["latest_workouts", "username", "streaks", "versus", "total_workouts",
                 "next_milestone", "lifetime", "journey", "heatmap", "milestones", "goals", "challenges",
                 "next_class", "club"],
    "screen_durations": { "username": 30, "lifetime": 5, "milestones": 5.8, "goals": 4 },
    "weekly_goals": { "workouts": 3, "minutes": 300 },
    "milestones": [250, 500, 1000, 2000],
    "milestone_step": 100,
    "milestone_within": 5,
    "milestone_pages": 3,
    "streak_reminder_day": 5,
    "pr_max_age_days": null,
    "workout_insights": false,
    "journey": { "from": "Columbus", "to": "Disney World", "miles": 880 },
    "brightness_schedule": null,
    "refresh_schedule": null
  }
}
```

Top-level and per-user fields, and whether each is required:

| Field | Required? | Notes |
|---|---|---|
| `debug` | No (default `false`) | Verbose logging |
| `users` | No | Omit entirely for single-user mode (`config.json-example`); see [dual-user guide](docs/dual-users.md) |
| `users[].name` | **Yes**, once `users` is present | Must be unique (case-insensitive) across all users |
| `users[].token_path` | No | Defaults to `cookies-<slug of name>.txt` beside the config file |
| `users[].cache_path` | No | Defaults to `<token file stem>-dashboard-cache.json` |
| `users[].log_path` | No | Workout log; defaults to the cache path with `.workouts.json` in place of `.json` |
| `users[].username` | No | Defaults to the account's real Peloton username |
| `users[].shoutout_usernames` | No | The rider's earlier leaderboard names, matched for [shoutouts](#latest_workouts--last-active-days-workouts) as well as the current one |
| `users[].email_env` | No | Only used for unattended token renewal (`refresh_cookies.py --ensure`) |
| `users[].password_env` | No | Only used for unattended token renewal |
| `users[].weekly_goals` | No | Falls back to `display.weekly_goals` when omitted |
| `users[].milestones` | No | Falls back to `display.milestones` when omitted |
| `users[].workout_counts` | No | `"overall"` or `"peloton"`; falls back to `display.workout_counts` when omitted |
| `users[].journey` | No | Falls back to `display.journey` when omitted |
| `matrix` | No | LED panel/driver settings, e.g. `{"rows": 32, "gpio_mapping": "adafruit-hat"}`; one key per `--led-*` flag, see the [Installation Guide](docs/install.md#every-peloton_ledpy-command-line-flag). Defaults to a 64×64 panel |
| `display` | No | Omit entirely to use every default in the table above |
| every `display.*` key | No | See the configuration table above for each default |

## Display support and remaining work

Both **64×64** and **64×32** panels are supported; for 64×32 set `"matrix": {"rows": 32}` in `config.json` (or pass `--led-rows 32`). Panels can't report their size, so it has to be set. On 64×32 the workout screen uses the same intro-then-rotating-stats layout as 64×64, adapted to fit: the instructor is the first rotating stat, and the heart-rate/calories bar shows during the stats. See [docs/64x32-NOTES.md](docs/64x32-NOTES.md) for every difference. Preview either size with `python scripts/render_rotation.py --height 32 --demo`.

Live mode cycles through every completed workout on the latest active day. Every discipline uses a safe common layout; cycling/bike bootcamp, running/walking/tread, and rowing/row bootcamp add discipline-specific statistics when Peloton supplies them. Unknown future disciplines still show discipline, title, duration, heart rate, calories, and compatible common metrics. Lifetime totals preserve every discipline and its exact count in separate pixel-icon tiles, four per page on 64×64 and two per page on 64×32. No disciplines are combined. Goals, milestones, scheduled brightness and configurable rotation are implemented in Phase 6.

## Code map

- `peloton_led.py`: startup and screen rotation
- `peloton/config.py`, `peloton/config_rules.py`: loading and validating `config.json` (a table of checks), per-rider settings
- `peloton/dashboard.py` (with its `dashboard_*.py` modules), `peloton/cache.py`: background refresh, token reload, snapshots, and recovery
- `peloton/api.py`: authenticated requests and bounded history pagination
- `peloton/feeds/`: the challenges, Club Peloton, booked-class, goals and instructor parsers
- `peloton/workouts/workout_log.py`: every workout as a slim row, the source of everything derived
- `peloton/workouts/activity.py`, `peloton/stats/journey.py`, `peloton/feeds/goals.py`, `peloton/feeds/instructors.py`: streaks, heatmap, time frames, journey miles, milestones, instructor counts
- `peloton/stats/username_facts.py`: the name page's scored highlights
- `peloton/workouts/workout_features.py`, `workout_compare.py`, `workout_insights.py`, `insight_lines.py`, `workout_rows.py`: workout compare and the board's insight pages
- `peloton/timestamps.py`, `selection.py`, `peloton/stats/records.py`, `peloton/stats/totals.py`: shared data and lifetime pagination rules
- `peloton/stats/summaries.py`: metric normalization for screens and reports
- `peloton/screen_times.py`, `schedule.py`: screen durations, and polling Peloton less often overnight
- `peloton/notify.py`: Pushover alerts
- `display/ui/`: screens; `display/ui/overlays/` the login padlock, stale-data clock, settings PIN and the Wi-Fi setup screen
- `settings_page/`: the board's settings page (config form, PIN sign-in, logins, updates, power menu; its own service)
- `self_update/`: `peloton-update` (channels, pre-flight, health check, rollback)
- `driver/`: hardware/emulator selection
- `utils/`: matrix settings, health heartbeat, Wi-Fi setup state
- `scripts/refresh_cookies.py`: browser login, refresh-token renewal, board seeding, and verified token saving
- `scripts/render_rotation.py`, `render_demo.py`: screen previews (PNG contact sheets); `render_logo.py`, `render_countdown.py`, `render_celebration.py`, `render_pr.py`: redraw the README's logo, next-milestone, milestone-celebration and PR-celebration screenshots
- `scripts/list_facts.py`, `workout_insights.py`: checking name-page facts and insights against a real log

## Architecture

### On the board

Four systemd units share one config and the files under `/var/lib/peloton-led`. The display needs no network after start-up; the settings page is its own service, so a config that stops the display can still be fixed.

```mermaid
flowchart LR
    subgraph cloud["Internet"]
        peloton["Peloton API<br/>api.onepeloton.com"]
        auth0["Peloton login<br/>Auth0 refresh tokens"]
        github["GitHub<br/>tags and releases"]
        pushover["Pushover<br/>phone alerts"]
    end

    subgraph pi["Raspberry Pi"]
        subgraph units["systemd"]
            display["peloton-led.service<br/>peloton_led.py<br/>starts as root, drops to peloton-led"]
            settings["peloton-settings.service<br/>settings_page/server.py<br/>port 8080, root"]
            timer["peloton-token-refresh.timer<br/>hourly"]
            renew["peloton-token-refresh.service<br/>scripts/refresh_cookies.py --ensure"]
            update["peloton-update<br/>self_update/"]
            comitup["comitup<br/>Wi-Fi or setup hotspot"]
        end

        subgraph files["Files"]
            config["config.json<br/>checkout, bound to /etc/peloton-led"]
            authenv["auth.env<br/>logins, Pushover keys"]
            tokens["cookies-*.txt + .refresh.json<br/>tokens per rider"]
            cache["dashboard cache .json<br/>workout log .workouts.json<br/>workout rows .workout-rows.json"]
            run["/run: health heartbeat,<br/>settings PIN, comitup-state"]
        end

        panel["RGB LED matrix<br/>64x64 or 64x32"]
    end

    browser["Phone or laptop browser"]

    timer --> renew
    renew -- "refresh token" --> auth0
    renew --> tokens
    renew -- "failures, recovery" --> pushover

    display -- "token" --> tokens
    display -- "overview, workouts, graphs" --> peloton
    display <--> cache
    display --> config
    display --> panel
    display -- "heartbeat" --> run
    run -- "PIN, hotspot state" --> display

    browser -- "PIN sign-in" --> settings
    settings -- "validate, .bak, atomic save" --> config
    settings --> authenv
    settings -- "restart, stop, reboot, shut down" --> display
    settings -- "renew now" --> renew
    settings -- "check, update, roll back" --> update
    settings -- "PIN" --> run

    update -- "git fetch" --> github
    update -- "health check, rollback" --> run
    update -- "failure alert" --> pushover

    comitup -- "state" --> run
```

### Inside the display

`Dashboard` refreshes on a background thread; the display loop only reads its snapshot, so a slow or failed fetch never stalls the panel.

```mermaid
flowchart TB
    subgraph start["Start-up: peloton_led.py main()"]
        cfg["peloton/config.py<br/>load and validate config"]
        matrix["driver/<br/>rgbmatrix or emulator"]
        fonts["display/display.py<br/>fonts and colours"]
        profiles["configured_profiles<br/>one Dashboard per rider"]
    end

    subgraph data["Data: peloton/, one background thread per rider"]
        api["api.py PelotonClient<br/>Bearer token, 401 = login required"]
        dash["dashboard.py Dashboard<br/>refresh, cache, stale and login flags"]
        log["workout_log.py WorkoutLog<br/>every workout, backfilled in batches"]
        derived["Derived from the log<br/>activity.py streaks, heatmap, time frames<br/>journey.py miles<br/>goals.py milestones<br/>instructors, records, totals"]
        facts["username_facts.py<br/>name-page highlights, scored with cool-down"]
        insight["workout_features.py<br/>workout_compare.py<br/>workout_insights.py<br/>insight_lines.py"]
        rows["workout_rows.py RowStore"]
        snap["Snapshot<br/>summaries, totals, goals, events, insights"]
    end

    subgraph loop["Display loop: no network calls"]
        rot["build_rotation_pages<br/>rotation order, screen_times.py"]
        mgr["display/ui/manager.py ScreenManager<br/>show_and_wait"]
        screens["display/ui screens<br/>logo, username, latest workout,<br/>streaks, versus, lifetime, heatmap,<br/>journey, goals, countdown, celebrations"]
        overlays["Overlays<br/>login padlock, stale, settings PIN, Wi-Fi setup"]
    end

    cfg --> profiles
    matrix --> mgr
    fonts --> screens
    profiles --> dash
    api --> dash
    dash --> log --> derived --> snap
    derived --> facts --> snap
    dash --> insight
    insight <--> rows
    insight --> snap
    snap --> rot --> mgr --> screens
    overlays --> mgr
    mgr -- "acknowledge milestones, PRs, name facts" --> dash
```

### Releases and updates

```mermaid
flowchart LR
    pr["Pull request<br/>needs Release notes"] -- "CI: pytest 3.11 and 3.13, coverage" --> beta["develop-beta<br/>tag vX.Y.N-beta"]
    beta -- "release PR" --> main["main<br/>tag vX.Y.0 + GitHub release"]
    beta -- "Beta channel, once CI passes" --> board["Board: peloton-update"]
    main -- "Releases channel" --> board
    board --> pre["Pre-flight: space, throttling,<br/>clean checkout, GitHub"]
    pre --> point["Rollback point:<br/>commit, pip freeze, config"]
    point --> install["git checkout, pip,<br/>peloton-install.sh"]
    install --> health{"Healthy within 5 min?<br/>heartbeat, settings on 8080"}
    health -- "yes" --> done["outcome.json: updated"]
    health -- "no" --> rollback["Roll back + Pushover alert"]
```

## Phase 3 validation

See [Phase 3 implementation status and evidence](docs/phase-3-status.md).

## Phase 4 validation

See [Phase 4 recovery and durable-event status](docs/phase-4-status.md).

## Phase 1–2 validation

See [implementation status and validation evidence](docs/phase-1-2-status.md).

## Raspberry Pi managed installation

`sudo ./peloton-install.sh` installs Peloton LED as a managed systemd service under a dedicated, unprivileged account, and is also how you upgrade an existing install. See the **[Installation Guide](docs/install.md#raspberry-pi-managed-install)** for the full walkthrough: directory layout, every installer flag, automatic token renewal (`--auto-token`), upgrading, uninstalling, and diagnostic commands.

On the Pi, edit `config.json` in the checkout and restart the service; the services read it directly. See [Editing the config](docs/install.md#editing-the-config).

Or change it from a browser: the **[settings page](docs/install.md#settings-page)** at `http://<board>.local:8080`. Sign in with the PIN the board shows; saved passwords and keys are never shown. It has:

- **Power** (top bar, before *Sign out*): *Restart display*, *Stop display* (*Start display* when it's off), *Reboot the Pi* and *Shut down the Pi*, each asking first.
- **Updates**: what's installed, a check for a newer release or Beta (with each change's release notes), *Update now* and *Roll back*.
- **Logins**: token renewal's status (how often it checks, when it next checks, and when each rider's token will actually renew), a card per rider, and *Renew now*. Click a rider's *Email & password* row to change their login.
- **Pushover alerts**: whether alerts are on, a test alert, and the keys.
- **Workout insights**: the switch for the comparisons after your latest workout, and how many earlier workouts each rider has on the board to compare with.
- **General**, **Rotation**, **Timing**, **Goals**, **Schedules**, **Panel** and **Advanced**: everything in `config.json`'s `display` and `matrix` sections a person would change.

### Updating

Once a board is on v0.1.0 or later, it updates itself: from the settings page's **Updates** card, or over SSH with `peloton-update check` and then `sudo peloton-update update` (add `--channel beta` for the newest Beta). A new version has to prove it works within 5 minutes, or the board rolls back to what it had, `config.json` included; `sudo peloton-rollback` undoes the last update by hand. The details are in [Updating with `peloton-update`](docs/install.md#updating-with-peloton-update).

### How releases are made

Pull requests go into `develop-beta` (the default branch). Each one needs a `## Release notes` section in its description, saying in a sentence what changes on the board (or "None"), and a check fails without it. Merging a pull request tags it `vX.Y.N-beta`, which boards on the Beta channel can install once its tests pass. A `develop-beta` → `main` pull request makes a release: it's tagged `vX.Y.0` and gets a GitHub release listing every pull request's notes.

## Two users on one board

See the complete [dual-user setup and operations guide](docs/dual-users.md).

Copy `config.dual-users-example.json` to a private configuration file and list riders in the desired display order. Each rider requires a unique `token_path` and `cache_path`. The board completes the first rider's full rotation before starting the second rider's rotation. Profile data, latest workouts, totals, weekly goals, milestones, PR acknowledgements, login state, stale state, and disk cache remain isolated per rider.

Relative token and cache paths resolve beside the configuration file. For a local setup, create each token separately:

```bash
python scripts/refresh_cookies.py --cookies cookies-rider-one.txt
python scripts/refresh_cookies.py --cookies cookies-rider-two.txt
```

Each command prompts for that rider's Peloton email and password without placing the password in shell history.

Token files contain bearer credentials and must stay out of Git. The included `cookies*.txt` ignore rule covers the recommended names.

For unattended Pi renewal, each user entry names its email/password environment variables. The resulting root-owned `/etc/peloton-led/auth.env` looks like this:

```bash
PELOTON_EMAIL_RIDER_ONE="first@example.com"
PELOTON_PASSWORD_RIDER_ONE="first password"
PELOTON_EMAIL_RIDER_TWO="second@example.com"
PELOTON_PASSWORD_RIDER_TWO="second password"
```

`peloton-token-refresh.timer` checks every configured token hourly and renews each one when fewer than 12 hours remain, using its saved refresh token (no browser) when it has one. One user's failed login does not mix or overwrite another user's token. The installer stores each token and cache under `/var/lib/peloton-led/` with restricted permissions.

If Peloton rejects a saved refresh token (`invalid_grant`, e.g. after a password change), a board that has Chromium and the rider's credentials tries one browser login and then waits a day before trying again, so a slow board never fails the same login every hour. A board installed with `--no-browser` keeps its current token until you [seed it again](docs/install.md#seeding-a-board-from-another-computer---no-browser).

Each refresh token belongs to a *chain* that starts at a login and continues through every renewal. The status command shows how old each rider's chain is and how many renewals it has had (`refresh chain 12.3 days old, 140 renewals`). When Peloton ends a chain (`invalid_grant`), the renewal log records its age:

```bash
sudo -u peloton-led /opt/peloton-led/venv/bin/python /opt/peloton-led/scripts/refresh_cookies.py \
    --status --all-users --config /etc/peloton-led/config.json --cookies /var/lib/peloton-led/cookies.txt
```

To get a Pushover alert when renewal stops working, add your Pushover application token and user key to the same `auth.env`. No restart is needed; the timer reads the file on every run. `peloton-install.sh --reconfigure` rewrites `auth.env`, so add them again after reconfiguring.

```bash
PUSHOVER_APP_TOKEN="your application token"
PUSHOVER_USER_KEY="your user key"
```

An alert goes out after two failed hourly runs in a row (one Wi-Fi blip stays quiet), or at once when Peloton rejects the refresh token (`invalid_grant`), since that only heals by re-seeding the board. While the failure lasts it repeats at most once a day, and the first good run afterwards sends one "recovered" notice. Each message starts with the board's hostname. Without these keys the timer just logs failures to the journal.

## Phase 5 validation

See [Phase 5 managed-installation status](docs/phase-5-status.md). Native matrix access, Pi Chromium login, and boot/restart behavior still require one on-device acceptance run because the development host is macOS.

## Phase 6 validation

See [Phase 6 customization status](docs/phase-6-status.md).
