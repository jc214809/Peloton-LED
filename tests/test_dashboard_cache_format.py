"""The dashboard cache file's exact bytes are pinned, so a refactor of peloton/dashboard*.py
cannot change what a board writes or what an older board's file reads back as."""

import json
from pathlib import Path

from peloton.cache import PERSISTED_KEYS, load_snapshot
from peloton.dashboard import Dashboard
from peloton.demo import demo_bookings, demo_club, demo_data
from peloton.feeds.challenges import parse_challenges
from tests.test_dashboard import setup_dashboard

EXPECTED = Path(__file__).parent / 'fixtures' / 'dashboard_cache_expected.json'
FIXED_NOW = 1_700_000_000.0


def populated_dashboard(tmp_path):
    """A dashboard after a real refresh, then every other persisted field filled with fixed values."""
    dashboard, _client, _token = setup_dashboard(tmp_path, {'cache_path': str(tmp_path / 'cache.json')})
    dashboard.refresh()
    dashboard._publish(
        last_updated=FIXED_NOW,
        generation=7,
        celebrated_pr_ids=['pr-1'],
        pr_shown_at={'pr-1': FIXED_NOW - 60},
        celebrated_milestones=[100, 250],
        milestone_shown_at={'250': FIXED_NOW - 90},
        celebrated_discipline_milestones=['strength:100'],
        discipline_milestone_shown_at={'strength:100': FIXED_NOW - 120},
        name_facts_passes=3,
        name_facts_shown={'fact-a': 2},
        weekly_progress={'workouts': 4, 'minutes': 180},
        challenges=parse_challenges(demo_data()['challenges']),
        booked_classes=demo_bookings(FIXED_NOW),
        club=demo_club(FIXED_NOW),
    )
    dashboard._persist_snapshot()
    return dashboard


def _expected():
    return EXPECTED.read_text(encoding='utf-8').rstrip('\n')


def test_cache_file_is_byte_for_byte_the_stored_copy(tmp_path):
    dashboard = populated_dashboard(tmp_path)
    written = dashboard.cache_path.read_text(encoding='utf-8')
    # The shoutout keys are written only once a live class has been checked, so a board's file doesn't change before.
    assert set(json.loads(written)['snapshot']) == set(PERSISTED_KEYS) - set(SHOUTOUT_KEYS)
    assert written == _expected()


SHOUTOUT_KEYS = ('shoutouts', 'shoutout_checked', 'shoutout_shown_at')
SHOUTOUT = {
    'workout_id': 'w-live',
    'at': FIXED_NOW - 3600,
    'instructor': 'Jess Sims',
    'title': '45 min Bootcamp',
    'discipline': 'bike_bootcamp',
    'offset': 1112,
    'quote': '@kray4567, holy hip-hop, 50 bootcamps.',
    'name_words': 1,
    'handle': 'kray4567',
}


def test_shoutouts_are_written_once_set_and_read_back(tmp_path):
    dashboard = populated_dashboard(tmp_path)
    dashboard._publish(shoutouts=[SHOUTOUT], shoutout_checked=['w-live', 'w-other'], shoutout_shown_at={'w-live': FIXED_NOW})
    dashboard._persist_snapshot()
    restored = load_snapshot(dashboard.cache_path)
    assert restored['shoutouts'] == [SHOUTOUT]
    assert restored['shoutout_checked'] == ['w-live', 'w-other']
    assert restored['shoutout_shown_at'] == {'w-live': FIXED_NOW}


def test_a_damaged_shoutout_entry_drops_only_its_own_key(tmp_path):
    dashboard = populated_dashboard(tmp_path)
    broken = {**SHOUTOUT, 'offset': 'soon'}
    dashboard._publish(shoutouts=[broken], shoutout_checked=['w-live', 5], shoutout_shown_at={'w-live': 'yesterday'})
    dashboard._persist_snapshot()
    restored = load_snapshot(dashboard.cache_path)
    assert restored is not None and restored['generation'] == 7
    assert not any(key in restored for key in SHOUTOUT_KEYS)


def test_stored_cache_loads_and_is_written_back_unchanged(tmp_path):
    """Old file in, new code out: a board restarting on this code reads the file and rewrites it identically."""
    cache = tmp_path / 'cache.json'
    cache.write_text(_expected(), encoding='utf-8')
    token = tmp_path / 'token'
    token.write_text('synthetic-token')
    assert load_snapshot(cache) is not None
    dashboard = Dashboard(token, {'cache_path': str(cache)})
    assert dashboard.snapshot()['status'] == 'cached'
    dashboard._persist_snapshot()
    assert cache.read_text(encoding='utf-8') == _expected()
