"""The shoutout look-back (peloton/dashboard_lookback.py, ROADMAP 39): once through the rider's past live classes that
were a milestone or on their birthday, one stream each, resumable, paused an hour on a failure. Made-up names."""

import threading
import time
from unittest.mock import Mock

import pytest
import requests

import peloton.dashboard_lookback as module
from peloton.cache import load_snapshot
from peloton.dashboard_lookback import LOOKBACK_TRIES, lookback_classes, lookback_key
from peloton.dashboard_shoutouts import SHOUTOUT_RETRY_SECONDS
from peloton.feeds.shoutouts import due_shoutouts
from tests.test_dashboard import setup_dashboard
from tests.test_shoutout_dashboard import ME, captions_client
from tests.test_shoutout_dashboard import dashboard as dashboard
from tests.test_shoutouts import vtt, workout

pytestmark = pytest.mark.lookback

DAY = 86400
START = 1_000_000
TOTALS = {'overall': {'Bike Bootcamp': 52, 'Cycling': 7}}
BIRTHDAY = (1, 13)  # START + 1 day is 13 January 1970 in UTC


def history():
    """Newest first, as Peloton pages it: the 50th bootcamp (live), the 51st (live, no milestone), the 52nd (on
    demand), a live ride on the rider's birthday, and one live ride that's not either."""
    return [
        workout(id='w-52', start=START + 3 * DAY, scheduled=START - 30 * DAY),
        workout(id='w-51', start=START + 2 * DAY, scheduled=START + 2 * DAY),
        workout(id='w-ride', start=START + DAY + 12 * 3600, scheduled=START + DAY + 12 * 3600, fitness_discipline='cycling'),
        workout(id='w-bday', start=START + DAY, scheduled=START + DAY, fitness_discipline='cycling'),
        workout(id='w-50', start=START, scheduled=START),
    ]


def client_with(rows, captions=None):
    client = captions or captions_client()
    client.iter_workout_pages.side_effect = lambda user_id, size: iter([(0, rows, {})])
    return client


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch):
    monkeypatch.setattr(module, 'LOOKBACK_PAUSE_SECONDS', 0)
    monkeypatch.setattr(module, 'LOOKBACK_PAGE_PAUSE_SECONDS', 0)


def run(board, client, me=ME, totals=TOTALS):
    """Start the look-back as a refresh would and wait for it."""
    board._log.backfill['complete'] = True
    board._maybe_look_back(client, me, totals)
    if board._lookback_thread is not None:
        board._lookback_thread.join(5)


def streamed(client):
    return client.open_class_stream.call_count


def state(board):
    return board.snapshot()['shoutout_lookback']


def test_only_milestone_and_birthday_live_classes_are_looked_back_at():
    found = lookback_classes(history(), TOTALS, BIRTHDAY, 'UTC', START + 30 * DAY)
    assert [(live['workout_id'], milestones, birthday) for live, milestones, birthday in found] == [
        ('w-50', [50], False),
        ('w-bday', [6], True),
    ]
    assert [live['workout_id'] for live, _, _ in lookback_classes(history(), TOTALS, None, 'UTC', START + 30 * DAY)] == ['w-50']


def test_the_last_days_classes_are_left_to_the_forward_check_and_a_missing_replay_url_is_no_bar():
    rows = [workout(id='w-50', ride={'vod_stream_url': None})]
    assert len(lookback_classes(rows, {'overall': {'Bike Bootcamp': 50}}, None, None, START + 30 * DAY)) == 1
    rows = [workout(id='w-50')]
    assert lookback_classes(rows, {'overall': {'Bike Bootcamp': 50}}, None, None, START + 2700 + DAY) == []
    assert len(lookback_classes(rows + ['junk'], {'overall': {'Bike Bootcamp': 50}}, None, None, START + 2700 + DAY + 1)) == 1


