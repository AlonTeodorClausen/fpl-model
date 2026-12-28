"""A plan for up to ten rounds: which team to build, and whether a wildcard is worth using.

The plan continues the one on Mit hold: its teams and chips are carried over round by
round (until a wildcard, if there is one), and only the rounds after it are planned here. All four chips are new from
GW20, and four rounds are few to choose a whole team on.
The plan is saved in its own folder, so it never replaces the weekly advice or the
forecasts that notes/evaluation_protocol.md judges. Evidence: notes/long_plan.md.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

import numpy as np

from fpl_model.chips import LABELS, normalize_chip_inventory, validate_chip_plan
from fpl_model.label_contracts import utc
from fpl_model.optimizer.lineup import refine_plan
from fpl_model.optimizer.transfer_sequences import MAX_ROUNDS, optimize_sequence, relevant_rows
from fpl_model.optimizer.transfers import NoTransferSolution

VERSION = 'long_plan_v2'
FOLDER = 'artifacts/long_plans'
ROUNDS = (6, 8, MAX_ROUNDS)
WORTH = 15.          # points a wildcard gave on average over ten rounds in three seasons
AFTER = 4            # rounds a wildcard must have left in the plan to be judged
DRAWS, SEED = 3000, 42
WORKERS, TIME_LIMIT, GAP, CLUBS = 6, 60, .001, 3  # about a minute; the plans found were as good as with a larger pool
EVEN = 3.            # points: rounds this close cannot be told apart
NEAR, OFTEN, MOST = 6, 2/3, 5  # names shown as a direction: in most plans within six rounds, at most five each way


def ready(data, now):
    """A copy to forecast from, where matches that are over count. Raises when something is missing."""
    from fpl_model.autopilot import count_played
    from fpl_model.readiness import assess_deadline_readiness
    data = dict(data)
    count_played(data)
    status = assess_deadline_readiness(data, now)
    if status['new_forecast_status'] != 'ready':
        raise ValueError('De hentede data er ikke komplette. Hent nye på Justér, og prøv igen.')
    return data


def coming(data, rounds, now):
    """The next rounds with a deadline ahead, at most `rounds`."""
    return sorted(e['id'] for e in data['events'] if utc(e['deadline_time']) > now)[:rounds]


def wildcard_rounds(profile, events):
    """Rounds where a wildcard is left and still has time to pay off. The last rounds of the season always count."""
    halves = normalize_chip_inventory(profile)['halves']
    left = lambda e: halves['first' if e <= 19 else 'second']['wildcard']['status'] == 'available'
    return [e for e in events if left(e) and (events[-1]-e+1 >= AFTER or events[-1] == 38)]


def planned_chips(profile, events, advice=None):
    """Chips that are already placed: the ones on Mit hold, or else an old free hit in its last round."""
    if advice and (advice['chips'] or advice['last_event'] >= 19):
        return {int(e): name for e, name in advice['chips'].items() if int(e) in events}
    old = normalize_chip_inventory(profile)['halves']['first']['free_hit']
    return {19: 'free_hit'} if events[0] <= 19 in events and old['status'] == 'available' else {}


def wildcard_options(profile, events, advice=None):
    """Wildcard rounds the long plan may try. Mit hold decides the next round, and the old chips from GW16 on."""
    decided = 0 if not advice else 19 if events[0] <= 19 <= advice['last_event'] else events[0]
    placed = planned_chips(profile, events, advice)
    return [e for e in wildcard_rounds(profile, events) if e > decided and e not in placed]


def forecast(root, data, events, now, progress=None):
    """The chosen advice model, with FPL's own return dates for injured and suspended players."""
    from fpl_model.market_blend import latest_market
    from fpl_model.model_evolution import model_v4
    from fpl_model.models.baseline import BaselineConfig
    from fpl_model.preferences import use_odds
    from fpl_model.transfer_planner import forecast_bundle
    root = Path(root)
    market = latest_market(root/'data/raw', data, events[0], now) if use_odds(root) else None
    # Ten rounds of scenarios fill about 60 MB, and only the finished plan is needed afterwards.
    with tempfile.TemporaryDirectory() as folder:
        return forecast_bundle(data, events, BaselineConfig(), origin_at=now.isoformat(), cache_root=folder,
                               draws=DRAWS, seed=SEED, availability_policy='return_dates', evolution=model_v4(), market=market, progress=progress)


