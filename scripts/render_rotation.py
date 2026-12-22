"""Render one full display rotation to a PNG contact sheet, with no API calls.

    python scripts/render_rotation.py --height 32 --cache cookies-joel-dashboard-cache.json
    python scripts/render_rotation.py --height 64 --demo --out /tmp/demo-64.png

With --cache, instructor counts and journey miles come from the workout log
beside it (cookies-joel-dashboard-cache.workouts.json; override with --log).
--config uses that file's journey route instead of the default.

Pages come from the app's own build_rotation_pages, so the sheet shows what the
panel would actually cycle through. Animated pages get one frame per phase
(intro, each stat, each username detail, PR burst and card).
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Importing unittest selects the emulator graphics without initializing a matrix.
import unittest  # noqa: F401,E402

from PIL import Image, ImageDraw  # noqa: E402

SCALE = 4
ALL_SECTIONS = [
    'latest_workouts',
    'username',
    'streaks',
    'versus',
    'total_workouts',
    'next_milestone',
    'lifetime',
    'journey',
    'heatmap',
    'milestones',
    'goals',
    'challenges',
    'next_class',
    'club',
]


class PreviewDashboard:
    """Stands in for Dashboard with no celebration history: every PR is still
    pending, and a milestone only when the board would still celebrate it
    (crossed within the last STEP_CELEBRATION_WINDOW workouts)."""

    def __init__(self, milestones):
        self.milestones = milestones

    def should_celebrate_pr(self, summary):
        return bool(summary.get('is_pr'))

    def pending_milestones(self, snapshot):
        from peloton.feeds.goals import STEP_CELEBRATION_WINDOW

        total = snapshot.get('totals', {}).get('Total Workouts') or 0
        return [m for m in self.milestones if 0 <= total - m < STEP_CELEBRATION_WINDOW][-1:]

    def pending_discipline_milestones(self, snapshot):
        from peloton.feeds.goals import reached_discipline_milestones

        return reached_discipline_milestones(snapshot.get('totals'))[:1]


def preview_journey(options):
    from peloton.config import DEFAULTS, load_config

    config = getattr(options, 'config', None)
    if not config:
        return DEFAULTS['journey']
    try:
        return load_config(config)['display']['journey']
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def insights_enabled(options):
    """Workout compare slides show with --insights, or when --config's display.workout_insights is on."""
    if getattr(options, 'insights', False):
        return True
    config = getattr(options, 'config', None)
    if not config:
        return False
    from peloton.config import load_config

    try:
        return bool(load_config(config)['display'].get('workout_insights'))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def add_log_figures(snapshot, options):
    """Instructor counts and journey miles live in the workout log, not the cache."""
    from peloton.stats.journey import uses_metric
    from peloton.workouts.workout_log import WorkoutLog, default_log_path

    path = Path(getattr(options, 'log', None) or default_log_path(options.cache))
    if not path.exists():
        return
    me = snapshot.get('me') or {}
    log = WorkoutLog.load(path)
    derived = log.derived(
        journey=preview_journey(options), metric=uses_metric(me), tzname=me.get('timezone'), member_since=me.get('created_at')
    )
    snapshot.update(
        {
            key: derived[key]
            for key in (
                'instructor_counts',
                'instructor_names',
                'distance_totals',
                'activity_days',
                'streak_week_workouts',
                'time_frames',
                'events',
            )
        }
    )


