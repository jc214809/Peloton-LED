"""Shoutouts (ROADMAP 38): the caption parser and matcher, and the card. Every name here is made up, shaped like the
five real shoutouts of the 2026-12-22 sweep (those real lines stay out of the public repo: tests/test_shoutouts_real.py)."""

import pytest

import display.ui.shoutout_screen as screen_module
from display.display import get_text_width, initialize_fonts, loaded_fonts
from display.ui.celebration_screen import INTRO_SECONDS
from display.ui.shoutout_screen import (
    CARD_SECONDS,
    QUOTE_PAGE_SECONDS,
    ROOMY,
    TIGHT,
    ShoutoutScreen,
    quote_layout,
    shoutout_page_seconds,
    split_pages,
    time_in_class,
)
from peloton.feeds.shoutouts import (
    QUOTE_MAX_CHARS,
    birth_month_day,
    caption_segments,
    captions_playlist,
    due_shoutouts,
    find_shoutout,
    handle_parts,
    is_milestone,
    live_class,
    on_birthday,
    parse_cues,
    shoutout_window_seconds,
    stream_error,
    stream_handle,
    valid_shoutout,
)
from scripts.render_demo import ImageMatrix

RIDE = 'a' * 32


def vtt(*cues):
    """A WebVTT file from (seconds, text) cues, each 5 s long, with cue IDs like Peloton's files."""
    blocks = ['WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000']
    for i, (at, text) in enumerate(cues):
        h, rest = divmod(at, 3600)
        blocks.append(f'{i + 1}\n{h:02d}:{rest // 60:02d}:{rest % 60:02d}.152 --> {h:02d}:{rest // 60:02d}:{rest % 60 + 4:02d}.452\n{text}')
    return '\n\n'.join(blocks) + '\n'


def cues(*texts, start=600):
    return parse_cues(vtt(*((start + 10 * i, text) for i, text in enumerate(texts))))


# ---- parsing --------------------------------------------------------------------------------------------------------


def test_cues_carry_their_second_in_class_with_tags_stripped_and_lines_joined():
    text = 'WEBVTT\n\n1\n00:18:32.152 --> 00:18:37.452\n<c.yellow>@kray4567, holy</c>\nhip-hop\n\n2\n01:02:15.000 --> 01:02:16.000\nlate'
    assert parse_cues(text) == [(1112, '@kray4567, holy hip-hop'), (3735, 'late')]


def test_cues_read_minute_only_times_crlf_and_skip_empty_or_broken_blocks():
    text = 'WEBVTT\r\n\r\n18:32.000 --> 18:35.000\r\nshort form\r\n\r\nnot a time\r\nignored\r\n\r\n00:00:01.000 --> 00:00:02.000\r\n\r\n'
    assert parse_cues(text) == [(1112, 'short form')]
    assert parse_cues(None) == [] and parse_cues('') == []


def test_several_caption_files_joined_end_to_end_parse_as_one():
    joined = vtt((10, 'first file')) + '\n' + vtt((3000, '@kray4567, second file'))
    assert [at for at, _ in parse_cues(joined)] == [10, 3000]
    assert find_shoutout(parse_cues(joined), ['kray4567'])['offset'] == 3000


def test_handle_parts_strip_decorations_only_when_letters_are_left():
    assert handle_parts('XXMarkSonXX') == ('xxmarksonxx', 'markson', '')
    assert handle_parts('kray4567') == ('kray', 'kray', '4567')
    assert handle_parts('XXabX') == ('xxabx', 'xxabx', '')  # 'ab' alone is too short to match on


MANIFEST = (
    '#EXTM3U\n'
    '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",LANGUAGE="deu",NAME="Deutsch",URI="hdntl=exp=1~hmac=2/master_de.m3u8"\n'
    '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",LANGUAGE="eng",NAME="English",URI="hdntl=exp=1~hmac=2/master_en.m3u8"\n'
    '#EXT-X-STREAM-INF:BANDWIDTH=1\nvideo.m3u8\n'
)
MANIFEST_URL = 'https://cdn.example/classes/x/master.m3u8?sig=1'


def test_the_english_captions_playlist_is_found_relative_to_the_manifest():
    assert captions_playlist(MANIFEST, MANIFEST_URL) == 'https://cdn.example/classes/x/hdntl=exp=1~hmac=2/master_en.m3u8'


