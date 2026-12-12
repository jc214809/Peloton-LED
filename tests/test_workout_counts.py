"""The per-rider `workout_counts` setting (ROADMAP 37): Peloton's overview has an Overall and a Peloton list of
counts, and one setting picks which the totals, milestones and celebrations all use."""

import json

import pytest

from peloton.cache import load_snapshot, save_snapshot
from peloton.dashboard import Dashboard
from peloton.dashboard_state import apply_count_choice
from peloton.feeds.goals import celebrated_on_other_count
from peloton.stats.totals import PELOTON_COUNTS_KEY, chosen_totals, extract_count_totals
from tests.test_dashboard import setup_dashboard

NOW = 1_765_000_000.0


def _counts(total, walking, cardio):
    """The overview's shape for one list (as /api/user/{id}/overview sent it on 2026-12-10)."""
    return {
        'total_workouts': total,
        'workouts': [
            {'name': 'Cycling', 'slug': 'cycling', 'count': 653, 'icon_url': 'https://example.com/c.png', 'workout_name': 'Cycling'},
            {'name': 'Walking', 'slug': 'walking', 'count': walking, 'icon_url': 'https://example.com/w.png', 'workout_name': 'Walking'},
            {'name': 'Cardio', 'slug': 'cardio', 'count': cardio, 'icon_url': 'https://example.com/x.png', 'workout_name': 'Cardio'},
        ],
    }


# Joel's real figures that day: 12 more walks and 5 more cardio in Overall, from watch-synced imports.
OVERVIEW = {
    'workout_counts': _counts(2182, 211, 95),
    PELOTON_COUNTS_KEY: _counts(2165, 199, 90),
    'user_has_imported_non_partner_3p_workout': True,
    'streaks': {'current_weekly': 3},
}
OVERALL = {'Total Workouts': 2182, 'Cycling': 653, 'Walking': 211, 'Cardio': 95}
PELOTON = {'Total Workouts': 2165, 'Cycling': 653, 'Walking': 199, 'Cardio': 90}


def test_both_lists_are_parsed_alike():
    assert extract_count_totals(OVERVIEW) == {'overall': OVERALL, 'peloton': PELOTON}


@pytest.mark.parametrize('missing', [None, {}, [], 'text', {'total_workouts': 'many', 'workouts': [{'name': 'Walking', 'count': -1}]}])
def test_a_missing_or_broken_peloton_list_is_empty(missing):
    overview = dict(OVERVIEW, **{PELOTON_COUNTS_KEY: missing})
    assert extract_count_totals(overview) == {'overall': OVERALL, 'peloton': {}}
    assert extract_count_totals(None) == {'overall': {}, 'peloton': {}}


def test_chosen_totals_fall_back_to_overall():
    both = {'overall': OVERALL, 'peloton': PELOTON}
    assert chosen_totals(both, 'peloton') == PELOTON
    assert chosen_totals(both, 'overall') == OVERALL
    assert chosen_totals(both, None) == OVERALL
    assert chosen_totals({'overall': OVERALL, 'peloton': {}}, 'peloton') == OVERALL, 'no Peloton list: show Overall, not nothing'
    assert chosen_totals({'peloton': PELOTON}, 'overall') == {}
    assert chosen_totals(None, 'peloton') == {}


def test_celebrated_on_other_count_needs_both_counts():
    other = celebrated_on_other_count
    assert other(2170, PELOTON, OVERALL) and other('walking:200', PELOTON, OVERALL)
    assert not other(2165, PELOTON, OVERALL), 'reached on both'
    assert not other('walking:100', PELOTON, OVERALL) and not other('cycling:600', PELOTON, OVERALL)
    assert not other(2170, OVERALL, PELOTON) and not other('walking:200', OVERALL, PELOTON), 'Overall is never behind'
    assert not other(2190, PELOTON, OVERALL), 'reached on neither'
    # A count either side lacks keeps it, so a bad overview never forgets one (or celebrates old ones again).
    for broken in ({}, None, {'Total Workouts': True}, {'Walking': 0}):
        assert not other(2170, broken, OVERALL) and not other(2170, PELOTON, broken)
    assert not other('walking:200', {'Total Workouts': 1, 'Walking': 0}, {'Total Workouts': 1}), 'Overall without walking'
    assert not other('rowing:100', PELOTON, OVERALL), 'a discipline neither holds'
    assert not other('not-a-key', PELOTON, OVERALL) and not other(True, PELOTON, OVERALL)


def _celebrated(**extra):
    return {
        'count_totals': {'overall': OVERALL, 'peloton': PELOTON},
        'totals': OVERALL,
        'celebrated_milestones': [100, 2000, 2170],
        'milestone_shown_at': {'2170': NOW, '2000': NOW},
        'celebrated_discipline_milestones': ['cycling:600', 'walking:200'],
        'discipline_milestone_shown_at': {'walking:200': NOW, 'cardio:50': NOW},
        **extra,
    }


