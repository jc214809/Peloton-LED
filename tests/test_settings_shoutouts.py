"""The settings page's Shoutouts card (ROADMAP 38): the card's hours, each rider's other usernames, and every shoutout
the display found, read from each rider's dashboard cache. Made-up names."""

import json
from unittest.mock import patch

from peloton.cache import save_snapshot
from settings_page import page, shoutouts
from settings_page.form import apply_form
from settings_page.history import cache_paths, rows_paths
from settings_page.page.shoutouts_section import lookback_line, occasion_labels
from tests.test_settings_form import TWO_RIDERS, _card, posted

SHOUTOUT = {
    'workout_id': 'w-live',
    'at': 1797939050,
    'instructor': 'Jess Sims',
    'title': '45 min Bootcamp',
    'discipline': 'bike_bootcamp',
    'offset': 1112,
    'quote': "@kray4567, holy hip-hop, 50 <bootcamps>, y'all.",
    'name_words': 1,
    'handle': 'kray4567',
}
ONE_RIDER = {'display': {'username': 'Rider', 'timezone': 'America/New_York'}}


def test_the_card_is_on_the_page_with_its_fields():
    html = page.settings_page(TWO_RIDERS)
    card = _card(html, 'shoutouts')
    assert 'href="#shoutouts"' in html
    assert 'name="shoutout_hours"' in card and 'placeholder="48"' in card and 'max="336"' in card
    assert 'name="rider_0_shoutout_usernames"' in card and 'name="rider_1_shoutout_usernames"' in card
    assert 'Shoutouts so far' not in card  # no list given: only the settings
    assert 'Adding one makes the board look back' in card
    single = _card(page.settings_page(ONE_RIDER), 'shoutouts')
    assert 'name="shoutout_usernames"' in single and 'rider_0' not in single


def test_hours_save_blank_to_the_default_and_reject_bad_values():
    new, problems = apply_form(TWO_RIDERS, posted(TWO_RIDERS, shoutout_hours='24'))
    assert problems == [] and new['display']['shoutout_hours'] == 24
    new, problems = apply_form(TWO_RIDERS, posted(TWO_RIDERS))
    assert problems == [] and 'shoutout_hours' not in new['display']
    for value in ('0', '337', '2.5'):
        _, problems = apply_form(TWO_RIDERS, posted(TWO_RIDERS, shoutout_hours=value))
        assert problems == ['display.shoutout_hours must be a whole number of hours from 1 to 336'], value


def test_other_usernames_save_per_rider_as_a_list():
    new, problems = apply_form(TWO_RIDERS, posted(TWO_RIDERS, rider_0_shoutout_usernames='@OldName22, other_one  OldName22'))
    assert problems == [] and new['users'][0]['shoutout_usernames'] == ['OldName22', 'other_one']
    assert 'shoutout_usernames' not in new['users'][1] and 'shoutout_usernames' not in new['display']
    card = _card(page.settings_page(new), 'shoutouts')
    assert 'value="OldName22, other_one"' in card
    new, problems = apply_form(new, posted(new, rider_0_shoutout_usernames=''))
    assert problems == [] and 'shoutout_usernames' not in new['users'][0]


def test_a_single_rider_board_saves_its_names_in_display():
    new, problems = apply_form(ONE_RIDER, posted(ONE_RIDER, shoutout_usernames='oldname22'))
    assert problems == [] and new['display']['shoutout_usernames'] == ['oldname22']


def test_a_form_without_the_fields_leaves_them_alone():
    config = {**TWO_RIDERS, 'display': {**TWO_RIDERS['display'], 'shoutout_hours': 6, 'shoutout_usernames': ['x1']}}
    config['users'] = [{**TWO_RIDERS['users'][0], 'shoutout_usernames': ['old1']}, TWO_RIDERS['users'][1]]
    form = posted(config, shoutout_hours=None, shoutout_usernames=None, rider_0_shoutout_usernames=None)
    new, problems = apply_form(config, form)
    assert problems == [] and new['display']['shoutout_hours'] == 6 and new['users'][0]['shoutout_usernames'] == ['old1']