@pytest.mark.parametrize(
    'manifest',
    [
        '',
        None,
        '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,LANGUAGE="eng",URI="a.m3u8"\n',
        '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE="spa",URI="es.m3u8"\n',
        '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE="eng",NAME="English"\n',
        '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE="eng",URI="http://plain.example/en.m3u8"\n',
    ],
)
def test_no_english_captions_is_none(manifest):
    assert captions_playlist(manifest, MANIFEST_URL) is None


def test_playlist_segments_are_absolute_https_and_capped():
    playlist = '#EXTM3U\n#EXTINF:2700,\nseg-0.vtt\n\n#EXTINF:10,\nhttps://other.example/seg-1.vtt\nhttp://plain.example/x.vtt\n'
    base = 'https://cdn.example/a/master_en.m3u8'
    assert caption_segments(playlist, base) == ['https://cdn.example/a/seg-0.vtt', 'https://other.example/seg-1.vtt']
    assert len(caption_segments('\n'.join(f'seg-{i}.vtt' for i in range(100)), base)) == 40
    assert caption_segments(None, base) == []


def test_stream_answers_are_read_defensively():
    assert stream_handle({'url': 'https://cdn.example/m.m3u8', 'stream_history_id': 'h1'}) == ('https://cdn.example/m.m3u8', 'h1')
    assert stream_handle({'url': 'https://cdn.example/m.m3u8'}) == ('https://cdn.example/m.m3u8', None)
    assert stream_handle({'url': 'ftp://x'}) is None and stream_handle(None) is None and stream_handle({'stream_history_id': 'h'}) is None
    assert stream_error({'errorCode': 3032}) == 3032 and stream_error({'error_code': 3030}) == 3030
    assert stream_error({'errorCode': '3032'}) is None and stream_error({'errorCode': True}) is None and stream_error(None) is None


# ---- which workouts were taken live --------------------------------------------------------------------------------


def workout(start=1_000_000, scheduled=1_000_000, **changes):
    row = {
        'id': 'w-live',
        'status': 'COMPLETE',
        'workout_type': 'class',
        'start_time': start,
        'end_time': start + 2700 if isinstance(start, int) else None,
        'fitness_discipline': 'bike_bootcamp',
        'ride': {
            'id': RIDE,
            'scheduled_start_time': scheduled,
            'vod_stream_url': 'https://amd-vod.example/master.m3u8',
            'title': '45 min Bootcamp',
            'duration': 2700,
            'instructor': {'name': 'Jess Sims'},
        },
    }
    ride = changes.pop('ride', None)
    row.update(changes)
    if ride is not None:
        row['ride'] = {**row['ride'], **ride}
    return row


@pytest.mark.parametrize('offset', [-15 * 60, -60, 0, 50, 10 * 60])
def test_a_class_started_near_its_scheduled_start_was_taken_live(offset):
    live = live_class(workout(start=1_000_000 + offset))
    assert live['workout_id'] == 'w-live' and live['ride_id'] == RIDE and live['posted'] is True
    assert (live['instructor'], live['title'], live['discipline']) == ('Jess Sims', '45 min Bootcamp', 'bike_bootcamp')
    assert live['end'] == 1_000_000 + offset + 2700


@pytest.mark.parametrize(
    'row',
    [
        workout(start=1_000_000 + 11 * 60),  # joined late: an encore or replay
        workout(start=1_000_000 - 16 * 60),
        workout(start=2_000_000),  # on demand, days later
        workout(workout_type='freestyle', ride={'id': '0' * 32}),  # Just Ride: its scheduled start is its own
        workout(workout_type='freestyle'),  # a Lanebreak: also its own start
        workout(status='IN_PROGRESS'),
        workout(ride={'scheduled_start_time': None}),
        workout(ride={'id': 'not-a-ride'}),
        workout(start='soon'),
        workout(id=''),
        {**workout(), 'ride': None},
        None,
        'workout',
    ],
)
def test_anything_but_a_finished_live_class_is_not_live(row):
    assert live_class(row) is None


def test_a_replay_not_posted_yet_is_live_but_not_posted_and_a_missing_end_uses_the_length():
    live = live_class(workout(end_time=None, ride={'vod_stream_url': None}))
    assert live['posted'] is False and live['end'] == 1_000_000 + 2700


# ---- matching --------------------------------------------------------------------------------------------------------


