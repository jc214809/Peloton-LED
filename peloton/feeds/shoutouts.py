"""Shoutouts: whether an instructor called the rider out in a live class, from the class's closed captions.

No Peloton field names who was called out; the captions do (the stream steps: docs/PELOTON-API.md, "Class captions
(shoutouts)"; the board's use: docs/dev/DATA.md). Only one shoutout in five had the name written as an `@handle`: the
others spelled out what the instructor said, sometimes garbled ("K Ray, 45, 67" for a handle like `kray4567`), so
the match is loose but kept narrow enough that other members' names nearby don't match (ROADMAP 38's sweep).

Stdlib only. Every parser returns None or [] for anything it can't read: this is the website player's path, not a
published API, so it can change without notice.
"""

import re
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# A workout is "taken live" when it started this long before to this long after the class's scheduled start.
LIVE_EARLY_SECONDS = 15 * 60
LIVE_LATE_SECONDS = 10 * 60
# Stream errors (`errorCode` in a refused stream's body): the class is gone for good, or the account is at its limit.
NOT_AVAILABLE = 3030
STREAM_LIMIT = 3032
# What the quote keeps: the cue with the name and the next one, at most this many characters (real ones are 40-90;
# 160 is at most 4 pages on 32 rows).
QUOTE_MAX_CHARS = 160
# Caption files the board will read for one class (one ~57 KB WebVTT segment for 45 minutes).
MAX_SEGMENTS = 40
# Match rules (ROADMAP 38): a near spelling needs this ratio, a letters part this long and as many letters said (a
# spoken `Bill` isn't `bmill`), and a milestone class (or a birthday word on the rider's birthday).
NEAR_RATIO = 0.8
NEAR_MIN_LETTERS = 5
# Milestone classes, by the rider's count of the discipline then (Joel, 2026-12-22: "Just look to see if they are
# actually on a milestone ride"; the instructor needn't say the number): 1, 10, 25, 50, 75, 100, then every 50.
# Peloton's badges come at fewer numbers (no badge at a 400th ride, which an instructor called out), so the count
# decides, not the badges.
SMALL_MILESTONES = frozenset({1, 10, 25, 50, 75})
MILESTONE_EVERY = 50
# The whole handle spelled out, decorations and all, is enough on its own from this many letters.
SPELLED_MIN_LETTERS = 8
# Digits in any grouping after a word this close to the letters part, starting with the same letter.
DIGITS_MIN = 3
DIGITS_RATIO = 0.5
# Hours a card shows from its first showing when display.shoutout_hours isn't set (Joel, 2026-12-22: "default of 48
# hours... because it doesn't happen very often"); peloton.config.DEFAULTS holds the same.
SHOUTOUT_HOURS_DEFAULT = 48
# A near spelling also counts beside a birthday word in a live class on the rider's birthday (Joel, 2026-12-22:
# birthday shoutouts too, but only on your birthday: "birthday" is said in 30 of the 41 real classes).
_BIRTHDAY = re.compile(r'\b(?:birthdays?|bdays?|b-days?)\b', re.IGNORECASE)
# How many words a spelled-out name can span ("K Ray", "the Mark sun").
MAX_NAME_WORDS = 3
# How many tokens after the letters the digits may take ("76, 90" is two).
MAX_DIGIT_WORDS = 3

_FREESTYLE_RIDE = '0' * 32
_TIME = re.compile(r'^(?:(\d+):)?(\d{1,2}):(\d{2})(?:\.\d+)?\s+-->')
_TAGS = re.compile(r'<[^>]*>')
_URI = re.compile(r'URI="([^"]+)"')
_LANGUAGE = re.compile(r'LANGUAGE="([^"]*)"', re.IGNORECASE)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def live_class(workout) -> dict | None:
    """A finished workout taken live, as {'workout_id', 'ride_id', 'start', 'end', 'posted', 'instructor', 'title',
    'discipline'}; None for anything else: a freestyle workout or Lanebreak (its `scheduled_start_time` is its own
    start), an on-demand replay, an unfinished workout, or a row missing what this needs. `posted`: whether the
    replay is up (`vod_stream_url` is null until a few hours after the class), the only time captions exist."""
    if not isinstance(workout, dict) or workout.get('status') != 'COMPLETE' or workout.get('workout_type') != 'class':
        return None
    ride = workout.get('ride')
    if not isinstance(ride, dict):
        return None
    ride_id, identity = ride.get('id'), workout.get('id')
    start, scheduled = workout.get('start_time'), ride.get('scheduled_start_time')
    if not (isinstance(ride_id, str) and re.fullmatch(r'[0-9a-f]{32}', ride_id) and ride_id != _FREESTYLE_RIDE):
        return None
    if not (isinstance(identity, str) and identity and _number(start) and _number(scheduled)):
        return None
    if not -LIVE_EARLY_SECONDS <= start - scheduled <= LIVE_LATE_SECONDS:
        return None
    end = workout.get('end_time')
    if not _number(end):
        end = start + (ride.get('duration') if _number(ride.get('duration')) else 0)
    instructor = ride.get('instructor') if isinstance(ride.get('instructor'), dict) else {}
    return {
        'workout_id': identity,
        'ride_id': ride_id,
        'start': start,
        'end': end,
        'posted': bool(ride.get('vod_stream_url')),
        'instructor': _text(instructor.get('name')),
        'title': _text(ride.get('title')),
        'discipline': _text(workout.get('fitness_discipline')),
    }