def load_snapshot_for(options):
    if options.demo:
        import time

        from peloton.demo import demo_bookings, demo_club, demo_data
        from peloton.feeds.challenges import parse_challenges
        from peloton.stats.summaries import summarize_workout
        from peloton.stats.totals import extract_discipline_totals, parse_streaks

        data = demo_data()
        from peloton.dashboard_state import with_demo_insight

        switch = {'workout_insights': insights_enabled(options)}
        return {
            'me': data['me'],
            'totals': extract_discipline_totals(data['overview']),
            'summaries': [with_demo_insight(summarize_workout(w, data['performance'][w['id']]), data, switch) for w in data['workouts']],
            'weekly_progress': {'workouts': 3, 'minutes': 95},
            'instructor_counts': {},
            'status': 'ready',
            'streaks': parse_streaks(data['overview']),
            'distance_totals': data['distance_totals'],
            'challenges': parse_challenges(data['challenges']),
            'booked_classes': demo_bookings(time.time()),
            'club': demo_club(time.time()),
        }
    from peloton.cache import load_snapshot

    snapshot = load_snapshot(options.cache)
    if snapshot is None:
        raise SystemExit(f'Could not read a dashboard cache from {options.cache}')
    snapshot.setdefault('status', 'ready')
    for summary in snapshot.get('summaries') or []:
        summary.pop('insight', None)  # version 2's single insight, as the dashboard drops it
        if not insights_enabled(options):
            summary.pop('insights', None)
    add_log_figures(snapshot, options)
    return snapshot


def _last_workout_times(state, duration, detail_interval, height):
    # One frame per intro/stat, at each one's own start: graph frames hold longer.
    from display.ui.last_workout.rotation import detail_hold_seconds, rotating_details

    starts, start = [0.0], detail_interval
    for detail in rotating_details(state, height):
        starts.append(start)
        start += detail_hold_seconds(detail, detail_interval)
    return [0.6 + s for s in starts if s < duration] or [0.6]


def _versus_times(state, duration, detail_interval, height):
    if not (state and 'riders' in state):
        return [0.5]
    share = state.get('stat_seconds')  # 32 rows: one frame per stat
    return [0.6 + i * share for i in range(round(duration / share))] if share else [0.6]


def _journey_times(state, duration, detail_interval, height):
    # Once each step's opening animation has settled; 32 rows: the trip, then the miles by type.
    from display.ui.journey_screen import INTRO_SECONDS

    share = state.get('step_seconds')
    return [INTRO_SECONDS, share + INTRO_SECONDS] if share else [INTRO_SECONDS]


def _challenge_times(state, duration, detail_interval, height):
    from display.ui.challenge_screen import INTRO_SECONDS  # settled, as in the README

    return [INTRO_SECONDS]


def _username_times(state, duration, detail_interval, height):
    share = state.get('detail_seconds') or 4.0
    return [0.6 + i * share for i in range(max(1, len(state.get('details', []))))]


def _pr_times(state, duration, detail_interval, height):
    from display.ui.celebration_screen import INTRO_SECONDS
    from display.ui.pr_celebration import pr_turns, turn_seconds

    turns = max(1, len(pr_turns(state)))
    return [0.3] + [INTRO_SECONDS + 0.5 + i * turn_seconds(detail_interval) for i in range(turns)]


def _shoutout_times(state, duration, detail_interval, height):
    from display.ui.shoutout_screen import CARD_SECONDS, QUOTE_PAGE_SECONDS, quote_layout

    pages = len(quote_layout(state, height)[1])
    return [CARD_SECONDS - 0.5] + [CARD_SECONDS + 1 + i * QUOTE_PAGE_SECONDS for i in range(pages)]


def _celebration_times(state, duration, detail_interval, height):
    from display.ui.celebration_screen import INTRO_SECONDS

    return [0.3, INTRO_SECONDS + 0.7]


def _streak_times(state, duration, detail_interval, height):
    from scripts.render_streaks import FLAME_SECONDS

    return [FLAME_SECONDS]  # the README screenshots' flame


def _next_class_times(state, duration, detail_interval, height):
    return [0.0]  # the tag's full brightness, as in the README (it pulses in the last 10 minutes)


FRAME_TIMES = {
    'last_workout': _last_workout_times,
    'versus': _versus_times,
    'journey': _journey_times,
    'challenge': _challenge_times,
    'username': _username_times,
    'pr': _pr_times,
    'shoutout': _shoutout_times,
    'celebration': _celebration_times,
    'streak': _streak_times,
    'streak_risk': _streak_times,
    'next_class': _next_class_times,
}


