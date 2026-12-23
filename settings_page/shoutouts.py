"""Each rider's shoutouts, for the settings page's Shoutouts card: no HTTP, no HTML.

The display keeps the shoutouts it found in each rider's dashboard cache (`snapshot.shoutouts`,
peloton/dashboard_shoutouts.py); this reads them back through the cache's own checks. A file is read again only
when it changes, so the page doesn't re-read it each load.
"""

import logging
from pathlib import Path

from peloton.cache import load_snapshot
from settings_page.history import cache_paths

log = logging.getLogger(__name__)

_read = {}  # path -> ((mtime_ns, size), (shoutouts, look-back state))


def _shoutouts(path):
    """(shoutouts newest first, the look-back's state or None) from a rider's cache."""
    try:
        stat = path.stat()
    except OSError:
        return [], None  # no cache yet (a new board) or unreadable: nothing found yet either way
    stamp = (stat.st_mtime_ns, stat.st_size)
    cached = _read.get(path)
    if cached and cached[0] == stamp:
        return cached[1]
    snapshot = load_snapshot(path)
    if snapshot is None:
        log.warning('Could not read the shoutouts in %s', path)
    found = sorted((snapshot or {}).get('shoutouts') or [], key=lambda s: s['at'], reverse=True)
    result = (found, (snapshot or {}).get('shoutout_lookback'))
    _read[path] = (stamp, result)
    return result


def rider_shoutouts(config, config_dir, default_token):
    """[{'name', 'shoutouts', 'lookback'}] per rider: shoutouts newest first, each as the cache keeps it (`at`,
    `instructor`, `title`, `offset`, `quote`, `name_words`, ...); lookback the look-back's state
    (peloton/dashboard_lookback.py: `classes`, `checked`, `failed`, `found`, `finished_at`), None before it starts."""
    riders = []
    for name, cache in cache_paths(config, config_dir, default_token):
        found, lookback = _shoutouts(Path(cache))
        riders.append({'name': name, 'shoutouts': found, 'lookback': lookback})
    return riders


def for_page(config, config_dir, default_token):
    """rider_shoutouts() for the Shoutouts card, or None when it can't be worked out (a config the page is there to
    fix): the card then shows only its settings."""
    try:
        return rider_shoutouts(config, config_dir, default_token)
    except (TypeError, ValueError, AttributeError, KeyError) as exc:
        log.warning('Shoutouts unavailable (%s)', type(exc).__name__)
        return None