def _text(value) -> str:
    return ' '.join(str(value).split())[:80] if isinstance(value, str) else ''


def stream_error(body) -> int | None:
    """A refused stream's `errorCode` (3030 gone, 3032 the stream limit, ...), or None."""
    if not isinstance(body, dict):
        return None
    code = body.get('errorCode', body.get('error_code'))
    return code if isinstance(code, int) and not isinstance(code, bool) else None


def stream_handle(body) -> tuple[str, str | None] | None:
    """A new stream's (manifest URL, stream history ID to close it with), or None when the answer has no URL."""
    if not isinstance(body, dict):
        return None
    url, history = body.get('url'), body.get('stream_history_id')
    if not (isinstance(url, str) and url.startswith('https://')):
        return None
    return url, history if isinstance(history, str) and history else None


def captions_playlist(manifest, manifest_url) -> str | None:
    """The English captions playlist's URL from an HLS master manifest (`#EXT-X-MEDIA:TYPE=SUBTITLES`, its URI
    relative to the manifest); None when the class has no English captions."""
    found = None
    for line in str(manifest or '').splitlines():
        if not line.startswith('#EXT-X-MEDIA:') or 'TYPE=SUBTITLES' not in line:
            continue
        uri, language = _URI.search(line), _LANGUAGE.search(line)
        if uri and language and language.group(1).lower().startswith('en'):
            found = urljoin(manifest_url, uri.group(1))
            break
    return found if found and found.startswith('https://') else None


def caption_segments(playlist, playlist_url) -> list[str]:
    """The caption files a playlist lists (its non-comment lines, relative to it), at most MAX_SEGMENTS."""
    urls = [urljoin(playlist_url, line.strip()) for line in str(playlist or '').splitlines() if line.strip() and not line.startswith('#')]
    return [url for url in urls if url.startswith('https://')][:MAX_SEGMENTS]


def parse_cues(vtt) -> list[tuple[int, str]]:
    """WebVTT as [(start second, text)], tags stripped and lines joined; several files joined end to end are fine."""
    cues = []
    for block in re.split(r'\n\s*\n', str(vtt or '').replace('\r\n', '\n')):
        lines = block.strip().split('\n')
        for i, line in enumerate(lines):
            found = _TIME.match(line.strip())
            if found:
                hours, minutes, seconds = found.groups()
                text = ' '.join(_TAGS.sub('', ' '.join(lines[i + 1 :])).split())
                if text:
                    cues.append((int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds), text))
                break
    return cues


def handle_parts(handle) -> tuple[str, str, str]:
    """(letters, core, digits) of a leaderboard name: `XXMarkSonXX` -> ('xxmarksonxx', 'markson', ''),
    `kray4567` -> ('kray', 'kray', '4567'). core drops `XX`/`X` decorations when 4+ letters are left."""
    name = str(handle or '').lower()
    letters = re.sub(r'[^a-z]', '', name)
    core = re.sub(r'^x{2,}|x+$', '', letters)
    return letters, core if len(core) >= 4 else letters, re.sub(r'\D', '', name)


def _token(word) -> str:
    return re.sub(r'[^a-z0-9@]', '', word.lower())