def make_plan(bundle, profile, *, advice=None, rounds=None, wanted=(), excluded=(), progress=None, asked=None):
    """Solve the plan without a wildcard and with one in each possible round, and compare them.

    advice: the plan on Mit hold (ui.long_plan.weekly_advice). Every plan has its teams until a wildcard is used.
    rounds: wildcard rounds to try (all possible ones when None).
    wanted: players who must be in the team from the wildcard round on, or from the start without one.
    """
    from fpl_model.sequence_planner import _evaluate
    events, first = bundle['events'], bundle['events'][0]
    context = dict(deadlines=bundle['metadata']['deadlines'], origin_at=bundle['metadata']['forecast_origin_at'])
    asked, decided = asked or advice and advice['created_at'], {}
    for event, squad in sorted((int(e), s) for e, s in advice['squads'].items()) if advice else ():
        if event not in events or set(squad) & set(excluded):
            break  # the user will not buy a player Mit hold suggests, so the plan is its own from here
        decided[event] = squad
    if not decided:
        advice = None
    placed = planned_chips(profile, events, advice)
    possible = wildcard_options(profile, events, advice)
    options = [None, *(possible if rounds is None else [e for e in rounds if e in possible])]
    owned = {r['player_id'] for r in profile['players']}
    rows = relevant_rows(bundle['rows'], owned | set(wanted) | {i for s in decided.values() for i in s}
                         | {r['player_id'] for r in (profile.get('pre_transfer_state') or {}).get('players', [])}, excluded=excluded, clubs=CLUBS)

    def solve(event):
        chips = validate_chip_plan({**placed, **({event: 'wildcard'} if event else {})}, profile, events, **context)
        # Without a wildcard the wanted players cannot all be bought at once, so that plan is the model's own.
        try:
            return optimize_sequence(rows, profile, first_count=None, free_count=True, max_per_gw=2, max_total=len(events),
                                     chip_plan=chips, chip_context=context, excluded=excluded, wanted=wanted if event else (),
                                     wanted_from=event, time_limit=TIME_LIMIT, gap=GAP,
                                     fixed={e: s for e, s in decided.items() if not event or e < event})
        except NoTransferSolution as exc:
            return str(exc)

    solved, failed = {}, {}
    with ThreadPoolExecutor(WORKERS) as pool:  # the solver releases Python while it works
        for done, (event, result) in enumerate(zip(options, pool.map(solve, options)), 1):
            if progress:
                progress(f'Prøver Wildcard i forskellige runder: {done} af {len(options)}')
            if isinstance(result, str):
                failed[event] = result
            else:
                solved[event] = result
    if None not in solved and advice:  # for example a price rise since the advice was made: keep the next round if possible
        fewer = dict(advice, squads={str(first): decided[first]}) if len(decided) > 1 else None
        return make_plan(bundle, profile, advice=fewer, rounds=rounds, wanted=wanted, excluded=excluded, progress=progress, asked=asked)
    if None not in solved:
        raise ValueError(f'Planen uden Wildcard kunne ikke beregnes. {failed.get(None, "")}'.strip())
    cache, values, plans = {}, {}, []
    for event, plan in solved.items():
        refine_plan(plan, bundle, cache)
        weekly, per_gw = _evaluate(plan, bundle)
        values[event] = np.sum(weekly, axis=0)
        plan.update(wildcard=event, per_gw=per_gw, total_points=float(values[event].mean()))
    for event, plan in solved.items():
        gain = values[event]-values[None]
        plan.update(gain=float(gain.mean()), p_beat=float((gain > 0).mean()), low=float(np.quantile(gain, .1)), high=float(np.quantile(gain, .9)))
        plans.append(plan)
    shown = {i for p in plans for s in p['steps'] for i in (*s['squad'], *s['permanent_squad_after'], *s['in'], *s['out'])} | set(wanted) | set(excluded)
    dated = {r['player_id'] for r in bundle['metadata']['derived_availability_assumptions'] if 'venter' in r['reason']}
    best = max((p for p in plans if p['wildcard']), key=lambda p: p['gain'], default=None)
    return dict(version=VERSION, created_at=datetime.now(timezone.utc).isoformat(), events=events, first_event=first,
                model_version=bundle['metadata']['model_version'], data_at=bundle['metadata']['source_available_at'],
                deadlines={str(k): v for k, v in bundle['metadata']['deadlines'].items()}, profile=profile,
                advice_at=asked, squads={str(e): sorted(s) for e, s in decided.items()}, chips={str(e): name for e, name in sorted(placed.items())},
                choices=dict(rounds=rounds, wanted=sorted(wanted), excluded=sorted(excluded)),
                best_wildcard=best['wildcard'] if best else None,
                use_wildcard=bool(best) and (best['gain'] >= WORTH or (events[-1] == 38 and best['gain'] > 0)),
                plans=plans, failed={str(k): v for k, v in failed.items()}, returning=sorted(dated),
                points_ahead={e: {r['player_id']: round(r['xp'], 2) for r in bundle['rows'][e]} for e in events},
                players_by_event={e: [r for r in bundle['rows'][e] if r['player_id'] in shown] for e in events})