def test_an_exact_at_handle_matches_with_the_cue_and_the_next_as_the_quote():
    found = find_shoutout(
        cues('Shoutout time.', "@kray4567, holy hip-hop, 50 bootcamps, y'all.", 'Congrats on that milestone.'), ['kray4567']
    )
    assert found == {
        'offset': 610,
        'quote': "@kray4567, holy hip-hop, 50 bootcamps, y'all. Congrats on that milestone.",
        'name_words': 1,
        'handle': 'kray4567',
    }


def test_a_handle_is_matched_whatever_its_case():
    assert find_shoutout(cues('Big love to @KRay4567 today'), ['kray4567'])['quote'] == '@KRay4567 today'


def test_letters_split_and_digits_regrouped_are_the_name():
    # Shaped like a real one: the letters in two words, the digits split in two.
    found = find_shoutout(cues('K Ray, 45, 67, and Dana, 12, 200 walks', 'with an asterisk.'), ['kray4567'])
    assert found['quote'].startswith('K Ray, 45, 67, and') and found['name_words'] == 4
    # The milestone said straight after the digits isn't taken in with them.
    assert find_shoutout(cues('K Ray, 45, 67, 200 walks'), ['kray4567'])['name_words'] == 4


def test_digits_after_a_near_word_with_the_same_first_letter_are_the_name():
    # Shaped like a real one: a near spelling, the digits in any grouping right after it.
    found = find_shoutout(cues('Kary, 4, 567, Nicki, loving 50s.'), ['kray4567'])
    assert found['name_words'] == 3


def test_the_whole_decorated_handle_spelled_out_is_the_name():
    found = find_shoutout(cues('ThatYoungBeach, TwinMoms, XXMarkSonXX, Schroradio--'), ['XXMarkSonXX'])
    assert found['quote'] == 'XXMarkSonXX, Schroradio--' and found['name_words'] == 1


def test_on_the_riders_birthday_a_near_spelling_counts_beside_a_birthday_word():
    # A sound-alike name with "birthday" in the cue before, the same one, or the next; any day else, it's missed.
    for lines in [('Happy birthday to', 'the Mark sun, out there.'), ('the Mark sun, happy bday!',), ('the Mark sun,', 'happy B-Day.')]:
        assert find_shoutout(cues(*lines), ['xxmarksonxx'], [], birthday=True)['quote'].startswith('Mark sun'), lines
        assert find_shoutout(cues(*lines), ['xxmarksonxx'], []) is None
    # Two cues before is too far, and no birthday word is no match even on the day.
    assert find_shoutout(cues('Happy birthday.', 'Big hill now.', 'the Mark sun, out there.'), ['xxmarksonxx'], [], birthday=True) is None
    assert find_shoutout(cues('the Mark sun, out there.'), ['xxmarksonxx'], [], birthday=True) is None


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        (489_283_200, (7, 4)),  # 1985-07-04 00:00 UTC, epoch seconds
        (489_283_200_000, (7, 4)),  # milliseconds
        ('1985-07-04', (7, 4)),
        ('1985-07-04T00:00:00Z', (7, 4)),
        (None, None),
        (True, None),
        ('', None),
        ('July 4th', None),
        (1e20, None),
        ({'day': 4}, None),
    ],
)
def test_the_birthday_keeps_only_its_month_and_day(value, expected):
    assert birth_month_day(value) == expected


@pytest.mark.parametrize(
    ('when', 'month_day', 'tz', 'expected'),
    [
        ('2026-07-04T18:00', (7, 4), 'America/New_York', True),
        ('2026-07-04T23:30', (7, 4), 'America/New_York', True),  # late on the day: the rider's date, not UTC's
        ('2026-07-05T18:00', (7, 4), 'America/New_York', False),  # the day after
        ('2026-07-03T18:00', (7, 4), 'America/New_York', False),  # the day before
        ('2026-12-31T09:00', (12, 31), 'America/New_York', True),
        ('2027-01-01T09:00', (12, 31), 'America/New_York', False),
        ('2027-02-28T09:00', (2, 29), 'America/New_York', True),  # 29 February off a leap year
        ('2028-02-28T09:00', (2, 29), 'America/New_York', False),  # a leap year has the 29th
        ('2028-02-29T09:00', (2, 29), 'America/New_York', True),
        ('2026-07-04T18:00', (7, 4), 'Not/AZone', True),  # an unknown zone falls back to UTC
        ('2026-07-04T23:30', (7, 4), None, False),  # UTC: already the 5th
        ('2026-07-04T18:00', (13, 1), 'UTC', False),
        ('2026-07-04T18:00', None, 'UTC', False),
        ('2026-07-04T18:00', (7,), 'UTC', False),
    ],
)
def test_a_class_is_on_the_birthday_by_its_date_in_the_riders_zone(when, month_day, tz, expected):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    start = datetime.fromisoformat(when).replace(tzinfo=ZoneInfo('America/New_York')).timestamp()
    assert on_birthday(start, month_day, tz) is expected


