"""Which kinds of rounds are best for each chip? Rules and results: notes/chip_options.md.

It reuses the forecasts saved by scripts/long_plan_test.py.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json

import numpy as np

from long_plan_test import FIRST_EVENT, LAST_EVENT, ROOT, SEASONS, interval, loaded, random_squad, wildcard_squad
from fpl_model.backtest.replay import play, prune, solve, table
from fpl_model.optimizer.squad import evaluate_squad, optimize_squad
from fpl_model.public_economy import selling_price

CHIPS, SQUADS, WILD_SQUADS = ('tc', 'bb', 'fh'), 10, 5
ORIGINS, AHEAD = range(20, 30), 10
WILDCARDS, WINDOW = range(20, 34), 8
OUT = ROOT/'artifacts/chip_options.json'


def kinds(data):
    """{round: (kind, clubs playing twice, clubs without a match)}"""
    found = {}
    for event in range(FIRST_EVENT, LAST_EVENT+1):
        games = Counter(t for f in data['fixtures'] if f['event'] == event for t in (f['team_h'], f['team_a']))
        twice, none = sum(v > 1 for v in games.values()), 20-len(games)
        kind = 'dobbelt' if twice >= 2 else 'tom' if none >= 4 else 'normal' if not twice and not none else 'andet'
        found[event] = kind, twice, none
    return found


def scored(lineup, rows, actual, chip=None):
    result = [actual.get(r['player_id'], (0, 0)) for r in rows]
    return float(evaluate_squad(lineup, rows, np.array([[r[0] for r in result]], float),
                                np.array([[r[1] > 0 for r in result]]), chip=chip)['points'][0])


def eleven(view, xp, paid, event, season):
    price = {p['id']: p['now_cost'] for p in view['players']}
    own = [r for r in table(view, xp, paid) if r['player_id'] in paid]
    sales = {i: selling_price(paid[i], price[i]) for i in paid}
    return own, next(iter(solve(own, event, season, sales, 0, 1, 0)['lineups'].values())), sales


def expected(view, xp, paid, bank, event, season):
    """What each chip is expected to add for this squad in this round, and the teams behind it."""
    own, lineup, sales = eleven(view, xp, paid, event, season)
    points = {r['player_id']: r['xp'] for r in own}
    pool = prune([r for r in table(view, xp, paid) if r['can_select'] and r['player_id'] in xp], (), keep=6)
    best = optimize_squad(pool, budget=(sum(sales.values())+bank)/10)
    return dict(tc=points[lineup['captain']], bb=sum(points[i] for i in lineup['bench']),
                fh=best['expected_xi_captain']-lineup['expected_xi_captain']), own, lineup, best


def job(task):
    season, number = task
    views, v4, _, actual, data = loaded(season)
    kind = kinds(data)
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == FIRST_EVENT}
    view = dict(views[FIRST_EVENT], players=[p for p in views[FIRST_EVENT]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    squads, rounds, choices, wild = {}, {}, [], []
    weeks = play(season, squad, bank, views, v4, actual, squads=squads)['weeks']
    for event, (paid, bank) in squads.items():
        value, own, lineup, best = expected(views[event], v4[event][event], paid, bank, event, season)
        plain = scored(lineup, own, actual[event])
        rows = [r for r in table(views[event], v4[event][event], paid) if r['player_id'] in best['squad']]
        rounds[event] = dict(season=season, squad=number, event=event, kind=kind[event], expected=value,
                             real=dict(tc=scored(lineup, own, actual[event], 'triple_captain')-plain,
                                       bb=scored(lineup, own, actual[event], 'bench_boost')-plain,
                                       fh=scored(best, rows, actual[event])-plain))
    for origin in ORIGINS:
        paid, bank = squads[origin]
        ahead = [e for e in range(origin, min(origin+AHEAD, LAST_EVENT+1)) if kind[e][0] == 'normal']
        if len(ahead) < 3:
            continue
        seen = {e: expected(views[origin], v4[origin][e], paid, bank, e, season)[0] for e in ahead}
        for chip in CHIPS:
            order = sorted(ahead, key=lambda e: -seen[e][chip])
            mean = lambda rs: float(np.mean([rounds[e]['real'][chip] for e in rs]))
            choices.append(dict(season=season, squad=number, origin=origin, chip=chip, first=mean(order[:1])-mean(ahead), three=mean(order[:3])-mean(ahead),
                                promised=float(seen[order[0]][chip]-np.mean([seen[e][chip] for e in ahead]))))
    for event in WILDCARDS if number < WILD_SQUADS else ():
        paid, bank = squads[event-1]
        price = {p['id']: p['now_cost'] for p in views[event]['players']}
        last = min(event+WINDOW-1, LAST_EVENT)
        xp = {i: sum(v4[event][t].get(i, 0.) for t in range(event, last+1)) for i in v4[event][event]}
        new, left = wildcard_squad(views[event], xp, event, bank+sum(selling_price(paid[i], price[i]) for i in paid))
        after = {}
        used = play(season, new, left, views, v4, actual, first=event, last=last, free=0, squads=after)['weeks']
        double = next((e for e in range(event+1, last+1) if kind[e][0] == 'dobbelt'), None)
        boost = None
        if double:
            own, lineup, _ = eleven(views[double], v4[double][double], after[double][0], double, season)
            boost = scored(lineup, own, actual[double], 'bench_boost')-scored(lineup, own, actual[double])
        wild.append(dict(season=season, squad=number, event=event, double=double, gain=float(sum(used)-sum(weeks[event-FIRST_EVENT:last-FIRST_EVENT+1])),
                         boost_with=boost, boost_without=rounds[double]['real']['bb'] if double else None))
    return list(rounds.values()), choices, wild


def by_round(rows, value, keys=('season', 'event')):
    """One mean per round: the teams meet the same matches."""
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(value(r))
    return [float(np.mean(v)) for v in groups.values()]


def line(values):
    low, high = interval(values)
    return f'{np.mean(values):+5.1f} ({low:+.1f} til {high:+.1f}, {len(values)} runder)'


def main():
    with ProcessPoolExecutor(6) as pool:
        parts = list(pool.map(job, [(s, n) for n in range(SQUADS) for s in SEASONS]))
    rounds, choices, wild = ([r for part in parts for r in part[k]] for k in range(3))
    OUT.write_text(json.dumps(dict(rounds=rounds, choices=choices, wildcards=wild)))
    print('Del 1: gevinst pr. chip')
    groups = {'normal': lambda k: k[0] == 'normal', 'dobbelt, alle': lambda k: k[0] == 'dobbelt', 'dobbelt, 2-3 klubber': lambda k: k[0] == 'dobbelt' and k[1] < 4,
              'dobbelt, 4+ klubber': lambda k: k[0] == 'dobbelt' and k[1] >= 4, 'tom, 4+ klubber': lambda k: k[0] == 'tom'}
    for chip in CHIPS:
        for name, test in groups.items():
            part = [r for r in rounds if test(r['kind'])]
            seasons = ' '.join(f"{s[2:]}: {np.mean(v):+.1f}" for s in SEASONS if (v := by_round([r for r in part if r['season'] == s], lambda r: r['real'][chip])))
            print(f"  {chip} {name:21} faktisk {line(by_round(part, lambda r: r['real'][chip]))}  forventet {np.mean([r['expected'][chip] for r in part]):+.1f}  tab {np.mean([r['real'][chip] < 0 for r in part]):.0%}  {seasons}")
    print('Del 2: valg mellem normale runder op til 10 frem, mod gennemsnittet af dem')
    for chip in CHIPS:
        part = [r for r in choices if r['chip'] == chip]
        for key in ('first', 'three'):
            print(f"  {chip} {'bedste' if key == 'first' else 'tre bedste'}: {line(by_round(part, lambda r: r[key], ('season', 'origin')))}  lovet {np.mean([r['promised'] for r in part]):+.1f}")
    print(f'Del 3: Wildcard, {WINDOW} runder frem')
    soon = lambda r: r['double'] is not None and r['double']-r['event'] <= 2
    for name, part in (('1-2 runder før en dobbeltrunde', [r for r in wild if soon(r)]), ('andre runder', [r for r in wild if not soon(r)])):
        print(f"  {name}: {line(by_round(part, lambda r: r['gain']))}")
    part = [r for r in wild if soon(r)]
    print(f"  Bench Boost i dobbeltrunden, efter Wildcard {line(by_round(part, lambda r: r['boost_with']))} uden {line(by_round(part, lambda r: r['boost_without']))}")


if __name__ == '__main__':
    main()
