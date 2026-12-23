"""The dashboard's shoutout checks (peloton/dashboard_shoutouts.py): one stream per live class once its replay is up,
always closed; retried hourly on a failure, given up a day after the class; never failing a refresh. Made-up names."""

import time
from unittest.mock import Mock

import pytest
import requests

import peloton.dashboard_shoutouts as module
from peloton.cache import load_snapshot
from peloton.dashboard import Dashboard
from peloton.dashboard_shoutouts import SHOUTOUT_GIVE_UP_SECONDS, SHOUTOUT_RETRY_SECONDS, _milestones
from tests.test_dashboard import setup_dashboard
from tests.test_shoutouts import vtt, workout

MANIFEST_URL = 'https://cdn.example/classes/x/master.m3u8?sig=1'
PLAYLIST_URL = 'https://cdn.example/classes/x/subs/master_en.m3u8'
MANIFEST = f'#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",LANGUAGE="eng",URI="{PLAYLIST_URL}"\n'
CAPTIONS = vtt((600, 'Welcome in.'), (1112, "@kray4567, holy hip-hop, 50 bootcamps, y'all."), (1117, 'Congrats on that milestone.'))
ME = {'id': 'u1', 'username': 'kray4567'}
NOW = 1_000_000 + 2700 + 3 * 3600  # three hours after the class ended


def captions_client(files=None, status=200, body=None):
    """A client whose stream opens (or is refused with `status`/`body`) and serves the manifest, playlist and files."""
    files = files if files is not None else {'https://cdn.example/classes/x/subs/seg-0.vtt': CAPTIONS}
    texts = {MANIFEST_URL: MANIFEST, PLAYLIST_URL: '#EXTM3U\n' + '\n'.join(url.rsplit('/', 1)[1] for url in files) + '\n', **files}
    client = Mock()
    client.open_class_stream.return_value = (status, body if body is not None else {'url': MANIFEST_URL, 'stream_history_id': 'h1'})
    client.close_class_stream.return_value = 200
    client.get_signed_text.side_effect = lambda url: texts[url]
    return client


@pytest.fixture
def dashboard(tmp_path):
    token = tmp_path / 'token'
    token.write_text('synthetic-token')
    board = Dashboard(token, {'cache_path': str(tmp_path / 'cache.json')})
    board._publish(last_updated=1.0)  # a cache that loads back needs a refresh time
    return board


def check(dashboard, client, rows=None, totals=None, now=NOW, me=ME):
    dashboard._refresh_shoutouts(client, me, rows if rows is not None else [workout()], totals or {}, now=now)


def test_a_called_out_rider_gets_a_saved_shoutout_and_the_stream_is_closed(dashboard):
    client = captions_client()
    check(dashboard, client)
    client.open_class_stream.assert_called_once_with('a' * 32)
    client.close_class_stream.assert_called_once_with('h1')
    data = dashboard.snapshot()
    assert data['shoutouts'] == [
        {
            'workout_id': 'w-live',
            'at': 1_000_000,
            'instructor': 'Jess Sims',
            'title': '45 min Bootcamp',
            'discipline': 'bike_bootcamp',
            'offset': 1112,
            'quote': "@kray4567, holy hip-hop, 50 bootcamps, y'all. Congrats on that milestone.",
            'name_words': 1,
            'handle': 'kray4567',
            'milestone': None,  # no counts given
            'birthday': False,
        }
    ]
    assert data['shoutout_checked'] == ['w-live']
    assert load_snapshot(dashboard.cache_path)['shoutouts'] == data['shoutouts']  # saved at once


def test_a_checked_class_is_never_streamed_again(dashboard):
    client = captions_client()
    check(dashboard, client)
    check(dashboard, client)
    assert client.open_class_stream.call_count == 1