@pytest.mark.parametrize('start', [None, 'soon', True, 1e20])
def test_an_unreadable_class_start_is_never_on_the_birthday(start):
    assert on_birthday(start, (1, 1), 'UTC') is False


def test_a_near_spelling_counts_anywhere_in_a_milestone_class():
    # Shaped like a real one: a sound-alike spelling on a milestone class.
    lines = ('and @someone1522 the Mark sun, knocking', 'out 100 bootcamps.')
    assert find_shoutout(cues(*lines), ['xxmarksonxx'], [100])['quote'] == 'Mark sun, knocking out 100 bootcamps.'
    # The class's count decides, not the number said (Joel, 2026-12-22: "They just need to say the name").
    assert find_shoutout(cues(*lines), ['xxmarksonxx'], [200])
    assert find_shoutout(cues('the Mark sun, great work'), ['xxmarksonxx'], [101, 350])
    assert find_shoutout(cues(*lines), ['xxmarksonxx'], []) is None
    assert find_shoutout(cues(*lines), ['xxmarksonxx'], [101]) is None
    # A roll call: the number comes after the names, three cues on (a real 400th ride).
    roll = ('SeeHaileySpin, EricMC77, KimAnn,', 'ThatYoungBeach, XXMarkSunX,', 'Schroradio--', '400.')
    assert find_shoutout(cues(*roll), ['xxmarksonxx'], [400])['quote'].startswith('XXMarkSunX')
    # Too few letters said: "Bill" on a 500th isn't `bmill2468` (shaped like a real class).
    assert find_shoutout(cues('Penny in studio.', 'Bill, Ryan.', 'Rick, I like what I am seeing.'), ['bmill2468'], [500]) is None


@pytest.mark.parametrize(
    ('count', 'expected'),
    [(1, True), (10, True), (25, True), (50, True), (75, True), (100, True), (150, True), (400, True), (1000, True)]
    + [(0, False), (2, False), (60, False), (125, False), (1025, False), (50.0, False), (True, False), (None, False)],
)
def test_milestone_numbers(count, expected):
    assert is_milestone(count) is expected


@pytest.mark.parametrize(
    'lines,handle,milestones',
    [
        (('Kay, Ryan. Rick, I like what I am seeing.',), 'kray4567', []),  # a name sharing part of the handle
        (('Kelly Clarkson is on the playlist today',), 'xxmarksonxx', []),
        (('@kray45, congrats on 100 rides',), 'kray4567', [100]),  # another member's handle that starts the same
        (('@kray45670 is here too',), 'kray4567', []),
        (('Kate, 12, 34, and Kris',), 'kray4567', []),  # digits that aren't the rider's
        (('Ray, 4, 567, welcome',), 'kray4567', []),  # the digits after a word of another first letter
        (('jill is in the house',), 'jill', []),  # a short bare handle is just someone's name
        (('Becca Boo in Palm Harbor, Florida',), 'rebeccab77', []),  # a first name and city: not covered
        (('Mark, knocking out 100',), 'xxmarksonxx', [100]),  # too little of the name
        (('nothing here',), '', []),
    ],
)
def test_other_members_names_nearby_do_not_match(lines, handle, milestones):
    assert find_shoutout(cues(*lines), [handle], milestones) is None


def test_the_first_shoutout_in_the_class_wins_and_any_of_the_riders_names_counts():
    found = find_shoutout(cues('@oldname22, welcome back', '@kray4567, again'), ['kray4567', 'oldname22'])
    assert found['handle'] == 'oldname22' and found['offset'] == 600