def frame_times(name, state, duration, detail_interval, height=64):
    """Seconds into the page at which to capture a frame."""
    pick = FRAME_TIMES.get(name)
    return pick(state, duration, detail_interval, height) if pick else [0.5]


def _build_screens(display, detail_interval):
    from display.ui.celebration_screen import CelebrationScreen
    from display.ui.challenge_screen import ChallengeScreen
    from display.ui.club_screen import ClubScreen
    from display.ui.countdown_screen import CountdownScreen
    from display.ui.discipline_page import DisciplinePageScreen
    from display.ui.goal_screen import GoalScreen
    from display.ui.heatmap_screen import HeatmapScreen
    from display.ui.journey_screen import JourneyScreen
    from display.ui.last_workout.screen import LastWorkoutScreen
    from display.ui.lifetime_overview import LifetimeOverviewScreen
    from display.ui.logo_mask_screen import LogoMaskScreen
    from display.ui.next_class_screen import NextClassScreen
    from display.ui.pr_celebration import PrCelebrationScreen
    from display.ui.shoutout_screen import ShoutoutScreen
    from display.ui.status_screen import StatusScreen
    from display.ui.streak_risk_screen import StreakRiskScreen
    from display.ui.streak_screen import StreakScreen
    from display.ui.username import UsernameScreen
    from display.ui.versus_screen import VersusScreen

    return {
        'username': UsernameScreen(font_key=display['font'], color_key=display['color']),
        'discipline': DisciplinePageScreen(),
        'lifetime': LifetimeOverviewScreen(),
        'last_workout': LastWorkoutScreen(detail_interval=detail_interval),
        'pr': PrCelebrationScreen(detail_interval=detail_interval),
        'shoutout': ShoutoutScreen(),
        'status': StatusScreen(),
        'goal': GoalScreen(),
        'logo': LogoMaskScreen(),
        'streak': StreakScreen(),
        'versus': VersusScreen(),
        'countdown': CountdownScreen(),
        'journey': JourneyScreen(),
        'heatmap': HeatmapScreen(),
        'streak_risk': StreakRiskScreen(),
        'celebration': CelebrationScreen(),
        'challenge': ChallengeScreen(),
        'next_class': NextClassScreen(),
        'club': ClubScreen(),
    }


def _rival_standings(options, username, snapshot):
    """The versus page's two riders: --rival's cache, else the demo pair, else none."""
    if options.rival:
        from peloton.cache import load_snapshot

        other = load_snapshot(options.rival) or {}
        return [
            {'name': name, **{k: (snap.get('weekly_progress') or {}).get(k, 0) for k in ('workouts', 'minutes', 'output_kj')}}
            for name, snap in ((username, snapshot), (options.rival_name, other))
        ]
    if options.demo:
        return [
            {'name': username, 'workouts': 3, 'minutes': 95, 'output_kj': 612},
            {'name': 'Rival', 'workouts': 4, 'minutes': 80, 'output_kj': 540},
        ]
    return None


def _rotation_pages(snapshot, display, username, options, rivals):
    from peloton_led import build_rotation_pages

    dashboard = PreviewDashboard(display['milestones'])
    built = build_rotation_pages(snapshot, dashboard, display, username, options.height, rivals=rivals)
    # Total and discipline celebrations take turns pass by pass; show the next pass's too.
    following = build_rotation_pages(snapshot, dashboard, display, username, options.height, rivals=rivals, pass_index=1)
    if following and following[0][0] == 'celebration' and following[0] != built[0]:
        built.insert(1, following[0])
    return [('logo', None, 1.0)] + built


def _expand_streak_views(pages):
    """The board alternates weekly and daily streaks across passes; show both."""
    from display.ui.streak_screen import streak_views

    expanded = []
    for name, state, duration in pages:
        if name == 'streak':
            expanded += [(name, {**state, 'view': view}, duration) for view, _ in streak_views(state)]
        else:
            expanded.append((name, state, duration))
    return expanded