def save_plan(root, report):
    from fpl_model.transfer_planner import save_report
    return save_report(report, Path(root)/FOLDER)


def latest_plan(root):
    for path in sorted((Path(root)/FOLDER).glob('[!.]*/report.json'), reverse=True):
        try:
            report = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if report.get('version') == VERSION:
            return report
    return None


def plan_for(report, wildcard):
    return next((p for p in report['plans'] if p['wildcard'] == wildcard), None)


def changed(report, advice):
    """What is new on Mit hold since the plan was made: 'now' (the next round), 'later' or None."""
    if advice['created_at'] == report['advice_at']:
        return None
    first = str(advice['event'])
    if report['squads'].get(first) != sorted(advice['squads'][first]):
        return 'now'
    same = report['chips'] == advice['chips'] and report['squads'] == {e: sorted(s) for e, s in advice['squads'].items()}
    return None if same else 'later'


def direction(report):
    """Players who have come in or gone out in most of the plans within six rounds, whichever round the wildcard is used in.

    One plan's exact transfers are only one of many that are about as good, so the page shows these names instead.
    Returns (bought, sold): how many plans, the first and last round it happens in, and whether a sold player is bought again later.
    """
    owned, end = {p['player_id'] for p in report['profile']['players']}, report['events'][:NEAR][-1]
    bought, sold = {}, {}
    for plan in report['plans']:
        teams = [(s['event'], set(s['permanent_squad_after'])) for s in plan['steps']]  # not a free hit team
        near, later = [t for t in teams if t[0] <= end], [t for t in teams if t[0] > end]
        final = near[-1][1]
        for i in final-owned:
            bought.setdefault(i, []).append((next(e for e, team in near if i in team), False))
        for i in owned-final:
            sold.setdefault(i, []).append((next(e for e, team in near if i not in team), any(i in team for _, team in later)))
    return tuple(sorted((dict(player_id=i, plans=len(found), first=min(found)[0], last=max(found)[0], back=sum(b for _, b in found) > len(found)/2)
                         for i, found in table.items() if len(found) >= OFTEN*len(report['plans'])),
                        key=lambda r: (-r['plans'], r['first'], r['last'], r['player_id']))[:MOST] for table in (bought, sold))


def _join_rounds(events):
    names = [f'GW{e}' for e in sorted(events)]
    return names[0] if len(names) == 1 else ', '.join(names[:-1])+' og '+names[-1]


def odd_rounds(fixtures, events, clubs=20):
    """Rounds where some clubs play twice or not at all, as far as the fixture list knows."""
    found = []
    for event in events:
        games = Counter(t for f in fixtures if f.get('event') == event for t in (f['team_h'], f['team_a']))
        if games and (len(games) < clubs or max(games.values()) > 1):
            found.append(event)
    return found


def verdict(report):
    """Heading and one plain Danish explanation."""
    from fpl_model.ui.presentation import da
    best = plan_for(report, report['best_wildcard']) if report['best_wildcard'] else None
    span = f"GW{report['events'][0]}–{report['events'][-1]}"
    if best is None:
        return 'Plan uden Wildcard', f'Du har ikke et {LABELS["wildcard"]}, der kan nå at virke i {span}.'
    new = report['events'][0] <= 19 < best['wildcard']
    used = new and report.get('profile') and normalize_chip_inventory(report['profile'])['halves']['first']['wildcard'].get('used_event')
    whose = 'dit nye' if new else 'dit'
    start = ('Du får et nyt Wildcard i GW20'+(f'. Det første brugte du i GW{used}. ' if used else '. ')) if new else ''
    points = da(best['gain'], 0, sign=True)
    even = [p['wildcard'] for p in report['plans'] if p['wildcard'] and p is not best and best['gain']-p['gain'] <= EVEN]
    close = f" {_join_rounds(even)} er omtrent lige så {'god' if len(even) == 1 else 'gode'}." if even else ''
    if report['use_wildcard']:
        return f"Brug {whose} Wildcard i GW{best['wildcard']}", f'{start}Det ventes at give {points} point over {span}, mere end et gennemsnitligt Wildcard i vores test ({WORTH:.0f} point).{close}'
    return f'Gem {whose} Wildcard', (f"{start}Den bedste runde er GW{best['wildcard']}, men det ventes kun at give {points} point over {span}. "
                                f'I vores test gav et Wildcard {WORTH:.0f} point i snit, så vent hellere, til du har brug for det.')