def test_a_long_quote_is_cut_at_a_word_and_the_name_count_stays_inside_it():
    found = find_shoutout(cues('@kray4567 ' + 'word ' * 60, 'next ' * 60), ['kray4567'])
    assert len(found['quote']) <= QUOTE_MAX_CHARS + 3 and found['quote'].endswith('...')


def test_no_handles_or_no_cues_find_nothing():
    assert find_shoutout(cues('@kray4567'), []) is None
    assert find_shoutout(cues('@kray4567'), [None, '  ']) is None
    assert find_shoutout([], ['kray4567']) is None


# ---- which shoutouts are due ---------------------------------------------------------------------------------------


ENTRY = {
    'workout_id': 'w-live',
    'at': 1_000_000,
    'instructor': 'Jess Sims',
    'title': '45 min Bootcamp',
    'discipline': 'bike_bootcamp',
    'offset': 1112,
    'quote': "@kray4567, holy hip-hop, 50 bootcamps, y'all. Congrats on that first official milestone.",
    'name_words': 1,
    'handle': 'kray4567',
}


def test_a_shoutout_is_due_until_its_window_from_the_first_showing_ends():
    older = {**ENTRY, 'workout_id': 'w-old', 'at': 900_000}
    snapshot = {'shoutouts': [ENTRY, older], 'shoutout_shown_at': {'w-live': 5_000}}
    assert [e['workout_id'] for e in due_shoutouts(snapshot, {}, 5_000 + 48 * 3600 - 1)] == ['w-old', 'w-live']
    assert [e['workout_id'] for e in due_shoutouts(snapshot, {}, 5_000 + 48 * 3600)] == ['w-old']
    assert [e['workout_id'] for e in due_shoutouts(snapshot, {'shoutout_hours': 2}, 5_000 + 7200)] == ['w-old']


def test_the_window_defaults_to_48_hours():
    assert shoutout_window_seconds({}) == shoutout_window_seconds(None) == 48 * 3600
    assert shoutout_window_seconds({'shoutout_hours': 0}) == 48 * 3600
    assert shoutout_window_seconds({'shoutout_hours': 6}) == 6 * 3600


@pytest.mark.parametrize(
    'snapshot',
    [
        {},
        {'shoutouts': 'lots'},
        {'shoutouts': [{**ENTRY, 'quote': ''}]},
        {'shoutouts': [{**ENTRY, 'offset': -1}]},
        {'shoutouts': [{**ENTRY, 'name_words': True}]},
        {'shoutouts': [{**ENTRY, 'instructor': 5}]},
        {'shoutouts': [{k: v for k, v in ENTRY.items() if k != 'at'}]},
        {'shoutouts': ['x']},
        None,
    ],
)
def test_damaged_shoutouts_are_never_due(snapshot):
    assert due_shoutouts(snapshot, {}, 0) == []


def test_a_damaged_clock_shows_the_card_again():
    assert due_shoutouts({'shoutouts': [ENTRY], 'shoutout_shown_at': 'x'}, {}, 0) == [ENTRY]
    assert due_shoutouts({'shoutouts': [ENTRY], 'shoutout_shown_at': {'w-live': 'yesterday'}}, {}, 0) == [ENTRY]


def test_an_entry_without_the_optional_text_is_still_valid():
    assert valid_shoutout({k: v for k, v in ENTRY.items() if k not in ('instructor', 'title', 'discipline', 'handle')})


def test_what_the_class_was_is_checked_when_saved():
    assert valid_shoutout({**ENTRY, 'milestone': 400, 'birthday': True})
    assert valid_shoutout({**ENTRY, 'milestone': None, 'birthday': False})
    for damage in ({'milestone': 401}, {'milestone': '400'}, {'milestone': True}, {'birthday': 'yes'}, {'birthday': None}):
        assert not valid_shoutout({**ENTRY, **damage}), damage


# ---- the card ------------------------------------------------------------------------------------------------------


class OffPanelMatrix(ImageMatrix):
    """Records anything drawn off the panel."""

    def __init__(self, width=64, height=64):
        self.off = []
        super().__init__(width, height)

    def SetPixel(self, x, y, r, g, b):
        if not (0 <= x < self.width and 0 <= y < self.height):
            self.off.append((x, y))
        super().SetPixel(x, y, r, g, b)


LARGEST = {
    **ENTRY,
    'instructor': 'Charlotte Weidenbach',
    'offset': 3735,
    'quote': '@XXMADEUPLONGESTNAME_2026, ' + 'knocking out one thousand tread bootcamps with everybody cheering you on. ' * 3,
}


