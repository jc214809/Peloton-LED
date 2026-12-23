"""`LookbackMixin`: look back once through the rider's past live classes for shoutouts (ROADMAP 39; docs/dev/DATA.md,
Shoutouts).

The forward check (`dashboard_shoutouts`) reads every live class from the day the board starts doing it. This one
walks the rider's whole workout history once (about 22 pages of 100 for 2,000 workouts) and reads the captions of
the past live classes worth it: ones where the rider's count of that discipline was a milestone (Joel, 2026-12-22:
"only do it for milestone classes when looking back"), and ones on the rider's birthday. One class at a time,
`LOOKBACK_PAUSE_SECONDS` apart, in its own thread, saving after each, so a restart resumes where it stopped.

It starts by itself: the first time the board runs it, and again whenever the names it looks for change (a new
`shoutout_usernames` entry, a new leaderboard name). Shoutouts it finds go on the settings page's list, not the
board's card (they're first "shown" at the class's start, so their window is long over). A class it couldn't read
(stream limit, network) ends the run and it resumes an hour later; after `LOOKBACK_TRIES` the class is left out,
and tried once more each time the display starts.
"""

import logging
import threading
import time

import requests

from .dashboard_shoutouts import (
    KEEP_SHOUTOUTS,
    SHOUTOUT_GIVE_UP_SECONDS,
    SHOUTOUT_RETRY_SECONDS,
    _milestones,
    _reason,
    _Settled,
    occasion,
    shoutout_entry,
)
from .feeds.shoutouts import find_shoutout, is_milestone, live_class, on_birthday, parse_cues

logger = logging.getLogger('peloton-led.dashboard')

# History pages for the walk, and the pause between pages and between classes (one stream each).
LOOKBACK_PAGE_SIZE = 100
LOOKBACK_PAGE_PAUSE_SECONDS = 1.0
LOOKBACK_PAUSE_SECONDS = 20.0
# A class whose captions failed this many runs in a row is left out (until the display starts again).
LOOKBACK_TRIES = 3


def _slim(workout):
    """What the milestone count needs of a history row."""
    return {key: workout.get(key) for key in ('fitness_discipline', 'start_time', 'status')}


def lookback_classes(rows, count_totals, month_day, tz, now):
    """The past live classes to look back at, oldest first: [(live, milestones, birthday)] for each live class that
    ended over a day ago (newer ones are the forward check's) and was a milestone or on the rider's birthday. Its
    `posted` isn't asked: a history row often has no `vod_stream_url` for an old class (71 of Joel's 197 live
    classes, 2026-12-22), and a retired one answers 3030, which settles it."""
    slim = [_slim(row) for row in rows if isinstance(row, dict)]
    found = []
    for row in rows:
        live = live_class(row)
        if live is None or now - live['end'] <= SHOUTOUT_GIVE_UP_SECONDS:
            continue
        milestones = _milestones(live, slim, count_totals)
        birthday = on_birthday(live['start'], month_day, tz)
        if birthday or any(is_milestone(m) for m in milestones):
            found.append((live, milestones, birthday))
    return sorted(found, key=lambda item: item[0]['start'])


def lookback_key(handles):
    """The names a look-back looked for, as kept in its state: a change starts a new one."""
    return sorted({h.lower() for h in handles})


