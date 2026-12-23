"""`ShoutoutMixin`: whether an instructor called the rider out in a class they took live, from the class's captions
(ROADMAP 38; the board's use: docs/dev/DATA.md, the stream steps: docs/PELOTON-API.md).

Per live class, once its replay is up (the workout row's `vod_stream_url`, so no request until then): open a stream,
read the manifest, the English captions playlist and its caption file (~57 KB for 45 minutes), close the stream. A
failure (the account's stream limit, a network error) asks again after an hour, until a day after the class.
About 20 live classes a year, 5 requests each. Found shoutouts are kept in the snapshot (`shoutouts`), checked
classes in `shoutout_checked`, so a restart never streams a class twice. Nothing here fails a refresh.
"""

import logging
import time

import requests

from .feeds.shoutouts import (
    NOT_AVAILABLE,
    STREAM_LIMIT,
    birth_month_day,
    caption_segments,
    captions_playlist,
    find_shoutout,
    is_milestone,
    live_class,
    on_birthday,
    parse_cues,
    stream_error,
    stream_handle,
)
from .selection import normalize_discipline

logger = logging.getLogger('peloton-led.dashboard')

# A failed caption check is asked again after this long, and given up a day after the class ends.
SHOUTOUT_RETRY_SECONDS = 3600
SHOUTOUT_GIVE_UP_SECONDS = 24 * 3600
# How many found shoutouts and checked classes the snapshot keeps (about 20 live classes a year).
KEEP_SHOUTOUTS = 200
KEEP_CHECKED = 256


class _Settled(Exception):
    """This class's captions won't ever answer (retired, no English captions): don't ask again."""


class ShoutoutMixin:
    def _init_shoutout_state(self):
        # {workout ID: monotonic time to ask again}, after a failed check.
        self._shoutout_retry = {}
        # The rider's birthday as (month, day), from the profile (`_profile`); in memory only.
        self._birth_month_day = None

    def _note_birthday(self, profile):
        """Keep the month and day of the profile's birthday (for birthday shoutouts), never the year or the snapshot."""
        self._birth_month_day = birth_month_day(profile.get('birthday')) if isinstance(profile, dict) else None

    def _shoutout_handles(self, me):
        """The rider's current leaderboard name, then the other names they've used (display.shoutout_usernames)."""
        names = [(me or {}).get('username')] + list(self.config.get('shoutout_usernames') or [])
        return [n for n in dict.fromkeys(n.strip() for n in names if isinstance(n, str)) if n]

    def _refresh_shoutouts(self, client, me, workouts, count_totals, now=None):
        """Check each live class from the recent workouts whose replay is up and that wasn't checked yet."""
        handles = self._shoutout_handles(me)
        if not handles:
            return
        now = time.time() if now is None else now
        tz = self.config.get('timezone') or (me or {}).get('timezone')
        with self._lock:
            checked = set(self._data.get('shoutout_checked') or [])
        for workout in workouts:
            live = live_class(workout)
            if live is None or live['workout_id'] in checked:
                continue
            if now - live['end'] > SHOUTOUT_GIVE_UP_SECONDS:
                if live['posted']:
                    logger.info('Shoutout check for %s given up a day after the class', live['workout_id'][:8])
                self._settle_shoutout(live['workout_id'], None)
                continue
            if not live['posted'] or time.monotonic() < self._shoutout_retry.get(live['workout_id'], 0):
                continue
            live['birthday'] = on_birthday(live['start'], self._birth_month_day, tz)
            self._check_shoutout(client, live, handles, _milestones(live, workouts, count_totals))

    def _check_shoutout(self, client, live, handles, milestones):
        identity = live['workout_id']
        try:
            cues = parse_cues(self._class_captions(client, live['ride_id']))
        except _Settled as exc:
            logger.info('No captions for %s (%s)', identity[:8], exc)
            self._settle_shoutout(identity, None)
            return
        except (requests.RequestException, ValueError) as exc:
            logger.warning('Shoutout check for %s failed (%s); asking again in an hour', identity[:8], _reason(exc))
            self._shoutout_retry[identity] = time.monotonic() + SHOUTOUT_RETRY_SECONDS
            return
        found = find_shoutout(cues, handles, milestones, live.get('birthday', False))
        logger.info('Shoutout check for %s: %s', identity[:8], 'called out' if found else f'not called out ({len(cues)} cues)')
        self._settle_shoutout(identity, shoutout_entry(live, found, milestones, live.get('birthday', False)))

    def _class_captions(self, client, ride_id):
        """The class's English captions (WebVTT), with the stream it opened closed again. Raises _Settled when the
        class has none, ValueError or a requests error when it may answer later."""
        status, body = client.open_class_stream(ride_id)
        code = stream_error(body)
        if status != 200:
            if code == NOT_AVAILABLE or status == 404:
                raise _Settled(f'class not available, {status}')
            raise ValueError('stream limit reached' if code == STREAM_LIMIT else f'stream refused, {status} {code}')
        handle = stream_handle(body)
        if handle is None:
            raise ValueError('stream answer has no URL')
        url, history = handle
        try:
            playlist = captions_playlist(client.get_signed_text(url), url)
            if playlist is None:
                raise _Settled('no English captions')
            segments = caption_segments(client.get_signed_text(playlist), playlist)
            if not segments:
                raise ValueError('captions playlist lists no files')
            return '\n'.join(client.get_signed_text(segment) for segment in segments)
        finally:
            if history:
                self._close_stream(client, history)

    @staticmethod
    def _close_stream(client, history):
        try:
            status = client.close_class_stream(history)
        except requests.RequestException as exc:
            logger.warning('Could not close caption stream (%s)', _reason(exc))
            return
        if status >= 400:
            logger.warning('Closing caption stream answered %s', status)

    def _settle_shoutout(self, identity, entry):
        """Record a class as checked (and its shoutout, when found), saved at once."""
        self._shoutout_retry.pop(identity, None)
        with self._lock:
            self._data['shoutout_checked'] = ([i for i in self._data.get('shoutout_checked') or [] if i != identity] + [identity])[
                -KEEP_CHECKED:
            ]
            if entry:
                kept = [s for s in self._data.get('shoutouts') or [] if s.get('workout_id') != identity]
                self._data['shoutouts'] = (kept + [entry])[-KEEP_SHOUTOUTS:]
        try:
            self._persist_snapshot()
        except (OSError, TypeError, ValueError) as exc:
            logger.warning('Could not persist shoutout state (%s)', type(exc).__name__)

    def acknowledge_shoutout(self, workout_id, now=None):
        """Record a shoutout card's first showing: its window starts then. Saved at once."""
        if not workout_id:
            return
        now = time.time() if now is None else now
        with self._lock:
            shown = dict(self._data.get('shoutout_shown_at') or {})
            if workout_id in shown:
                return
            shown[workout_id] = now
            self._data['shoutout_shown_at'] = shown
        try:
            self._persist_snapshot()
        except (OSError, TypeError, ValueError) as exc:
            logger.warning('Could not persist shoutout state (%s)', type(exc).__name__)