def _render(entry, elapsed, height):
    initialize_fonts(height)
    matrix = OffPanelMatrix(height=height)
    screen = ShoutoutScreen()
    screen.on_enter(matrix, entry)
    screen.update(elapsed)
    assert screen.render(matrix, entry)
    return matrix


def _lit(matrix, color=None):
    pixels = matrix.image.load()
    return {
        (x, y) for y in range(matrix.height) for x in range(64) if pixels[x, y] != (0, 0, 0) and (color is None or pixels[x, y] == color)
    }


@pytest.mark.parametrize(('seconds', 'text'), [(0, '0:00'), (444, '7:24'), (1112, '18:32'), (3735, '1:02:15'), (-5, '0:00')])
def test_the_time_in_class_reads_like_a_clock(seconds, text):
    assert time_in_class(seconds) == text


@pytest.mark.parametrize(('count', 'most', 'sizes'), [(7, 3, [3, 2, 2]), (9, 5, [5, 4]), (3, 3, [3]), (4, 3, [2, 2]), (0, 3, [0])])
def test_pages_split_evenly_so_none_is_an_orphan(count, most, sizes):
    assert [len(page) for page in split_pages(list(range(count)), most)] == sizes


def test_the_card_then_each_quote_page_sets_the_page_time():
    # The 50-bootcamps shoutout: 2 quote pages on both heights (13 s; 64x32 tightens from 3).
    assert shoutout_page_seconds(ENTRY, 64) == CARD_SECONDS + 2 * QUOTE_PAGE_SECONDS == 13
    assert shoutout_page_seconds(ENTRY, 32) == CARD_SECONDS + 2 * QUOTE_PAGE_SECONDS == 13
    one_page = {**ENTRY, 'quote': 'Mark sun, knocking out 100 bootcamps.', 'name_words': 2}
    assert shoutout_page_seconds(one_page, 64) == shoutout_page_seconds(one_page, 32) == 9  # shown once, not repeated
    assert shoutout_page_seconds({'quote': 5}, 64) == CARD_SECONDS


@pytest.mark.parametrize(
    ('quote', 'height', 'spacing', 'pages'),
    [
        ('Mark sun, knocking out 100 bootcamps.', 32, ROOMY, 1),
        ('K Ray, 45, 67, and Dana, 65, 200 walks with an asterisk.', 32, ROOMY, 2),  # 2 roomy pages: left alone
        (ENTRY['quote'], 64, ROOMY, 2),
        (ENTRY['quote'], 32, TIGHT, 2),  # 3 roomy pages: tightened to 2
        (LARGEST['quote'][:160], 64, ROOMY, 2),  # the longest a found quote is (QUOTE_MAX_CHARS)
        (LARGEST['quote'][:160], 32, TIGHT, 3),  # still over 2 when tight
    ],
)
def test_the_quote_is_spaced_tighter_only_when_roomy_takes_more_than_two_pages(quote, height, spacing, pages):
    layout = quote_layout({**ENTRY, 'quote': quote}, height)
    assert layout.spacing == spacing and len(layout.pages) == pages


@pytest.mark.parametrize('height', [64, 32])
@pytest.mark.parametrize('entry', [ENTRY, LARGEST])
def test_the_quote_clears_the_signature_at_either_spacing(entry, height):
    lit = _render({**entry, 'name_words': 0}, CARD_SECONDS + 1, height)
    words, signature = _lit(lit, (255, 255, 255)), _lit(lit, (255, 215, 0))
    assert words and signature and max(y for _, y in words) < min(y for _, y in signature)


def test_a_word_too_wide_for_the_big_font_takes_the_small_one_on_64_rows():
    big = quote_layout(ENTRY, 64).big
    small = quote_layout({**ENTRY, 'quote': '@XXMARKSONXX2026, congrats'}, 64).big
    assert big is True and small is False
    assert quote_layout(ENTRY, 32)[0] is False


def test_a_word_longer_than_a_line_is_cut_across_lines_and_stays_gold():
    pages = quote_layout({**ENTRY, 'quote': '@' + 'x' * 30 + ' hello', 'name_words': 1}, 32).pages
    lines = pages[0]
    assert [word for word, _ in lines[0]] == ['@' + 'X' * 14] and all(gold for word, gold in lines[0] + lines[1])
    assert lines[2] == [('X', True), ('HELLO', False)]