def test_a_lookback_streams_each_class_once_and_keeps_what_it_finds_off_the_card(dashboard):
    dashboard._birth_month_day = BIRTHDAY
    client = client_with(history())
    run(dashboard, client)
    assert streamed(client) == 2 and client.close_class_stream.call_count == 2
    data = dashboard.snapshot()
    look = data['shoutout_lookback']
    assert look['handles'] == ['kray4567'] and look['classes'] == 2 and look['found'] == 2 and look['failed'] == []
    assert look['checked'] == ['w-50', 'w-bday'] and look['finished_at'] is not None
    assert [(s['workout_id'], s['milestone'], s['birthday']) for s in data['shoutouts']] == [('w-50', 50, False), ('w-bday', None, True)]
    # Found while looking back: on the settings page's list, never the board's card.
    assert data['shoutout_shown_at'] == {'w-50': START, 'w-bday': START + DAY}
    assert due_shoutouts(data, {}, time.time()) == []
    assert 'shoutout_checked' not in data  # the forward check's list is its own
    assert load_snapshot(dashboard.cache_path)['shoutout_lookback'] == look
    # Done: the next refresh starts nothing.
    run(dashboard, client)
    assert streamed(client) == 2 and client.iter_workout_pages.call_count == 1


def test_a_class_already_found_or_checked_is_not_streamed_again(dashboard):
    dashboard._publish(
        shoutouts=[{'workout_id': 'w-50', 'at': START, 'quote': 'q', 'offset': 1, 'name_words': 1}],
        shoutout_lookback={'handles': ['kray4567'], 'classes': None, 'checked': ['w-bday'], 'failed': [], 'found': 0, 'finished_at': None},
    )
    dashboard._birth_month_day = BIRTHDAY
    client = client_with(history())
    run(dashboard, client)
    assert streamed(client) == 0
    assert state(dashboard)['checked'] == ['w-bday', 'w-50'] and state(dashboard)['finished_at'] is not None


def test_a_retired_class_is_checked_without_a_shoutout(dashboard):
    client = client_with(history(), captions_client(status=403, body={'errorCode': 3030}))
    run(dashboard, client)
    assert state(dashboard)['checked'] == ['w-50'] and state(dashboard)['found'] == 0 and 'shoutouts' not in dashboard.snapshot()