def test_a_class_without_the_rider_is_checked_once_and_saves_no_shoutout(dashboard):
    client = captions_client(files={'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((10, '@someone22, congrats'))})
    check(dashboard, client)
    check(dashboard, client)
    assert client.open_class_stream.call_count == 1
    assert 'shoutouts' not in dashboard.snapshot() and dashboard.snapshot()['shoutout_checked'] == ['w-live']


def test_no_replay_yet_asks_nothing(dashboard):
    client = captions_client()
    check(dashboard, client, [workout(ride={'vod_stream_url': None})])
    client.open_class_stream.assert_not_called()
    assert 'shoutout_checked' not in dashboard.snapshot()


def test_on_demand_and_freestyle_workouts_are_never_streamed(dashboard):
    client = captions_client()
    check(dashboard, client, [workout(start=2_000_000), workout(workout_type='freestyle', ride={'id': '0' * 32}), 'junk'])
    client.open_class_stream.assert_not_called()


def test_a_rider_without_a_username_asks_nothing(dashboard):
    client = captions_client()
    check(dashboard, client, me={'id': 'u1'})
    client.open_class_stream.assert_not_called()


def test_the_riders_other_usernames_are_matched_too(tmp_path):
    token = tmp_path / 'token'
    token.write_text('t')
    dashboard = Dashboard(token, {'cache_path': str(tmp_path / 'c.json'), 'shoutout_usernames': ['oldname22', '  ', 5]})
    assert dashboard._shoutout_handles(ME) == ['kray4567', 'oldname22']
    client = captions_client(files={'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((70, '@oldname22, welcome back'))})
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts'][0]['handle'] == 'oldname22'


def test_a_name_only_spoken_is_found(dashboard):
    client = captions_client(files={'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((444, 'K Ray, 45, 67, 200 walks'))})
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts'][0]['name_words'] == 4


def test_several_caption_files_are_read_together(dashboard):
    files = {
        'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((10, 'Welcome in.')),
        'https://cdn.example/classes/x/subs/seg-1.vtt': vtt((2000, '@kray4567, in the second file')),
    }
    client = captions_client(files=files)
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts'][0]['offset'] == 2000


def test_a_near_spelling_counts_on_a_milestone_class(dashboard):
    files = {'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((886, 'the Mark sun, knocking out 50 bootcamps.'))}
    client = captions_client(files=files)
    totals = {'overall': {'Bike Bootcamp': 51}, 'peloton': {'Bike Bootcamp': 50}}
    rows = [workout(id='newer', start=1_100_000), workout()]
    check(dashboard, client, rows, totals, me={'id': 'u1', 'username': 'XXMarkSonXX'})
    found = dashboard.snapshot()['shoutouts'][0]
    assert found['quote'].startswith('Mark sun')
    assert (found['milestone'], found['birthday']) == (50, False)  # 49 on the other count isn't a milestone


def test_a_near_spelling_counts_on_the_riders_birthday(dashboard):
    files = {'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((886, 'Happy birthday, the Mark sun!'))}
    me = {'id': 'u1', 'username': 'XXMarkSonXX'}
    dashboard._note_birthday({'birthday': 11 * 86400})  # 12 January, the class's day (1_000_000 s)
    check(dashboard, captions_client(files=files), me=me)
    found = dashboard.snapshot()['shoutouts'][0]
    assert found['quote'].startswith('Mark sun') and (found['milestone'], found['birthday']) == (None, True)


def test_a_near_spelling_beside_a_birthday_is_missed_on_another_day(dashboard):
    files = {'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((886, 'Happy birthday, the Mark sun!'))}
    dashboard._note_birthday({'birthday': 200 * 86400})
    check(dashboard, captions_client(files=files), me={'id': 'u1', 'username': 'XXMarkSonXX'})
    assert dashboard.snapshot()['shoutout_checked'] == ['w-live'] and 'shoutouts' not in dashboard.snapshot()


def test_the_profiles_birthday_is_kept_as_month_and_day_and_never_saved(tmp_path):
    dashboard, client, _ = setup_dashboard(tmp_path, {'cache_path': str(tmp_path / 'cache.json')})
    client.get_me.return_value = {**client.get_me.return_value, 'birthday': 489_283_200}  # 1985-07-04
    dashboard.refresh()
    assert dashboard._birth_month_day == (7, 4)
    assert 'birthday' not in dashboard.snapshot()['me'] and '489283200' not in (tmp_path / 'cache.json').read_text()
    dashboard._note_birthday('not a profile')
    assert dashboard._birth_month_day is None


def test_the_milestone_is_the_count_then_on_both_counts():
    live = {'discipline': 'bike_bootcamp', 'start': 100}
    rows = [
        {'fitness_discipline': 'bike_bootcamp', 'start_time': 200, 'status': 'COMPLETE'},  # newer: taken off
        {'fitness_discipline': 'bike_bootcamp', 'start_time': 300, 'status': 'IN_PROGRESS'},  # not finished
        {'fitness_discipline': 'cycling', 'start_time': 400, 'status': 'COMPLETE'},  # another discipline
        {'fitness_discipline': 'bike_bootcamp', 'start_time': 100, 'status': 'COMPLETE'},  # the class itself
        'junk',
    ]
    totals = {'overall': {'Bike Bootcamp': 52, 'Cycling': 9}, 'peloton': {'Bike Bootcamp': 51}}
    assert _milestones(live, rows, totals) == [50, 51]
    assert _milestones(live, rows, {}) == [] and _milestones(live, rows, None) == []
    assert _milestones(live, rows, {'overall': {'Bike Bootcamp': 'many'}}) == []


@pytest.mark.parametrize(
    ('status', 'body'),
    [
        (403, {'errorCode': 3032, 'message': 'StreamLimitReached'}),
        (500, None),
        (403, {'errorCode': 3031}),
        (200, {'stream_history_id': 'h1'}),  # no URL
    ],
)
def test_a_refused_stream_asks_again_after_an_hour(dashboard, monkeypatch, status, body):
    clock = [1000.0]
    monkeypatch.setattr(module.time, 'monotonic', lambda: clock[0])
    client = captions_client(status=status, body=body)
    check(dashboard, client)
    check(dashboard, client)
    assert client.open_class_stream.call_count == 1
    assert 'shoutout_checked' not in dashboard.snapshot()
    clock[0] += SHOUTOUT_RETRY_SECONDS
    client.open_class_stream.return_value = (200, {'url': MANIFEST_URL, 'stream_history_id': 'h2'})
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts'][0]['offset'] == 1112
    client.close_class_stream.assert_called_once_with('h2')


@pytest.mark.parametrize(('status', 'body'), [(403, {'errorCode': 3030, 'message': 'Content is Not Available'}), (404, None)])
def test_a_retired_class_is_settled_without_a_shoutout(dashboard, status, body):
    client = captions_client(status=status, body=body)
    check(dashboard, client)
    check(dashboard, client)
    assert client.open_class_stream.call_count == 1
    assert dashboard.snapshot()['shoutout_checked'] == ['w-live'] and 'shoutouts' not in dashboard.snapshot()


def test_no_english_captions_settles_the_class_and_closes_the_stream(dashboard):
    client = captions_client()
    client.get_signed_text.side_effect = lambda url: '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE="spa",URI="es.m3u8"\n'
    check(dashboard, client)
    assert dashboard.snapshot()['shoutout_checked'] == ['w-live']
    client.close_class_stream.assert_called_once_with('h1')


@pytest.mark.parametrize(
    'failure',
    [
        requests.HTTPError(response=Mock(status_code=403)),  # the signed link expired
        requests.ConnectionError(),
        ValueError('Caption file too large'),
    ],
)
def test_a_failed_caption_fetch_still_closes_the_stream_and_asks_again_later(dashboard, failure):
    client = captions_client()
    client.get_signed_text.side_effect = failure
    check(dashboard, client)
    client.close_class_stream.assert_called_once_with('h1')
    assert 'shoutout_checked' not in dashboard.snapshot() and 'w-live' in dashboard._shoutout_retry


def test_an_empty_playlist_asks_again_later(dashboard):
    client = captions_client(files={})
    check(dashboard, client)
    assert 'shoutout_checked' not in dashboard.snapshot()


def test_a_failed_close_is_only_logged(dashboard, caplog):
    client = captions_client()
    client.close_class_stream.side_effect = requests.ConnectionError()
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts']
    client.close_class_stream.side_effect = None
    client.close_class_stream.return_value = 500
    check(dashboard, client, [workout(id='w-two')])
    assert 'Could not close caption stream' in caplog.text and 'Closing caption stream answered 500' in caplog.text


def test_a_stream_without_a_history_id_is_read_and_nothing_is_closed(dashboard):
    client = captions_client(body={'url': MANIFEST_URL})
    check(dashboard, client)
    assert dashboard.snapshot()['shoutouts']
    client.close_class_stream.assert_not_called()


def test_a_class_is_given_up_a_day_after_it_ended(dashboard):
    client = captions_client()
    check(dashboard, client, now=1_000_000 + 2700 + SHOUTOUT_GIVE_UP_SECONDS + 1)
    client.open_class_stream.assert_not_called()
    assert dashboard.snapshot()['shoutout_checked'] == ['w-live']
    # A replay that never posted is given up too.
    check(dashboard, client, [workout(id='w-never', ride={'vod_stream_url': None})], now=1_000_000 + 2700 + SHOUTOUT_GIVE_UP_SECONDS + 1)
    client.open_class_stream.assert_not_called()
    assert dashboard.snapshot()['shoutout_checked'] == ['w-live', 'w-never']


def test_the_lists_kept_are_capped(dashboard, monkeypatch):
    monkeypatch.setattr(module, 'KEEP_CHECKED', 3)
    monkeypatch.setattr(module, 'KEEP_SHOUTOUTS', 2)
    client = captions_client()
    for i in range(5):
        check(dashboard, client, [workout(id=f'w{i}')])
    data = dashboard.snapshot()
    assert data['shoutout_checked'] == ['w2', 'w3', 'w4'] and [s['workout_id'] for s in data['shoutouts']] == ['w3', 'w4']


def test_a_failed_save_is_only_logged(dashboard, monkeypatch, caplog):
    monkeypatch.setattr(dashboard, '_persist_snapshot', Mock(side_effect=OSError()))
    check(dashboard, captions_client())
    dashboard.acknowledge_shoutout('w-live', now=5.0)
    assert dashboard.snapshot()['shoutouts'] and caplog.text.count('Could not persist shoutout state') == 2


def test_acknowledging_starts_the_window_once(dashboard):
    dashboard.acknowledge_shoutout('w-live', now=5.0)
    dashboard.acknowledge_shoutout('w-live', now=9.0)
    dashboard.acknowledge_shoutout(None)
    assert dashboard.snapshot()['shoutout_shown_at'] == {'w-live': 5.0}
    assert load_snapshot(dashboard.cache_path)['shoutout_shown_at'] == {'w-live': 5.0}


def test_a_refresh_checks_live_classes_and_a_failure_never_fails_it(tmp_path):
    dashboard, client, _ = setup_dashboard(tmp_path, {'cache_path': str(tmp_path / 'cache.json')})
    start = time.time() - 4 * 3600
    live = workout(start=start, scheduled=start)
    client.history = [live]
    client.get_me.return_value = {**client.get_me.return_value, 'username': 'kray4567'}
    client.open_class_stream.side_effect = requests.ConnectionError()
    dashboard.refresh()
    assert dashboard.snapshot()['status'] == 'ready' and 'shoutouts' not in dashboard.snapshot()
    other = captions_client()
    client.open_class_stream.side_effect = None
    client.open_class_stream.return_value = other.open_class_stream.return_value
    client.get_signed_text.side_effect = other.get_signed_text.side_effect
    client.close_class_stream.return_value = 200
    dashboard._shoutout_retry.clear()
    dashboard.refresh()
    assert dashboard.snapshot()['shoutouts'][0]['workout_id'] == 'w-live'
