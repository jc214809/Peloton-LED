"""The Shoutouts card: how long a shoutout's card shows, each rider's other usernames, and every shoutout found."""

from html import escape

from peloton.config import DEFAULTS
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
        'Usernames you had before, separated by commas. Your current one is always matched.',
    )


def _found(rider, zone):
    """One rider's shoutouts: the count, then one row each, newest first."""
    found = rider['shoutouts']
    count = len(found)
    head = f'<dt>{escape(rider["name"])}</dt><dd>'
    if not found:
        return head + '<span class="hint">None yet.</span></dd>'
    head += _pill('ok', f'{count} shoutout' + ('' if count == 1 else 's'))
    rows = ''.join(
        f'<li><strong>{escape(s.get("instructor") or "An instructor")}</strong> &middot; {escape(s.get("title") or "a live class")}'
        f' <span class="hint">&middot; {escape(_at(s["at"], zone))} &middot; at {_time_in_class(s["offset"])}</span>'
        f'<blockquote>{escape(s["quote"])}</blockquote></li>'
        for s in found
    )
    return head + f'<ul class="shoutouts">{rows}</ul></dd>'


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
        body += f'<h3>Shoutouts so far</h3><dl class="facts" id="shoutout-list">{"".join(_found(r, zone) for r in found)}</dl>'
    return _section(
        'shoutouts',
        'Shoutouts',
        'When an instructor calls you out in a class you took live, the board shows what they said after that '
        'workout. It reads the class captions once the replay is up, a few hours after the class.',
        body,
        'megaphone',
    )
