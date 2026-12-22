"""config.json to the settings page's form and back. No HTTP or HTML here (server.py and
page.py): apply_form takes the posted fields and returns the config to save, or what's wrong.

Only the keys the page shows change; anything else in config.json (riders' names, token and
cache paths, login variable names, the journey, keys a newer version adds) is kept as it is.
Every check is the app's own (peloton.config.validate_config), so a saved config starts the app.
"""

import copy
import re

from peloton.config import DEFAULTS, MATRIX_DEFAULTS, ROTATION_SECTIONS, WEEKLY_GOAL_KEYS, validate_config
from peloton.screen_times import least_seconds, retire_zero_times

# Marks a post as this page's whole form: switches post nothing when off, so a partial post
# would otherwise turn them all off.
FORM_FIELD = 'settings_form'

# Every rotation screen, in the app's default order: (name, label, hint).
SCREENS = (
    ('latest_workouts', 'Latest workouts', 'Each workout from your latest day, then a PR celebration when there is one.'),
    ('username', 'Name and highlights', 'Your name, then all-time totals, this week and top instructors.'),
    ('streaks', 'Streaks', 'Weekly and daily streaks, one per pass.'),
    ('versus', 'Head to head', 'This week, rider against rider. Needs two or more riders.'),
    ('total_workouts', 'Total workouts', 'Every workout, all time. Shown as long as each Lifetime page.'),
    (
        'next_milestone',
        'Next milestone',
        'A countdown when all workouts or a discipline is a few workouts from its next milestone '
        "(a discipline's: 25, 50, 100, then every 100), closest first. How close and how many pages are "
        'under Milestones. Most days there are none.',
    ),
    ('lifetime', 'Lifetime by discipline', 'All-time totals per discipline.'),
    ('journey', 'Journey', 'Miles along the journey route.'),
    ('heatmap', 'Activity heatmap', 'Minutes a day over the last 12 weeks.'),
    (
        'milestones',
        'Milestone celebrations',
        "A trophy for a milestone just reached, all workouts or one discipline's, for the rest of that day. Always first, after the logo.",
    ),
    ('goals', 'Weekly goals', "Progress toward this week's goals."),
    (
        'challenges',
        'Challenges',
        'Each Peloton challenge you joined: how far to its next tier, or the top tier earned. Only running challenges with some progress.',
    ),
    (
        'next_class',
        'Next booked class',
        'The next live or encore class you booked in the Peloton app: when, the class and the instructor. '
        'Only when one is booked. It takes over the whole panel just before the class starts (see Timing).',
    ),
    ('club', 'Club Peloton', 'Your Club Peloton level and points, and how many points to the next level.'),
)
# The Milestones card's countdown settings; blank is the app's default.
MILESTONE_KEYS = ('milestone_within', 'milestone_pages')
# Settings that are gone; saving the page tidies them out of an old config.
# compact_workout_pages and last_workout_duration went with the two-page 64x32 workout layout.
RETIRED_DISPLAY_KEYS = ('discipline_milestone_celebrate_within', 'compact_workout_pages', 'last_workout_duration')
SCREEN_NAMES = tuple(name for name, _, _ in SCREENS)
# Screens timed by another one's setting rather than their own.
SHARED_DURATION = {'total_workouts': 'lifetime'}

# Seconds settings in display: (key, label, hint). Blank is the app's default.
TIMING = (
    ('overview_duration', 'Each page', 'For any screen without its own time in Rotation.'),
    ('last_workout_detail_interval', 'Each workout stat', 'How long each stat shows on a workout page.'),
    ('logo_duration', 'Logo', 'At start-up and between riders (once per cycle with one rider).'),
    ('refresh_interval', 'Check Peloton every', 'How often to look for new workouts. 300 (5 minutes) is plenty; much less only adds load.'),
)

# The Timing card's least values: a time is never 0 (a screen is switched off instead, and the logo has
# its own switch).
TIMING_LEAST = {'overview_duration': 1, 'last_workout_detail_interval': 1, 'logo_duration': 1}

COLORS = ('white', 'gold', 'red', 'disney_blue', 'down')
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
STREAK_REMINDER_DEFAULT = 5  # peloton.config.DEFAULTS: Saturday