def shoutout_entry(live, found, milestones=(), birthday=False):
    """What the snapshot keeps of a shoutout find_shoutout found in a live class (None: nothing found), with what the
    class was for the rider (`occasion`)."""
    if not found:
        return None
    return {
        'workout_id': live['workout_id'],
        'at': live['start'],
        'instructor': live['instructor'],
        'title': live['title'],
        'discipline': live['discipline'],
        **found,
        **occasion(milestones, birthday),
    }


def occasion(milestones, birthday):
    """{'milestone': the class's milestone count or None, 'birthday': whether it was on the rider's birthday}, for
    the settings page's list. An entry saved before these keys has neither (the look-back fills them in)."""
    return {'milestone': next((m for m in milestones or () if is_milestone(m)), None), 'birthday': bool(birthday)}


def _milestones(live, workouts, count_totals):
    """The class's milestone number as the rider's count of its discipline then (today's count less the newer
    workouts of it), on both of Peloton's counts; [] when unknown. Only a near spelling of the name needs it."""
    key = normalize_discipline(live['discipline'])
    newer = sum(
        1
        for w in workouts
        if isinstance(w, dict)
        and normalize_discipline(w.get('fitness_discipline') or '') == key
        and isinstance(w.get('start_time'), (int, float))
        and w['start_time'] > live['start']
        and w.get('status') == 'COMPLETE'
    )
    found = set()
    for totals in (count_totals or {}).values():
        for label, count in (totals or {}).items():
            if normalize_discipline(label) == key and isinstance(count, int) and count - newer > 0:
                found.add(count - newer)
    return sorted(found)


def _reason(exc):
    status = getattr(getattr(exc, 'response', None), 'status_code', None)
    return f'{type(exc).__name__} {status}' if status else (str(exc)[:80] if isinstance(exc, ValueError) else type(exc).__name__)
