"""The Shoutouts card: how long a shoutout's card shows, each rider's other usernames, and every shoutout found."""

from html import escape

from peloton.config import DEFAULTS
from peloton.selection import normalize_discipline
from peloton.workouts.insight_lines import ordinal
from settings_page.form import riders
from settings_page.page.widgets import _at, _field, _input, _number, _pill, _section

HOURS_MAX = 336


def _time_in_class(seconds):
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    return f'{hours}:{rest // 60:02d}:{rest % 60:02d}' if hours else f'{rest // 60}:{rest % 60:02d}'


def _names(value):
    return ', '.join(value) if isinstance(value, list) else ''


def _usernames_field(name, label, value):
    return _field(
        name,
        label,
        _input(name, _names(value), extra=' autocomplete="off" spellcheck="false" placeholder="None"'),
        'Usernames you had before, separated by commas. Your current one is always matched. Adding one makes the '
        'board look back through your past milestone and birthday live classes for it.',
    )


def _plural(count, noun, plural=None):
    return f'{count} {noun if count == 1 else plural or noun + "s"}'


def lookback_line(state, zone):
    """Where the look-back through past live classes is, in a sentence (peloton/dashboard_lookback.py)."""
    if not isinstance(state, dict):
        return 'Looks back through past milestone and birthday live classes once the board has your whole history.'
    classes, failed = state.get('classes'), len(state.get('failed') or [])
    if state.get('finished_at') is not None:
        when_done = escape(_at(state['finished_at'], zone))
        kinds = _plural(classes or 0, 'milestone or birthday class', 'milestone or birthday classes')
        line = f'Looked back {when_done}: {kinds}, {_plural(state.get("found") or 0, "shoutout")} found'
        return line + (f'; {failed} couldn&rsquo;t be read (tried again when the display restarts).' if failed else '.')
    if classes is None:
        return 'Looking back: reading your workout history.'
    done = len(state.get('checked') or []) + failed
    return f'Looking back: {min(done, classes)} of {_plural(classes, "class", "classes")} checked, one at a time.'


# What a milestone counts, by discipline (the rest are named: 100th Tread Boot Camp, 500th Strength).
_NOUNS = {'cycling': 'Ride', 'running': 'Run', 'walking': 'Walk', 'rowing': 'Row'}


def occasion_labels(shoutout):
    """What the class was for the rider, one pill each (Joel, 2026-12-22): '100th Tread Boot Camp', 'Birthday';
    [] for neither, or an entry saved before this was kept."""
    milestone = shoutout.get('milestone')
    labels = []
    if isinstance(milestone, int) and not isinstance(milestone, bool) and milestone > 0:
        key = normalize_discipline(shoutout.get('discipline') or '')
        noun = _NOUNS.get(key) or (key.replace('_', ' ').title().replace('Bootcamp', 'Boot Camp') if key else 'Class')
        labels.append(f'{ordinal(milestone).lower()} {noun}')
    if shoutout.get('birthday') is True:
        labels.append('Birthday')
    return labels


def _occasion(shoutout):
    return ''.join(f' {_pill("ok", label)}' for label in occasion_labels(shoutout))


def _found(rider, zone):
    """One rider's shoutouts, stacked so the name heads its own list (Joel, 2026-12-23: the side-by-side grid
    floated the name mid-list): the name and count, where the look-back is, then one card each, newest first."""
    found = rider['shoutouts']
    head = escape(rider['name']) + (f' {_pill("ok", _plural(len(found), "shoutout"))}' if found else '')
    lookback = f'<p class="hint">{lookback_line(rider.get("lookback"), zone)}</p>'
    if not found:
        return f'<div class="shoutout-rider"><h4>{head}</h4><p class="hint">None yet.</p>{lookback}</div>'
    rows = ''.join(
        f'<li><div class="shoutout-head"><span><strong>{escape(s.get("instructor") or "An instructor")}</strong>'
        f' &middot; {escape(s.get("title") or "a live class")}</span>{_occasion(s)}</div>'
        f'<p class="hint">{escape(_at(s["at"], zone))} &middot; at {_time_in_class(s["offset"])}</p>'
        f'<blockquote>{escape(s["quote"])}</blockquote></li>'
        for s in found
    )
    return f'<div class="shoutout-rider"><h4>{head}</h4>{lookback}<ul class="shoutouts">{rows}</ul></div>'


def shoutouts_card(config, display, found=None, zone=None):
    """The window, each rider's other usernames, and each rider's shoutouts (settings_page.shoutouts.rider_shoutouts:
    None leaves the list off). display: the config's display section as saved."""
    hours = display.get('shoutout_hours')
    body = _field(
        'shoutout_hours',
        'Show for',
        _number('shoutout_hours', hours, DEFAULTS['shoutout_hours'], f' max="{HOURS_MAX}" step="1"', 'h', least=1),
        'How long the card shows from the first time it plays, on every pass. Blank is 48 hours.',
    )
    rider_list = riders(config)
    if rider_list:
        body += ''.join(
            _usernames_field(f'rider_{i}_shoutout_usernames', rider['name'], rider.get('shoutout_usernames')) for i, rider in rider_list
        )
    else:
        body += _usernames_field('shoutout_usernames', 'Other usernames', display.get('shoutout_usernames'))
    if found is not None:
        body += f'<h3>Shoutouts so far</h3><div class="shoutout-list" id="shoutout-list">{"".join(_found(r, zone) for r in found)}</div>'
    return _section(
        'shoutouts',
        'Shoutouts',
        'When an instructor calls you out in a class you took live, the board shows what they said after that '
        'workout. It reads the class captions once the replay is up, a few hours after the class, and looks back once '
        'through your past live classes that were a milestone or on your birthday.',
        body,
        'megaphone',
    )