def test_a_rider_whose_name_changed_is_skipped():
    form = posted(TWO_RIDERS, rider_0_shoutout_usernames='old1', rider_0_name='Someone else')
    new, problems = apply_form(TWO_RIDERS, form)
    assert 'shoutout_usernames' not in new['users'][0] and problems


def test_the_list_shows_each_riders_count_and_quotes_escaped():
    found = [
        {'name': 'Joel', 'shoutouts': [SHOUTOUT, {**SHOUTOUT, 'instructor': '', 'title': '', 'offset': 3735}]},
        {'name': 'Jen', 'shoutouts': []},
    ]
    card = _card(page.settings_page(TWO_RIDERS, shoutouts=found), 'shoutouts')
    assert 'Shoutouts so far' in card and '2 shoutouts' in card
    assert '<strong>Jess Sims</strong> &middot; 45 min Bootcamp' in card and 'at 18:32' in card and 'at 1:02:15' in card
    assert '50 &lt;bootcamps&gt;, y&#x27;all.' in card and '<bootcamps>' not in card
    assert 'An instructor' in card and 'a live class' in card
    assert '<h4>Jen</h4><p class="hint">None yet.</p>' in card
    # Each rider heads their own stacked list, the count beside the name.
    assert '<h4>Joel <span class="pill ok">2 shoutouts</span></h4>' in card
    assert '<dt' not in card.split('Shoutouts so far')[1]
    one = _card(page.settings_page(TWO_RIDERS, shoutouts=[{'name': 'Joel', 'shoutouts': [SHOUTOUT]}]), 'shoutouts')
    assert '1 shoutout<' in one


def test_shoutouts_are_read_from_each_riders_cache_newest_first(tmp_path):
    config = {'users': [{'name': 'Joel', 'cache_path': 'joel.json'}, {'name': 'Jen', 'cache_path': 'jen.json'}]}
    older = {**SHOUTOUT, 'workout_id': 'w-old', 'at': SHOUTOUT['at'] - 86400}
    save_snapshot(tmp_path / 'joel.json', {'summaries': [], 'totals': {}, 'last_updated': 1.0, 'shoutouts': [older, SHOUTOUT]})
    found = shoutouts.rider_shoutouts(config, tmp_path, tmp_path / 'token')
    assert [r['name'] for r in found] == ['Joel', 'Jen']
    assert [s['workout_id'] for s in found[0]['shoutouts']] == ['w-live', 'w-old'] and found[1]['shoutouts'] == []
    # Read again only when the file changes.
    with patch.object(shoutouts, 'load_snapshot') as load:
        assert shoutouts.rider_shoutouts(config, tmp_path, tmp_path / 'token')[0]['shoutouts'][0]['workout_id'] == 'w-live'
        load.assert_not_called()


def test_a_damaged_cache_lists_nothing(tmp_path, caplog):
    (tmp_path / 'joel.json').write_text('{"version": 1, "snapshot": "broken"}')
    config = {'users': [{'name': 'Joel', 'cache_path': 'joel.json'}]}
    assert shoutouts.rider_shoutouts(config, tmp_path, tmp_path / 'token') == [{'name': 'Joel', 'shoutouts': [], 'lookback': None}]
    assert 'Could not read the shoutouts' in caplog.text
    payload = {'version': 1, 'snapshot': {'summaries': [], 'totals': {}, 'last_updated': 1.0, 'shoutouts': [{'quote': 5}]}}
    (tmp_path / 'joel.json').write_text(json.dumps(payload) + ' ')
    assert shoutouts.rider_shoutouts(config, tmp_path, tmp_path / 'token')[0]['shoutouts'] == []


def test_a_config_the_page_is_there_to_fix_shows_only_the_settings(tmp_path, caplog):
    assert shoutouts.for_page({'users': [{'name': 'Joel', 'cache_path': 5}]}, tmp_path, tmp_path / 'token') is None
    assert 'Shoutouts unavailable (TypeError)' in caplog.text