PANEL_SIZES = ('64x64', '64x32')
# The Panel card's matrix settings, (key, label, hint); the rest are under Advanced. Rows and
# columns are the Panel size dropdown's.
PANEL_FIELDS = (
    ('brightness', 'Brightness', '1 to 100. A day and night schedule, when on, takes over from it.'),
    (
        'gpio_mapping',
        'GPIO mapping',
        "How the panel is wired to the Pi. adafruit-hat-pwm needs the Pi's onboard audio off: after "
        'choosing it, run the installer again, which offers to turn it off.',
    ),
    ('pixel_mapper', 'Rotation', 'Which way up the panel is mounted.'),
    ('slowdown_gpio', 'GPIO slowdown', '0 to 4: higher for a faster Pi whose panel flickers.'),
    ('pwm_lsb_nanoseconds', 'PWM timing', 'Lower is a faster refresh; raise it if colours look wrong.'),
)
SIZE_KEYS = ('rows', 'cols')
SWITCH_KEYS = ('show_refresh', 'no_hardware_pulse')
# Rotation's choices: --led-pixel-mapper values. A saved one not here is offered as it is.
ROTATIONS = (
    ('Rotate:180', 'Upside down (Rotate:180)'),
    ('Rotate:90', 'A quarter turn (Rotate:90)'),
    ('Rotate:270', 'Three quarters (Rotate:270)'),
    ('Mirror:H', 'Mirrored left to right (Mirror:H)'),
    ('Mirror:V', 'Mirrored top to bottom (Mirror:V)'),
)


def advanced_keys():
    """The matrix settings under Advanced: every one not in Panel."""
    shown = {key for key, _, _ in PANEL_FIELDS} | set(SIZE_KEYS)
    return [key for key in MATRIX_DEFAULTS if key not in shown]


def section(config, key):
    """config[key] when it's an object, else {} (a broken config still shows a page)."""
    value = config.get(key)
    return value if isinstance(value, dict) else {}


def riders(config):
    """config.json's riders that have a name: [(index, rider)]."""
    users = config.get('users')
    return [
        (i, u) for i, u in enumerate(users if isinstance(users, list) else []) if isinstance(u, dict) and isinstance(u.get('name'), str)
    ]


def rotation_rows(display):
    """[(name, on)] for the Rotation card: the rotation's screens in its order, then the others."""
    rotation = display.get('rotation')
    rotation = rotation if isinstance(rotation, list) else list(DEFAULTS['rotation'])
    chosen = [name for name in rotation if name in SCREEN_NAMES]
    return [(name, True) for name in dict.fromkeys(chosen)] + [(n, False) for n in SCREEN_NAMES if n not in chosen]


def duration_fallback(display, name):
    """What a screen's blank time is: the display setting the app falls back to."""
    key = {'latest_workouts': 'last_workout_duration', 'username': 'duration'}.get(name, 'overview_duration')
    return display.get(key, DEFAULTS[key])


def board_rows(matrix):
    """The panel's rows, as the board reads them (MATRIX_DEFAULTS when config.json doesn't say)."""
    rows = matrix.get('rows', MATRIX_DEFAULTS['rows']) if isinstance(matrix, dict) else None
    return rows if isinstance(rows, int) and not isinstance(rows, bool) else MATRIX_DEFAULTS['rows']


def panel_size(matrix):
    """config.json's matrix size as "64x32"; the app's 64x64 where unset."""
    return f'{matrix.get("cols") or MATRIX_DEFAULTS["cols"]}x{matrix.get("rows") or MATRIX_DEFAULTS["rows"]}'


def number_text(value):
    """A saved number as a field shows it: "" for none, 4 not 4.0."""
    if value is None or isinstance(value, bool):
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# The Milestones card's Which workouts count choices, by `workout_counts` value (peloton/stats/totals.py COUNT_KINDS).
WORKOUT_COUNTS = (('overall', 'Overall: every workout'), ('peloton', 'Peloton: no imported workouts'))


def milestones_text(values):
    return ', '.join(str(v) for v in values) if isinstance(values, list) else ''


def _number(text):
    """A typed number as int or float; anything else stays text, for validate_config to name."""
    if re.fullmatch(r'-?\d+', text):
        return int(text)
    if re.fullmatch(r'-?(\d+\.\d*|\.\d+)', text):
        return float(text)
    return text


def _milestones(text):
    """ "100, 250 500" as [100, 250, 500], sorted and once each when they're all whole numbers."""
    values = [_number(part) for part in re.split(r'[\s,]+', text) if part]
    if all(isinstance(v, int) for v in values):
        return sorted(set(values))
    return values


def _seconds(value):
    return f'{value:g} second{"" if value == 1 else "s"}'


def _one(form, name, default=''):
    """The first posted value of a field, stripped; `default` when it wasn't posted or is empty."""
    return (form.get(name) or [default])[0].strip()


def _checked(form, name):
    """Whether a switch was posted on (an unticked one posts nothing)."""
    return _one(form, name) == 'on'


def _part(owner, key):
    """owner[key] as an object, making it one when it's missing or something else."""
    if not isinstance(owner.get(key), dict):
        owner[key] = {}
    return owner[key]