class _Handle:
    """One leaderboard name, ready to match: its parts, and a difflib matcher per letters target built once (building
    one is most of the cost), with each word's score kept since the same words recur all class."""

    def __init__(self, handle):
        self.handle = handle
        self.at = '@' + handle.lower()
        self.bare = re.sub(r'[^a-z0-9]', '', handle.lower())
        self.letters, self.core, self.digits = handle_parts(handle)
        self._matchers = [SequenceMatcher(None, '', target, autojunk=False) for target in dict.fromkeys((self.letters, self.core))]
        self._scores = {}

    def ratio(self, chunk) -> float:
        """The best difflib ratio of chunk against the letters or the core; 0 when the cheap upper bounds put it
        under DIGITS_RATIO (the lowest any rule takes)."""
        if chunk not in self._scores:
            best = 0.0
            for matcher in self._matchers:
                matcher.set_seq1(chunk)
                if matcher.real_quick_ratio() >= DIGITS_RATIO and matcher.quick_ratio() >= DIGITS_RATIO:
                    best = max(best, matcher.ratio())
            self._scores[chunk] = best
        return self._scores[chunk]


def birth_month_day(value) -> tuple[int, int] | None:
    """(month, day) of a profile's `birthday` (epoch seconds or milliseconds, or an ISO date); None for anything
    else. Peloton sends seconds at midnight UTC (both riders' profiles, 2026-12-22), so the UTC date is the birthday.
    Only these two are kept: never the year, never the snapshot."""
    try:
        if _number(value):
            born = datetime.fromtimestamp(value / 1000 if abs(value) >= 1e11 else value, UTC).date()
        elif isinstance(value, str) and value.strip():
            born = date.fromisoformat(value.strip()[:10])
        else:
            return None
    except (ValueError, OverflowError, OSError):
        return None
    return born.month, born.day


def on_birthday(start, month_day, tz=None) -> bool:
    """Whether a class starting at `start` (epoch seconds) is on the rider's birthday, by the date in their zone (UTC
    when it's unknown). 29 February is the 28th off leap years."""
    if not (_number(start) and isinstance(month_day, tuple) and len(month_day) == 2):
        return False
    try:
        zone = ZoneInfo(tz) if isinstance(tz, str) and tz else UTC
    except (ZoneInfoNotFoundError, ValueError):
        zone = UTC
    try:
        day = datetime.fromtimestamp(start, zone).date()
    except (ValueError, OverflowError, OSError):
        return False
    month, birth_day = month_day
    try:
        return day == date(day.year, month, birth_day)
    except (ValueError, TypeError):
        return (month, birth_day) == (2, 29) and day == date(day.year, 2, 28)


def _birthday_near(cues, index) -> bool:
    return any(_BIRTHDAY.search(text) for _, text in cues[max(0, index - 1) : index + 2])


def is_milestone(count) -> bool:
    """Whether a discipline count is a milestone class: 1, 10, 25, 50, 75, 100, then every 50."""
    return (
        isinstance(count, int)
        and not isinstance(count, bool)
        and (count in SMALL_MILESTONES or (count >= 100 and count % MILESTONE_EVERY == 0))
    )


def _digits_after(words, after, wanted) -> int:
    """How many digit tokens right after `after` spell the handle's digits (0: they don't). Stops once they do, so a
    milestone said next ("76, 90, 200 walks") isn't taken in."""
    digits = ''
    for j in range(after, min(after + MAX_DIGIT_WORDS, len(words))):
        if not words[j][0].isdigit():
            break
        digits += words[j][0]
        if digits == wanted:
            return j - after + 1
        if not wanted.startswith(digits):
            break
    return 0


def _closest_letters(words, i, handle) -> tuple[float, int]:
    """(best ratio, words it took) of 1 to MAX_NAME_WORDS all-letter words from i against the handle's letters."""
    best, span = 0.0, 0
    for n in range(1, min(MAX_NAME_WORDS, len(words) - i) + 1):
        chunk = ''.join(w for w, _ in words[i : i + n])
        if not chunk.isalpha():
            break
        score = handle.ratio(chunk) if len(chunk) >= 3 else 0.0
        if score > best:
            best, span = score, n
    return best, span


def _match_at(words, i, handle, cue_counts) -> int:
    """How many words from i are the rider's name (0: none)."""
    token, letters, core, digits = words[i][0], handle.letters, handle.core, handle.digits
    # `@handle` exactly; the handle as a bare word only with its digits (a bare `jill` is just someone's name).
    if len(token) >= 3 and (token == handle.at or bool(digits and token == handle.bare)):
        return 1
    if len(letters) < 3 or not token[:1].isalpha():
        return 0
    best, span = _closest_letters(words, i, handle)
    if not span:
        return 0
    if len(digits) >= DIGITS_MIN and best >= DIGITS_RATIO and token[:1] in (core[:1], letters[:1]):
        taken = _digits_after(words, i + span, digits)
        if taken:
            return span + taken
    spelled = best == 1.0 and len(letters) >= SPELLED_MIN_LETTERS
    said = sum(len(word) for word, _ in words[i : i + span])
    near = best >= NEAR_RATIO and min(len(core), said) >= NEAR_MIN_LETTERS and cue_counts(words[i][1])
    return span if spelled or near else 0