def _render_tiles(pages, screens, detail_interval, height):
    from display.ui.last_workout.rotation import LAST_WORKOUT_DETAIL_INTERVAL_SECONDS
    from display.ui.overlays.login_indicator import draw_login_indicator
    from display.ui.overlays.stale_indicator import draw_stale_indicator
    from scripts.render_demo import ImageMatrix

    tiles = []
    for name, state, duration in pages:
        for t in frame_times(name, state or {}, duration, detail_interval or LAST_WORKOUT_DETAIL_INTERVAL_SECONDS, height):
            matrix = ImageMatrix(height=height)
            screen = screens[name]
            screen.on_enter(matrix, state)
            screen.update(t)
            screen.render(matrix, state)
            if isinstance(state, dict) and state.get('login_required'):
                draw_login_indicator(matrix)
            if isinstance(state, dict) and state.get('data_stale'):
                draw_stale_indicator(matrix)
            label = name
            if isinstance(state, dict):
                label += f': {state.get("discipline") or state.get("username") or state.get("title") or ""}'
            tiles.append((f'{label} @{t:.1f}s'[:40], matrix.image))
    return tiles


def _contact_sheet(tiles, height, columns):
    tile_w, tile_h = 64 * SCALE + 12, height * SCALE + 28
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new('RGB', (tile_w * columns, tile_h * rows), '#202020')
    draw = ImageDraw.Draw(sheet)
    for index, (label, image) in enumerate(tiles):
        x, y = (index % columns) * tile_w, (index // columns) * tile_h
        sheet.paste(image.resize((64 * SCALE, height * SCALE), Image.Resampling.NEAREST), (x + 6, y + 22))
        draw.text((x + 6, y + 6), label, fill='white')
    return sheet


def render(options):
    from display.display import initialize_fonts
    from peloton.config import DEFAULTS

    display = {
        **DEFAULTS,
        'rotation': ALL_SECTIONS,
        'color': 'white',
        'journey': preview_journey(options),
        'milestones': [100, 250, 500, 1000, 2000],
        'weekly_goals': {'workouts': 5, 'minutes': 150},
    }
    detail_interval = display['last_workout_detail_interval']
    initialize_fonts(options.height)
    screens = _build_screens(display, detail_interval)
    snapshot = load_snapshot_for(options)
    username = options.username or (snapshot.get('me') or {}).get('username') or 'Rider'
    rivals = _rival_standings(options, username, snapshot)
    pages = _expand_streak_views(_rotation_pages(snapshot, display, username, options, rivals))
    if options.overlays and snapshot['summaries']:
        pages.append(('last_workout', {**snapshot['summaries'][0], 'login_required': True, 'data_stale': True}, detail_interval))
    tiles = _render_tiles(pages, screens, detail_interval, options.height)
    _contact_sheet(tiles, options.height, options.columns).save(options.out)
    print(f'{len(tiles)} frames from {len(pages)} pages -> {options.out}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--cache', help='Dashboard cache JSON, e.g. cookies-joel-dashboard-cache.json')
    source.add_argument('--demo', action='store_true', help='Use built-in demo data')
    parser.add_argument('--log', help='Workout log JSON (default: beside --cache)')
    parser.add_argument('--config', help='config.json whose journey route to show (default: built-in route)')
    parser.add_argument(
        '--insights', action='store_true', help='Show the workout-compare insight frames (as display.workout_insights does)'
    )
    parser.add_argument('--height', type=int, choices=(32, 64), default=32)
    parser.add_argument('--username', help='Name to show on the username page')
    parser.add_argument('--rival', help="Second rider's dashboard cache, for the versus page")
    parser.add_argument('--rival-name', default='Rival', help='Name for the --rival rider')
    parser.add_argument('--columns', type=int, default=5)
    parser.add_argument(
        '--no-overlays', dest='overlays', action='store_false', help='Skip the extra frame showing the login and stale-data icons'
    )
    parser.add_argument('--out', default='/tmp/peloton-rotation.png')
    render(parser.parse_args(argv))


if __name__ == '__main__':
    main()