def _set_or_drop(form, owner, key, field, parse=_number):
    """owner[key] from a posted field, parsed; the key goes when the field is blank."""
    text = _one(form, field)
    if text:
        owner[key] = parse(text)
    else:
        owner.pop(key, None)


def _apply_display_basics(form, new, display, problems):
    """Display card: name, font, colour and the streak reminder day."""
    _set_or_drop(form, display, 'username', 'username', str)
    display['font'] = _one(form, 'font', display.get('font', DEFAULTS['font']))
    display['color'] = _one(form, 'color', display.get('color', DEFAULTS['color']))
    reminder = _one(form, 'streak_reminder_day', str(STREAK_REMINDER_DEFAULT))
    display['streak_reminder_day'] = None if reminder == 'off' else _number(reminder)


def _apply_rotation(form, new, display, problems):
    """Rotation and Timing cards: the screens in page order, the ones switched on; each one's own time, blank
    for the fallback; the Timing seconds and the logo and insights switches."""
    order = [name for name in form.get('rotation_order', []) if name in SCREEN_NAMES]
    display['rotation'] = [name for name in dict.fromkeys(order) if _checked(form, f'rotation_on_{name}')]
    durations = display.get('screen_durations')
    durations = dict(durations) if isinstance(durations, dict) else {}
    for name in SCREEN_NAMES:
        if name in SHARED_DURATION or f'duration_{name}' not in form:
            continue
        _set_or_drop(form, durations, name, f'duration_{name}')
    durations.pop('latest_workouts', None)  # each workout page lasts every stat once: no time of its own
    display['screen_durations'] = durations
    for key, _, _ in TIMING:
        _set_or_drop(form, display, key, key)
    display['show_logo'] = _checked(form, 'show_logo')
    display['workout_insights'] = _checked(form, 'workout_insights')


def _apply_schedules(form, new, display, problems):
    """Schedules card: the time zone, the day and night brightness and the quiet-hours refresh."""
    _set_or_drop(form, display, 'timezone', 'timezone', str)
    if _checked(form, 'brightness_schedule'):
        display['brightness_schedule'] = {
            'day': _number(_one(form, 'bright_day')),
            'night': _number(_one(form, 'bright_night')),
            'day_start': _one(form, 'day_start'),
            'night_start': _one(form, 'night_start'),
        }
    else:
        display['brightness_schedule'] = None
    if _checked(form, 'refresh_schedule'):
        old = display.get('refresh_schedule') if isinstance(display.get('refresh_schedule'), dict) else {}
        display['refresh_schedule'] = {
            **{k: v for k, v in old.items() if k == 'timezone'},  # its own zone, set by hand, stays
            'quiet_start': _one(form, 'quiet_start'),
            'quiet_end': _one(form, 'quiet_end'),
            'quiet_interval': _number(_one(form, 'quiet_interval')),
        }
    else:
        display['refresh_schedule'] = None


def _apply_goals_and_milestones(form, new, display, problems):
    """Goals and Milestones cards: everyone's weekly goals and milestones, the countdown settings, the
    next-class takeover; old settings that are gone are tidied out."""
    display['weekly_goals'] = {key: _number(_one(form, f'goal_{key}') or '0') for key in WEEKLY_GOAL_KEYS}
    display['milestones'] = _milestones(_one(form, 'milestones'))
    _set_or_drop(form, display, 'milestone_step', 'milestone_step')
    for key in MILESTONE_KEYS:
        _set_or_drop(form, display, key, key)
    _set_or_drop(form, display, 'next_class_takeover_minutes', 'next_class_takeover_minutes')  # 0 is off, blank is 5
    for key in RETIRED_DISPLAY_KEYS:
        display.pop(key, None)


def _apply_riders(form, new, display, problems):
    """Each rider's own username, weekly goals and milestones (blank for everyone's); a rider list that no
    longer matches the page is a problem."""
    for index, user in riders(new):
        if f'rider_{index}_name' not in form:
            continue
        if _one(form, f'rider_{index}_name') != user['name']:
            problems.append('The riders in config.json changed since this page loaded: reload it and try again.')
            break
        _set_or_drop(form, user, 'username', f'rider_{index}_username', str)
        goals = {key: _one(form, f'rider_{index}_{key}') for key in WEEKLY_GOAL_KEYS}
        if any(goals.values()):
            user['weekly_goals'] = {key: _number(text or '0') for key, text in goals.items()}
        else:
            user.pop('weekly_goals', None)
        _set_or_drop(form, user, 'milestones', f'rider_{index}_milestones', _milestones)