@pytest.mark.parametrize('height', [64, 32])
def test_the_megaphone_rises_before_the_words(height):
    early = _render(ENTRY, 0.1, height)
    later = _render(ENTRY, INTRO_SECONDS + 0.5, height)
    orange = (255, 120, 40)
    assert min(y for _, y in _lit(early, orange)) > min(y for _, y in _lit(later, orange))
    assert not _lit(early, (255, 255, 255)) and _lit(later, (255, 255, 255))


@pytest.mark.parametrize('height', [64, 32])
@pytest.mark.parametrize('entry', [ENTRY, LARGEST, {**ENTRY, 'instructor': ''}])
def test_every_frame_stays_on_the_panel(entry, height):
    seconds = shoutout_page_seconds(entry, height)
    elapsed = 0.0
    while elapsed < seconds + 2:
        assert _render(entry, elapsed, height).off == [], (elapsed, height)
        elapsed += 0.5


@pytest.mark.parametrize('height', [64, 32])
def test_the_longest_instructor_falls_back_to_the_first_name(height, monkeypatch):
    drawn = []
    real = screen_module._draw
    monkeypatch.setattr(screen_module, '_draw', lambda m, f, x, y, c, text: (drawn.append(text), real(m, f, x, y, c, text)))
    _render(LARGEST, CARD_SECONDS - 0.5, height)
    _render(LARGEST, CARD_SECONDS + 1, height)
    assert 'CHARLOTTE' in drawn and '- CHARLOTTE' in drawn and 'AT 1:02:15' in drawn
    assert not any('WEIDENBACH' in text for text in drawn)


def test_the_card_says_who_shouted_and_when_and_the_quote_is_signed(monkeypatch):
    drawn = []
    real = screen_module._draw
    monkeypatch.setattr(screen_module, '_draw', lambda m, f, x, y, c, text: (drawn.append((text, c)), real(m, f, x, y, c, text)))
    _render(ENTRY, CARD_SECONDS - 0.5, 64)
    assert [text for text, _ in drawn] == ['JESS SIMS', 'SHOUTED', 'YOU OUT', 'AT 18:32']
    drawn.clear()
    _render(ENTRY, CARD_SECONDS + 1, 64)
    assert drawn[0] == ('@KRAY4567,', (255, 215, 0))  # the rider's name in gold
    assert ('HOLY', (255, 255, 255)) in drawn and drawn[-1] == ('- JESS SIMS', (255, 215, 0))


def test_the_quote_has_no_confetti_behind_it(monkeypatch):
    calls = []
    monkeypatch.setattr(screen_module, 'draw_confetti', lambda m, t: calls.append(t))
    _render(ENTRY, 1.0, 64)
    _render(ENTRY, CARD_SECONDS + 0.1, 64)
    assert calls == [1.0]


def test_the_quote_pages_turn_and_the_last_holds():
    first = _lit(_render(ENTRY, CARD_SECONDS + 1, 64))
    second = _lit(_render(ENTRY, CARD_SECONDS + QUOTE_PAGE_SECONDS + 1, 64))
    held = _lit(_render(ENTRY, CARD_SECONDS + 10 * QUOTE_PAGE_SECONDS, 64))
    assert first != second and second == held


def test_a_period_in_the_big_font_is_a_square_dot_not_a_plus():
    """The 5x8 font's period is a 3x3 plus sign (Joel, 2026-12-22): drawn as a 2x2 dot on the baseline instead."""
    initialize_fonts(64)
    matrix = OffPanelMatrix(height=64)
    screen_module._draw_word(matrix, loaded_fonts['titles'], 10, 20, (255, 255, 255), '.')
    assert _lit(matrix) == {(11, 19), (12, 19), (11, 20), (12, 20)}
    matrix = OffPanelMatrix(height=64)
    screen_module._draw_word(matrix, loaded_fonts['titles'], 10, 20, (255, 255, 255), 'A.B')
    width = get_text_width(loaded_fonts['titles'], '.')
    assert {(10 + width + 1, 20), (10 + width + 2, 19)} <= _lit(matrix)


def test_the_small_font_keeps_its_own_one_pixel_period():
    initialize_fonts(32)
    matrix = OffPanelMatrix(height=32)
    screen_module._draw_word(matrix, loaded_fonts['info'], 10, 20, (255, 255, 255), '.')
    assert len(_lit(matrix)) == 1