def find_shoutout(cues, handles, milestones=(), birthday=False) -> dict | None:
    """The first place the captions call out any of the rider's handles, as {'offset' (second in class), 'quote'
    (from the name through the next cue), 'name_words' (the quote's first words that are the name), 'handle'}.

    Matches (ROADMAP 38, 42 real caption files): an exact `@handle`; the whole handle spelled out (8+ letters);
    the handle's digits in any grouping right after a word close to its letters with the same first letter
    (`Kary, 4, 567`); a near spelling (ratio 0.8+, 5+ letters in the handle and as said: `Clark stir`) anywhere in a
    milestone class (one of `milestones`, the rider's counts of the discipline then, `is_milestone`; the number
    needn't be said: a roll call says it after the names), or, with `birthday` (the class is on the rider's birthday,
    `on_birthday`), beside a birthday word in that cue or the ones either side. A misspelled shoutout in any other
    class is missed on purpose: without that rule another member's first name matched a handle that starts the same
    way."""
    milestone_class = any(is_milestone(m) for m in milestones or ())

    def cue_counts(index):
        return milestone_class or (birthday and _birthday_near(cues, index))

    handles = [_Handle(h) for h in dict.fromkeys(h.strip() for h in handles or () if isinstance(h, str)) if h]
    words = [(_token(word), index) for index, (_, text) in enumerate(cues) for word in text.split()]
    for i in range(len(words)):
        if not words[i][0]:
            continue
        for handle in handles:
            count = _match_at(words, i, handle, cue_counts)
            if count:
                return _quote(cues, words, i, count, handle.handle)
    return None


def _quote(cues, words, i, count, handle) -> dict:
    index = words[i][1]
    # Which word of its cue the match starts at: blank tokens (a lone dash) still count as words in the text.
    first = i - next(k for k in range(len(words)) if words[k][1] == index)
    raw = cues[index][1].split()[first:] + (cues[index + 1][1].split() if index + 1 < len(cues) else [])
    quote = ' '.join(raw)
    if len(quote) > QUOTE_MAX_CHARS:
        quote = quote[:QUOTE_MAX_CHARS].rsplit(' ', 1)[0] + '...'
    return {'offset': cues[index][0], 'quote': quote, 'name_words': min(count, len(quote.split())), 'handle': handle}


def valid_shoutout(entry) -> bool:
    """A cached shoutout the card and the settings page can show: the cache can hold anything."""
    return (
        isinstance(entry, dict)
        and isinstance(entry.get('workout_id'), str)
        and bool(entry['workout_id'])
        and isinstance(entry.get('quote'), str)
        and bool(entry['quote'].strip())
        and _number(entry.get('at'))
        and _number(entry.get('offset'))
        and entry['offset'] >= 0
        and isinstance(entry.get('name_words'), int)
        and not isinstance(entry.get('name_words'), bool)
        and all(isinstance(entry.get(key, ''), str) for key in ('instructor', 'title', 'discipline', 'handle'))
        and (entry.get('milestone') is None or (isinstance(entry['milestone'], int) and is_milestone(entry['milestone'])))
        and isinstance(entry.get('birthday', False), bool)
    )


def valid_shoutouts(entries) -> bool:
    return isinstance(entries, list) and all(valid_shoutout(entry) for entry in entries)


def shoutout_window_seconds(display) -> float:
    """How long a card shows from its first showing: display.shoutout_hours (validated by the config), else 48 h."""
    hours = (display or {}).get('shoutout_hours')
    return (hours if _number(hours) and hours > 0 else SHOUTOUT_HOURS_DEFAULT) * 3600


def due_shoutouts(snapshot, display, now) -> list[dict]:
    """Shoutouts whose card is due, oldest first: never shown, or first shown within the window. Reads only the
    snapshot (the rotation is network-free), and skips anything a damaged cache could hold."""
    entries = snapshot.get('shoutouts') if isinstance(snapshot, dict) else None
    shown = snapshot.get('shoutout_shown_at') if isinstance(snapshot, dict) else None
    shown = shown if isinstance(shown, dict) else {}
    window = shoutout_window_seconds(display)
    due = []
    for entry in entries if isinstance(entries, list) else []:
        if not valid_shoutout(entry):
            continue
        first = shown.get(entry['workout_id'])
        if not _number(first) or now - first < window:
            due.append(entry)
    return sorted(due, key=lambda entry: entry['at'])