def _apply_workout_counts(form, new, display, problems):
    """Milestones card's Which workouts count: everyone's (Overall, the default, saves no key) and each rider's
    (blank uses everyone's). A form without the fields leaves them alone."""
    if 'workout_counts' in form:
        _set_or_drop(form, display, 'workout_counts', 'workout_counts', str)
        if display.get('workout_counts') == DEFAULTS['workout_counts']:
            display.pop('workout_counts')
    for index, user in riders(new):
        if f'rider_{index}_workout_counts' in form and _one(form, f'rider_{index}_name') == user['name']:
            _set_or_drop(form, user, 'workout_counts', f'rider_{index}_workout_counts', str)


def _usernames(text):
    return [name for name in dict.fromkeys(part.strip().lstrip('@') for part in re.split(r'[,\s]+', text)) if name]


def _apply_shoutouts(form, new, display, problems):
    """Shoutouts card: the card's hours (blank is the default) and the other usernames each rider had (blank: none).
    A form without the fields leaves them alone."""
    if 'shoutout_hours' in form:
        _set_or_drop(form, display, 'shoutout_hours', 'shoutout_hours')
    if 'shoutout_usernames' in form:
        _set_or_drop(form, display, 'shoutout_usernames', 'shoutout_usernames', _usernames)
    for index, user in riders(new):
        if f'rider_{index}_shoutout_usernames' in form and _one(form, f'rider_{index}_name') == user['name']:
            _set_or_drop(form, user, 'shoutout_usernames', f'rider_{index}_shoutout_usernames', _usernames)


def _apply_matrix_field(form, matrix, key):
    """One matrix setting from its posted field, when posted: blank is the app's default."""
    field = f'matrix_{key}'
    if field not in form:
        return
    text = _one(form, field)
    if text == '':
        matrix.pop(key, None)
    elif key in SWITCH_KEYS:
        matrix[key] = text == 'true'
    elif key in ('gpio_mapping', 'pixel_mapper', 'rgb_sequence'):
        matrix[key] = text
    else:
        matrix[key] = _number(text)


def _apply_panel(form, new, display, problems):
    """Panel and Advanced cards: the size and the matrix settings."""
    matrix = _part(new, 'matrix')
    if 'panel_size' in form:
        found = re.fullmatch(r'(\d+)x(\d+)', _one(form, 'panel_size'))
        if found:
            matrix['cols'], matrix['rows'] = int(found.group(1)), int(found.group(2))
        else:
            problems.append(f'Panel size should be like 64x32, not {_one(form, "panel_size")!r}.')
    for key in [k for k, _, _ in PANEL_FIELDS] + advanced_keys():
        _apply_matrix_field(form, matrix, key)


# The form's sections in the order they apply (each reads the config the ones before it left).
FORM_SECTIONS = (
    _apply_display_basics,
    _apply_rotation,
    _apply_schedules,
    _apply_goals_and_milestones,
    _apply_riders,
    _apply_workout_counts,
    _apply_shoutouts,
    _apply_panel,
)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _screen_time_problems(new, display):
    """A saved screen time under what its screen needs on this panel; 0 is never one (switch a screen off)."""
    labels = {name: label for name, label, _ in SCREENS}
    rows = board_rows(new.get('matrix'))
    problems = []
    for name in SCREEN_NAMES:  # switched off too: a saved time is never under its screen's need
        least = least_seconds(name, rows)
        value = display['screen_durations'].get(name)
        if _is_number(value) and value < least:
            problems.append(f'{labels[name]} needs at least {_seconds(least)}. To hide it, switch it off.')
    return problems


def _timing_problems(display):
    """A Timing card seconds value under its least."""
    problems = []
    for key, label, _ in TIMING:
        value, least = display.get(key), TIMING_LEAST.get(key)
        if least and _is_number(value) and value < least:
            problems.append(
                f'{label} needs at least {_seconds(least)}' + ('. To hide the logo, switch it off.' if key == 'logo_duration' else '.')
            )
    return problems


def apply_form(config, form):
    """(the config to save, [problems]) from the posted form: {field: [values]}, as
    urllib.parse.parse_qs(..., keep_blank_values=True) gives it. With any problem, nothing
    should be saved."""
    if FORM_FIELD not in form:
        return config, ["That wasn't the settings form: reload the page and try again."]
    new = copy.deepcopy(config)
    problems = []
    # An older config's 0 seconds meant "off": save it as the switch it meant (peloton.screen_times).
    retire_zero_times(new.get('display'), ROTATION_SECTIONS, DEFAULTS['rotation'])
    new['debug'] = _checked(form, 'debug')
    display = _part(new, 'display')
    for apply_section in FORM_SECTIONS:
        apply_section(form, new, display, problems)
    problems += _screen_time_problems(new, display) + _timing_problems(display)
    if not problems:
        try:
            validate_config(copy.deepcopy(new), 'config.json')
        except ValueError as exc:
            problems.append(str(exc).removeprefix('config.json: '))
    return new, problems
