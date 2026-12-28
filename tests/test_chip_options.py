"""Good rounds for each chip: expected from the cup dates until FPL's own fixture list says it."""
from copy import deepcopy

import pytest

from fpl_model import chip_options
from fpl_model.chip_options import options, special_rounds, starting_point
from fpl_model.ui.chip_art import ideas_html, season_html
from test_chips import ready_profile

NAMES = ('EVE', 'TOT', 'MCI', 'MUN', 'FUL', 'LIV', 'IPS', 'CRY', *(f'T{i}' for i in range(9, 21)))


def season(name='2026-2027'):
    """Twenty clubs with one match each in every round; clubs 1–8 meet in pairs in GW30."""
    return dict(season=name, teams=[dict(id=i, short_name=n) for i, n in enumerate(NAMES, 1)], players=[dict(id=i, team=1+i % 20) for i in range(1, 61)],
                fixtures=[dict(id=100*e+k, event=e, team_h=2*k+1, team_a=2*k+2) for e in range(20, 39) for k in range(10)])


def move(data, fixture, event):
    next(f for f in data['fixtures'] if f['id'] == fixture)['event'] = event


def rounds(found, chip):
    return [(o['events'], o['sure']) for o in found[chip]]


def test_before_the_cups_are_played_each_chip_gets_expected_rounds_that_do_not_clash():
    found = options(season(), ready_profile(), 18)
    assert rounds(found, 'free_hit') == [((33,), 'likely'), ((30,), 'likely')]
    assert rounds(found, 'bench_boost') == [((32,), 'maybe'), ((35, 36), 'maybe')]
    assert rounds(found, 'triple_captain') == [((35, 36), 'maybe'), ((32,), 'maybe')]
    assert rounds(found, 'wildcard') == [((31,), 'maybe'), ((34,), 'maybe')]
    picks = starting_point(found)
    assert picks == dict(wildcard=(31,), bench_boost=(32,), free_hit=(33,), triple_captain=(35, 36))
    line, cards = season_html(picks, special_rounds(season(), 20), 20), ideas_html(found, picks)
    assert line.count('<li') == 18 and line.count('chip-art') == 4 and line.count('is-blank"') == 3  # 35–36 is one cell; one in the key
    assert cards.count('is-pick') == 4 and cards.index('Wildcard') < cards.index('Bench Boost') < cards.index('Free Hit') < cards.index('Triple Captain')


def test_fpls_own_fixture_list_replaces_what_was_expected():
    data = season()
    move(data, 3000, 32)       # clubs 1 and 2 play twice in GW32 and miss GW30
    found = {(r['kind'], r['events']): r for r in special_rounds(data, 20)}
    assert found['blank', (30,)]['sure'] == found['double', (32,)]['sure'] == 'confirmed'
    assert found['blank', (30,)]['clubs'] == found['double', (32,)]['clubs'] == {1, 2}
    assert found['blank', (33,)]['sure'] == 'likely' and ('double', (35, 36)) in found     # the FA Cup is still to come
    move(data, 3304, 36)
    assert [(r['kind'], r['events'], r['sure']) for r in special_rounds(data, 20)] == [
        ('blank', (30,), 'confirmed'), ('double', (32,), 'confirmed'), ('blank', (33,), 'confirmed'), ('double', (36,), 'confirmed')]
    waiting = deepcopy(data)
    move(waiting, 3304, None)  # postponed without a new round: GW35 and GW36 are both possible again
    assert ((35, 36), 'maybe') in [(r['events'], r['sure']) for r in special_rounds(waiting, 20)]
    profile = ready_profile()
    mine = sum(1+p['player_id'] % 20 in (1, 2) for p in profile['players'])
    text = next(o['text'] for o in options(data, profile, 20)['free_hit'] if o['events'] == (30,))
    assert mine and f'{mine} af dine spillere mangler kamp' in text


def test_only_unused_chips_and_rounds_ahead_are_suggested_and_another_season_knows_no_cups():
    profile = ready_profile()
    profile['chip_inventory']['halves']['second']['free_hit'].update(status='used', used_event=30)
    data = season()
    found = options(data, profile, 34)
    assert 'free_hit' not in found and not any(found.values())       # the cups are over and every match has its round
    move(data, 3000, None)
    assert rounds(options(data, profile, 34), 'wildcard') == [((34,), 'maybe')]
    assert not any(options(season('2027-2028'), ready_profile(), 18).values())
    assert 'Ingen oplagt runde' in ideas_html(options(season(), ready_profile(), 38), {})


@pytest.mark.parametrize('use', [False, True])
def test_the_long_plan_adds_its_wildcard_round_and_the_best_ordinary_round_for_the_bench(use):
    plan = lambda wildcard, gain: dict(wildcard=wildcard, gain=gain, lineups={str(e): dict(bench=[1, 2]) for e in (19, 20, 21, 22)})
    xp = {'19': 9., '20': 2., '21': 4., '22': 3.}
    report = dict(chips={'19': 'free_hit'}, best_wildcard=21, use_wildcard=use, plans=[plan(None, 0.), plan(21, 16. if use else 8.)],
                  players_by_event={e: [dict(player_id=1, xp=v), dict(player_id=2, xp=v)] for e, v in xp.items()})
    found = options(season(), ready_profile(), 18, report)
    assert rounds(found, 'bench_boost')[-1] == ((21,), 'model')       # GW19 belongs to the old chips
    assert rounds(found, 'wildcard')[0 if use else -1] == ((21,), 'model') and starting_point(found)['wildcard'] == ((21,) if use else (31,))
    assert ('gem den hellere' in ' '.join(o['text'] for o in found['wildcard'])) != use
    report['chips'] = {'22': 'bench_boost'}
    assert rounds(options(season(), ready_profile(), 20, report), 'bench_boost') == [((22,), 'planned')]
    assert chip_options.CUPS['season'] == '2026-2027'