@pytest.mark.parametrize('state', [None, {}, {**ENTRY, 'quote': '   '}, 'shoutout'])
def test_a_damaged_shoutout_draws_nothing(state):
    initialize_fonts(64)
    matrix = ImageMatrix(height=64)
    assert ShoutoutScreen().render(matrix, state) is False


# ---- the rotation --------------------------------------------------------------------------------------------------


def _rotation(snapshot, display=None, height=64):
    from unittest.mock import Mock

    from display.rotation_pages import build_rotation_pages

    dashboard = Mock()
    dashboard.should_celebrate_pr.side_effect = lambda summary: summary.get('is_pr', False)
    dashboard.pending_milestones.return_value = []
    dashboard.pending_discipline_milestones.return_value = []
    base = {'me': {'username': 'Rider'}, 'totals': {}, 'status': 'ready', 'summaries': []}
    display = {'rotation': ['latest_workouts', 'username'], **(display or {})}
    return build_rotation_pages({**base, **snapshot}, dashboard, display, 'Rider', height)


def test_the_card_follows_its_workout_and_its_pr_card():
    summaries = [{'workout_id': 'other', 'discipline': 'Yoga'}, {'workout_id': 'w-live', 'discipline': 'Bike Bootcamp', 'is_pr': True}]
    pages = _rotation({'summaries': summaries, 'shoutouts': [ENTRY]})
    assert [(name, (state or {}).get('workout_id')) for name, state, _ in pages][:4] == [
        ('last_workout', 'other'),
        ('last_workout', 'w-live'),
        ('pr', 'w-live'),
        ('shoutout', 'w-live'),
    ]
    assert pages[3][2] == shoutout_page_seconds(ENTRY, 64)
    assert _rotation({'summaries': summaries, 'shoutouts': [ENTRY]}, height=32)[3][2] == shoutout_page_seconds(ENTRY, 32)


def test_a_card_whose_workout_is_off_the_board_leads_the_latest_workouts():
    older = {**ENTRY, 'workout_id': 'w-older', 'at': ENTRY['at'] - 10}
    pages = _rotation({'summaries': [{'workout_id': 'today', 'discipline': 'Yoga'}], 'shoutouts': [ENTRY, older]})
    assert [(name, state.get('workout_id')) for name, state, _ in pages[:3]] == [
        ('shoutout', 'w-older'),
        ('shoutout', 'w-live'),
        ('last_workout', 'today'),
    ]
    pages = _rotation({'summaries': [], 'status': 'loading', 'shoutouts': [ENTRY]})
    assert [name for name, _, _ in pages[:2]] == ['shoutout', 'status']


def test_a_card_past_its_window_or_with_latest_workouts_off_is_not_shown():
    import time

    shown = {'shoutout_shown_at': {'w-live': time.time() - 3 * 3600}}
    summaries = [{'workout_id': 'w-live', 'discipline': 'Yoga'}]
    assert 'shoutout' in [n for n, _, _ in _rotation({'summaries': summaries, 'shoutouts': [ENTRY], **shown})]
    assert 'shoutout' not in [n for n, _, _ in _rotation({'summaries': summaries, 'shoutouts': [ENTRY], **shown}, {'shoutout_hours': 2})]
    assert 'shoutout' not in [n for n, _, _ in _rotation({'summaries': summaries, 'shoutouts': [ENTRY]}, {'rotation': ['username']})]


def test_the_display_loop_shows_the_card_and_starts_its_window():
    from unittest.mock import Mock

    from peloton_led import run_display_loop

    dashboard = Mock(login_required=False)
    dashboard.pending_discipline_milestones.return_value = []
    dashboard.should_celebrate_pr.return_value = False
    dashboard.snapshot.return_value = {
        'me': {'username': 'Rider'},
        'summaries': [{'workout_id': 'w-live', 'discipline': 'Bike Bootcamp'}],
        'shoutouts': [ENTRY],
        'totals': {},
        'status': 'ready',
    }
    manager = Mock()
    run_display_loop(manager, dashboard, {'color': 'white'}, cycles=1)
    assert [call.args[0] for call in manager.show.call_args_list][:2] == ['last_workout', 'shoutout']
    dashboard.acknowledge_shoutout.assert_called_once_with('w-live')