def test_a_single_rider_board_reads_the_cache_the_display_uses(tmp_path):
    assert cache_paths({'display': {'username': 'Rider'}}, tmp_path, tmp_path / 'cookies.txt') == [
        ('Rider', tmp_path / 'dashboard-cache.json')
    ]
    assert cache_paths({'display': {'cache_path': 'c.json'}}, tmp_path, tmp_path / 't') == [('This board', tmp_path / 'c.json')]
    assert rows_paths({'display': {'cache_path': 'c.json'}}, tmp_path, tmp_path / 't')[0][1].name.startswith('c')


LOOKBACK = {'handles': ['kray4567'], 'classes': 40, 'checked': ['a'] * 11, 'failed': ['b'], 'found': 2, 'finished_at': None}


def test_each_rider_says_where_the_lookback_is():
    zone = page._zone({'timezone': 'America/New_York'})
    assert 'once the board has your whole history' in lookback_line(None, zone)
    assert lookback_line({**LOOKBACK, 'classes': None}, zone) == 'Looking back: reading your workout history.'
    assert 'Looking back: 12 of 40 classes checked' in lookback_line(LOOKBACK, zone)
    finished = lookback_line({**LOOKBACK, 'finished_at': SHOUTOUT['at']}, zone)
    assert finished.startswith('Looked back ') and '40 milestone or birthday classes, 2 shoutouts found' in finished
    assert '1 couldn&rsquo;t be read' in finished
    clean = lookback_line({**LOOKBACK, 'classes': 1, 'found': 1, 'failed': [], 'finished_at': 1.0}, zone)
    assert '1 milestone or birthday class, 1 shoutout found.' in clean and 'read' not in clean
    found = [{'name': 'Joel', 'shoutouts': [SHOUTOUT], 'lookback': LOOKBACK}, {'name': 'Jen', 'shoutouts': [], 'lookback': None}]
    card = _card(page.settings_page(TWO_RIDERS, shoutouts=found), 'shoutouts')
    assert '12 of 40 classes checked' in card and 'once the board has your whole history' in card


def test_the_lookback_state_is_read_from_each_riders_cache(tmp_path):
    config = {'users': [{'name': 'Joel', 'cache_path': 'joel.json'}]}
    save_snapshot(tmp_path / 'joel.json', {'summaries': [], 'totals': {}, 'last_updated': 1.0, 'shoutout_lookback': LOOKBACK})
    assert shoutouts.rider_shoutouts(config, tmp_path, tmp_path / 'token')[0]['lookback'] == LOOKBACK


def test_each_shoutout_says_what_its_class_was():
    rows = [
        {**SHOUTOUT, 'milestone': 400, 'discipline': 'cycling', 'birthday': False},
        {**SHOUTOUT, 'workout_id': 'b', 'milestone': 100, 'discipline': 'circuit', 'birthday': True},
        {**SHOUTOUT, 'workout_id': 'c', 'milestone': None, 'birthday': True},
        {**SHOUTOUT, 'workout_id': 'd', 'milestone': None, 'birthday': False},
    ]
    assert [occasion_labels(s) for s in rows + [SHOUTOUT]] == [
        ['400th Ride'],
        ['100th Tread Boot Camp', 'Birthday'],
        ['Birthday'],
        [],
        [],  # saved before this was kept
    ]
    assert occasion_labels({'milestone': 1, 'discipline': 'strength'}) == ['1st Strength']
    assert occasion_labels({'milestone': 50, 'discipline': 'bike_bootcamp'}) == ['50th Bike Boot Camp']
    assert occasion_labels({'milestone': 50, 'discipline': ''}) == ['50th Class']
    card = _card(page.settings_page(TWO_RIDERS, shoutouts=[{'name': 'Joel', 'shoutouts': rows}]), 'shoutouts')
    assert '<span class="pill ok">400th Ride</span>' in card
    assert '<span class="pill ok">100th Tread Boot Camp</span> <span class="pill ok">Birthday</span>' in card
    assert card.count('pill ok') == 1 + 4  # the count, then one per milestone and one per birthday
