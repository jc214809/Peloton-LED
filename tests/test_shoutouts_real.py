"""The matcher on the real caption files of the 2026-12-22 sweep (ROADMAP 38): all five shoutouts found, no other
handle matched anywhere. The files name real riders, so they stay out of the public repo
(`tests/fixtures/shoutouts/real/`, gitignored); without them, this is skipped."""

import json
from pathlib import Path

import pytest

from peloton.feeds.shoutouts import find_shoutout, parse_cues

REAL = Path(__file__).parent / 'fixtures' / 'shoutouts' / 'real'
pytestmark = pytest.mark.skipif(not (REAL / 'expected.json').exists(), reason='real caption files are local only')


def _found(handles, birthday=False):
    expected = json.loads((REAL / 'expected.json').read_text(encoding='utf-8'))
    hits = {}
    for path in sorted(REAL.glob('*.vtt')):
        milestone = expected['milestones'].get(path.stem)
        found = find_shoutout(
            parse_cues(path.read_text(encoding='utf-8', errors='replace')), handles, [milestone] if milestone else [], birthday
        )
        if found:
            hits[path.stem] = [found['offset'], found['handle']]
    return expected, hits


def test_every_real_shoutout_is_found_and_nothing_else():
    expected, hits = _found(json.loads((REAL / 'expected.json').read_text(encoding='utf-8'))['handles'])
    assert hits == expected['shoutouts']


def test_no_made_up_handle_matches_a_real_class():
    expected = json.loads((REAL / 'expected.json').read_text(encoding='utf-8'))
    for handle in expected['decoys']:
        assert _found([handle])[1] == {}, handle


def test_no_made_up_handle_matches_even_if_every_class_were_on_the_riders_birthday():
    # "Birthday" is said in 30 of the 41 classes: the worst case for the birthday rule.
    expected = json.loads((REAL / 'expected.json').read_text(encoding='utf-8'))
    assert _found(expected['handles'], birthday=True)[1] == expected['shoutouts']
    for handle in expected['decoys']:
        assert _found([handle], birthday=True)[1] == {}, handle