def test_a_failure_pauses_an_hour_then_resumes_and_a_class_failing_every_time_is_left_out(dashboard, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(module.time, 'monotonic', lambda: clock[0])
    client = client_with(history())
    client.open_class_stream.side_effect = requests.ConnectionError()
    run(dashboard, client)
    assert streamed(client) == 1 and state(dashboard)['finished_at'] is None and state(dashboard)['failed'] == []
    run(dashboard, client)  # within the hour: nothing
    assert streamed(client) == 1
    for tries in range(2, LOOKBACK_TRIES + 1):
        clock[0] += SHOUTOUT_RETRY_SECONDS
        run(dashboard, client)
        assert streamed(client) == tries
    assert state(dashboard)['failed'] == ['w-50']
    clock[0] += SHOUTOUT_RETRY_SECONDS
    run(dashboard, client)  # nothing left but the class it gave up on: done
    assert state(dashboard)['finished_at'] is not None and streamed(client) == LOOKBACK_TRIES
    run(dashboard, client)
    assert streamed(client) == LOOKBACK_TRIES


def test_classes_left_out_are_tried_once_more_when_the_display_starts(tmp_path, dashboard):
    dashboard._publish(
        shoutout_lookback={'handles': ['kray4567'], 'classes': 1, 'checked': [], 'failed': ['w-50'], 'found': 0, 'finished_at': 5.0}
    )
    client = client_with(history())
    run(dashboard, client)
    assert streamed(client) == 1 and state(dashboard)['failed'] == [] and state(dashboard)['found'] == 1
    run(dashboard, client)
    assert streamed(client) == 1


def test_a_failed_history_walk_pauses_an_hour(dashboard, monkeypatch, caplog):
    clock = [0.0]
    monkeypatch.setattr(module.time, 'monotonic', lambda: clock[0])
    client = client_with(history())
    client.iter_workout_pages.side_effect = requests.ConnectionError()
    run(dashboard, client)
    assert 'paused reading the history' in caplog.text and state(dashboard)['classes'] is None
    client.iter_workout_pages.side_effect = lambda user_id, size: iter([(0, history(), {})])
    run(dashboard, client)
    assert streamed(client) == 0
    clock[0] += SHOUTOUT_RETRY_SECONDS
    run(dashboard, client)
    assert streamed(client) == 1 and state(dashboard)['finished_at'] is not None


def test_a_new_username_looks_back_again(dashboard):
    nobody = {'https://cdn.example/classes/x/subs/seg-0.vtt': vtt((600, 'Welcome in, everyone.'))}
    client = client_with(history(), captions_client(nobody))
    run(dashboard, client)
    assert streamed(client) == 1
    dashboard.config['shoutout_usernames'] = ['OldName22']
    run(dashboard, client)
    assert streamed(client) == 2 and state(dashboard)['handles'] == ['kray4567', 'oldname22']
    assert lookback_key(['B', 'a', 'b']) == ['a', 'b']


def test_it_waits_for_the_first_history_download_and_needs_a_name(dashboard):
    client = client_with(history())
    dashboard._maybe_look_back(client, ME, TOTALS)  # the log isn't complete yet
    dashboard._log.backfill['complete'] = True
    dashboard._maybe_look_back(client, {'id': 'u1'}, TOTALS)  # no name to look for
    dashboard._history_thread = Mock(is_alive=Mock(return_value=True))
    dashboard._maybe_look_back(client, ME, TOTALS)  # a history walk is running
    assert dashboard._lookback_thread is None and 'shoutout_lookback' not in dashboard.snapshot()


def test_a_stop_ends_it_between_classes(dashboard, monkeypatch):
    dashboard._birth_month_day = BIRTHDAY
    monkeypatch.setattr(module, 'LOOKBACK_PAUSE_SECONDS', 30)
    client = client_with(history())
    opened = threading.Event()
    client.close_class_stream.side_effect = lambda _history: opened.set() or 200
    dashboard._log.backfill['complete'] = True
    dashboard._maybe_look_back(client, ME, TOTALS)
    assert opened.wait(5)
    assert dashboard.stop(timeout=5)
    assert not dashboard._lookback_running() and streamed(client) == 1 and state(dashboard)['finished_at'] is None
    dashboard._maybe_look_back(client, ME, TOTALS)  # stopped: nothing new starts
    assert streamed(client) == 1


def test_a_refresh_starts_it_once_the_log_is_complete(tmp_path):
    dashboard, client, _ = setup_dashboard(tmp_path, {'cache_path': str(tmp_path / 'cache.json')})
    client.get_me.return_value = {**client.get_me.return_value, 'username': 'kray4567'}
    with_captions = captions_client()
    client.open_class_stream.return_value = with_captions.open_class_stream.return_value
    client.get_signed_text.side_effect = with_captions.get_signed_text.side_effect
    client.close_class_stream.return_value = 200
    dashboard.refresh()  # starts the log's first download
    assert dashboard.wait_for_history(5)
    client.history = history() + client.history
    dashboard.refresh()
    dashboard._lookback_thread.join(5)
    assert state(dashboard)['finished_at'] is not None
    dashboard.stop(timeout=5)


def test_a_stop_during_the_history_walk_streams_nothing(dashboard):
    client = client_with(history())
    client.iter_workout_pages.side_effect = lambda user_id, size: (dashboard._stop.set(), iter([(0, history(), {})]))[1]
    run(dashboard, client)
    assert streamed(client) == 0 and state(dashboard)['classes'] is None


def test_a_failed_save_is_only_logged(dashboard, monkeypatch, caplog):
    monkeypatch.setattr(dashboard, '_persist_snapshot', Mock(side_effect=OSError()))
    client = client_with(history())
    run(dashboard, client)
    assert 'Could not persist the shoutout look-back (OSError)' in caplog.text and state(dashboard)['found'] == 1


def test_shoutouts_saved_before_are_told_what_their_class_was_without_a_stream(dashboard):
    old = {'at': START, 'quote': 'q', 'offset': 1, 'name_words': 1}
    dashboard._publish(
        shoutouts=[{**old, 'workout_id': 'w-50'}, {**old, 'workout_id': 'w-bday'}, {**old, 'workout_id': 'w-gone'}],
        shoutout_lookback={
            'handles': ['kray4567'],
            'classes': 2,
            'checked': ['w-50', 'w-bday'],
            'failed': [],
            'found': 2,
            'finished_at': 5.0,
        },
    )
    dashboard._lookback_retried_failed = True
    dashboard._birth_month_day = BIRTHDAY
    client = client_with(history())
    run(dashboard, client)  # finished, but some shoutouts don't say what their class was: one walk, no stream
    assert streamed(client) == 0 and client.iter_workout_pages.call_count == 1
    assert [(s['workout_id'], s['milestone'], s['birthday']) for s in dashboard.snapshot()['shoutouts']] == [
        ('w-50', 50, False),
        ('w-bday', None, True),
        ('w-gone', None, False),  # not in the history: neither
    ]
    assert load_snapshot(dashboard.cache_path)['shoutouts'][0]['milestone'] == 50
    run(dashboard, client)  # all told: nothing more
    assert client.iter_workout_pages.call_count == 1