def test_switching_to_peloton_forgets_what_it_has_not_reached():
    data = apply_count_choice(_celebrated(), {'workout_counts': 'peloton'})
    assert data['totals'] == PELOTON
    assert data['celebrated_milestones'] == [100, 2000]
    assert data['milestone_shown_at'] == {'2000': NOW}
    assert data['celebrated_discipline_milestones'] == ['cycling:600']
    assert data['discipline_milestone_shown_at'] == {'cardio:50': NOW}, 'a clock left would celebrate it again at midnight'


def test_a_count_dropping_on_its_own_forgets_nothing():
    """A glitchy overview (Strength 0 on both lists) is no switch: what was celebrated stays celebrated."""
    glitch = {'Total Workouts': 10, 'Strength': 0}
    data = _celebrated(count_totals={'overall': glitch, 'peloton': glitch}, celebrated_discipline_milestones=['strength:500'])
    for counts in ('overall', 'peloton'):
        assert apply_count_choice(dict(data), {'workout_counts': counts})['celebrated_discipline_milestones'] == ['strength:500']
        assert apply_count_choice(dict(data), {'workout_counts': counts})['celebrated_milestones'] == [100, 2000, 2170]


def test_a_snapshot_without_celebrations_just_gets_its_totals():
    data = apply_count_choice({'count_totals': {'overall': OVERALL, 'peloton': PELOTON}}, {'workout_counts': 'peloton'})
    assert data == {'count_totals': {'overall': OVERALL, 'peloton': PELOTON}, 'totals': PELOTON}


def test_overall_keeps_everything_and_no_count_totals_keeps_the_totals():
    data = apply_count_choice(_celebrated(), {})
    assert data == _celebrated()
    older = {k: v for k, v in _celebrated().items() if k != 'count_totals'}
    assert apply_count_choice(dict(older), {'workout_counts': 'peloton'})['totals'] == OVERALL


def _dashboard(tmp_path, counts):
    dashboard, client, _ = setup_dashboard(tmp_path, {'cache_path': str(tmp_path / 'cache.json'), 'workout_counts': counts})
    client.get_overview.return_value = dict(client.get_overview.return_value, **OVERVIEW)
    return dashboard


def test_a_peloton_rider_sees_and_celebrates_the_peloton_count(tmp_path):
    dashboard = _dashboard(tmp_path, 'peloton')
    dashboard._publish(celebrated_discipline_milestones=['walking:200'], discipline_milestone_shown_at={})
    dashboard.refresh()
    snapshot = dashboard.snapshot()
    assert snapshot['totals'] == PELOTON
    assert snapshot['count_totals'] == {'overall': OVERALL, 'peloton': PELOTON}
    assert snapshot['celebrated_discipline_milestones'] == [], 'celebrated early on Overall: forgotten'
    assert 'walking:200' not in dashboard.pending_discipline_milestones(now=NOW)
    # The 200th walk Peloton counts celebrates.
    overview = dict(dashboard._client.get_overview.return_value)
    overview[PELOTON_COUNTS_KEY] = _counts(2166, 200, 90)
    dashboard._client.get_overview.return_value = overview
    dashboard.refresh()
    assert dashboard.snapshot()['totals']['Walking'] == 200
    assert 'walking:200' in dashboard.pending_discipline_milestones(now=NOW)


def test_an_overall_rider_is_unchanged(tmp_path):
    dashboard = _dashboard(tmp_path, 'overall')
    dashboard._publish(celebrated_discipline_milestones=['walking:200'])
    dashboard.refresh()
    assert dashboard.snapshot()['totals'] == OVERALL
    assert dashboard.snapshot()['celebrated_discipline_milestones'] == ['walking:200']


def test_switching_after_a_restart_needs_no_refresh(tmp_path):
    dashboard = _dashboard(tmp_path, 'overall')
    dashboard.refresh()
    dashboard._persist_snapshot()
    token = tmp_path / 'token'
    restarted = Dashboard(token, {'cache_path': str(tmp_path / 'cache.json'), 'workout_counts': 'peloton'})
    assert restarted.snapshot()['status'] == 'cached'
    assert restarted.snapshot()['totals'] == PELOTON


def test_a_damaged_count_totals_is_dropped_and_the_rest_kept(tmp_path):
    path = tmp_path / 'cache.json'
    base = {'me': {'id': 'u'}, 'totals': OVERALL, 'summaries': [], 'last_updated': NOW}
    for damaged in ([], {'imported': OVERALL}, {'peloton': {'Walking': 'many'}}, {'peloton': []}, {'peloton': {'Walking': True}}):
        save_snapshot(path, dict(base, count_totals=damaged))
        loaded = load_snapshot(path)
        assert 'count_totals' not in loaded and loaded['totals'] == OVERALL, damaged
    save_snapshot(path, dict(base, count_totals={'overall': OVERALL, 'peloton': PELOTON}))
    assert load_snapshot(path)['count_totals'] == {'overall': OVERALL, 'peloton': PELOTON}
    # An older board's cache, without the key, loads as before.
    save_snapshot(path, base)
    assert json.loads(path.read_text())['snapshot'].keys() == base.keys()
    assert load_snapshot(path)['totals'] == OVERALL