class LookbackMixin:
    def _init_lookback_state(self):
        self._lookback_thread = None
        # Monotonic time before which a paused look-back doesn't start again.
        self._lookback_resume_at = 0.0
        # {workout ID: failed runs} this process; at LOOKBACK_TRIES the class goes in the state's `failed`.
        self._lookback_tries = {}
        # Whether this process has already given the classes left out (`failed`) another try.
        self._lookback_retried_failed = False

    def _lookback_running(self):
        return self._lookback_thread is not None and self._lookback_thread.is_alive()

    def _maybe_look_back(self, client, me, count_totals):
        """Start (or resume) the look-back when it's due: once the workout log's first download is done (not two
        history walks at once), never while one runs or after a stop."""
        handles = self._shoutout_handles(me)
        if not handles or not (me or {}).get('id') or self._lookback_running() or self._history_running() or self._stop.is_set():
            return
        with self._log_lock:
            if self._log is None or not self._log.complete:
                return
        if time.monotonic() < self._lookback_resume_at:
            return
        key = lookback_key(handles)
        with self._lock:
            state = self._data.get('shoutout_lookback')
            if not isinstance(state, dict) or state.get('handles') != key:
                state = {'handles': key, 'classes': None, 'checked': [], 'failed': [], 'found': 0, 'finished_at': None}
                self._data['shoutout_lookback'] = state
                logger.info('Shoutout look-back starting for %s', self.cache_path.name)
            elif state.get('finished_at') is not None:
                retry = bool(state.get('failed')) and not self._lookback_retried_failed
                if not retry and not _unknown_occasions(self._data):
                    return
                if retry:
                    state = {**state, 'failed': [], 'finished_at': None}
                    self._data['shoutout_lookback'] = state
            self._lookback_retried_failed = True
        self._lookback_thread = threading.Thread(
            target=self._look_back, args=(client, me, handles, count_totals), name='peloton-shoutout-lookback', daemon=True
        )
        self._lookback_thread.start()

    def _look_back(self, client, me, handles, count_totals):
        """Walk the history, then check each class not yet checked. A failure pauses it for an hour."""
        try:
            rows = []
            for _, page_rows, _ in client.iter_workout_pages(me['id'], LOOKBACK_PAGE_SIZE):
                rows.extend(page_rows)
                if self._stop.wait(LOOKBACK_PAGE_PAUSE_SECONDS):
                    return
        except (OSError, ValueError, requests.RequestException) as exc:
            logger.warning('Shoutout look-back paused reading the history (%s); resuming in an hour', _reason(exc))
            self._lookback_resume_at = time.monotonic() + SHOUTOUT_RETRY_SECONDS
            return
        tz = self.config.get('timezone') or (me or {}).get('timezone')
        self._fill_occasions(rows, count_totals, tz)
        classes = lookback_classes(rows, count_totals, self._birth_month_day, tz, time.time())
        del rows
        self._update_lookback(classes=len(classes))
        logger.info('Shoutout look-back: %d milestone and birthday live classes', len(classes))
        for live, milestones, birthday in classes:
            with self._lock:
                state = self._data['shoutout_lookback']
                done = set(state['checked']) | set(state['failed'])
            if live['workout_id'] in done:
                continue
            if not self._look_back_at(client, live, handles, milestones, birthday):
                self._lookback_resume_at = time.monotonic() + SHOUTOUT_RETRY_SECONDS
                return
            if self._stop.wait(LOOKBACK_PAUSE_SECONDS):
                return
        with self._lock:
            state = self._data['shoutout_lookback']
        self._update_lookback(finished_at=time.time())
        logger.info(
            'Shoutout look-back finished: %d classes, %d shoutouts, %d left out', state['classes'], state['found'], len(state['failed'])
        )

    def _fill_occasions(self, rows, count_totals, tz):
        """Give each shoutout saved before `milestone` and `birthday` were kept what its class was (from the walked
        history: no stream); one whose workout isn't there gets neither a milestone nor a birthday."""
        with self._lock:
            wanted = {s['workout_id'] for s in self._data.get('shoutouts') or [] if 'birthday' not in s}
        if not wanted:
            return
        slim = [_slim(row) for row in rows if isinstance(row, dict)]
        found = {}
        for row in rows:
            live = live_class(row)
            if live is not None and live['workout_id'] in wanted:
                found[live['workout_id']] = occasion(
                    _milestones(live, slim, count_totals), on_birthday(live['start'], self._birth_month_day, tz)
                )
        with self._lock:
            self._data['shoutouts'] = [
                {**s, **found.get(s['workout_id'], occasion((), False))} if s['workout_id'] in wanted else s
                for s in self._data.get('shoutouts') or []
            ]
        logger.info('Shoutout look-back: filled in what %d earlier shoutouts were for', len(wanted))
        self._update_lookback()

    def _look_back_at(self, client, live, handles, milestones, birthday):
        """Check one class. False when it failed in a way that may pass later (the run pauses)."""
        identity = live['workout_id']
        with self._lock:
            known = any(s.get('workout_id') == identity for s in self._data.get('shoutouts') or [])
        if known:
            self._update_lookback(checked=identity)
            return True
        try:
            cues = parse_cues(self._class_captions(client, live['ride_id']))
        except _Settled as exc:
            logger.info('Shoutout look-back: no captions for %s (%s)', identity[:8], exc)
            self._update_lookback(checked=identity)
            return True
        except (requests.RequestException, ValueError) as exc:
            tries = self._lookback_tries[identity] = self._lookback_tries.get(identity, 0) + 1
            logger.warning('Shoutout look-back for %s failed (%s), try %d of %d', identity[:8], _reason(exc), tries, LOOKBACK_TRIES)
            if tries >= LOOKBACK_TRIES:
                self._update_lookback(failed=identity)
            return False
        entry = shoutout_entry(live, find_shoutout(cues, handles, milestones, birthday), milestones, birthday)
        logger.info('Shoutout look-back for %s: %s', identity[:8], 'called out' if entry else 'not called out')
        self._update_lookback(checked=identity, entry=entry)
        return True

    def _update_lookback(self, classes=None, checked=None, failed=None, entry=None, finished_at=None):
        """Change the look-back's state (and keep a found shoutout, its card already past), saved at once."""
        with self._lock:
            state = dict(self._data['shoutout_lookback'])
            if classes is not None:
                state['classes'] = classes
            if checked:
                state['checked'] = state['checked'] + [checked]
            if failed:
                state['failed'] = state['failed'] + [failed]
            if finished_at is not None:
                state['finished_at'] = finished_at
            if entry:
                state['found'] += 1
                kept = [s for s in self._data.get('shoutouts') or [] if s.get('workout_id') != entry['workout_id']]
                self._data['shoutouts'] = sorted(kept + [entry], key=lambda s: s['at'])[-KEEP_SHOUTOUTS:]
                self._data['shoutout_shown_at'] = {**(self._data.get('shoutout_shown_at') or {}), entry['workout_id']: entry['at']}
            self._data['shoutout_lookback'] = state
        try:
            self._persist_snapshot()
        except (OSError, TypeError, ValueError) as exc:
            logger.warning('Could not persist the shoutout look-back (%s)', type(exc).__name__)


def _unknown_occasions(data):
    """Whether any shoutout was saved before what its class was for (`milestone`, `birthday`) was kept."""
    return any('birthday' not in s for s in data.get('shoutouts') or [] if isinstance(s, dict))
