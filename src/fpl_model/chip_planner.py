"""When to use chips that are about to expire, planned together with the transfers.

Every legal placement in the forecast horizon is solved as one joint plan, so a
chip is only credited with what it adds after the transfers have adapted to it.
Evidence and limits: notes/chip_plan.md. Nothing here activates a chip on FPL.
"""
from itertools import product

import numpy as np

from fpl_model.chips import normalize_chip_inventory, validate_chip_plan
from fpl_model.optimizer.lineup import refine_plan
from fpl_model.optimizer.transfer_sequences import optimize_sequence, relevant_rows
from fpl_model.optimizer.transfers import NoTransferSolution

VERSION = 'expiring_chips_v1'
MAX_JOINT = 13      # two chips in three rounds; more chips use the shortlist below
CLOSE = 1.          # points: placements this close are treated as equal


def expiring_chips(profile, events):
    """Unused chips whose last round is inside the horizon, and that round."""
    last = 19 if events[0] <= 19 else 38
    inventory = normalize_chip_inventory(profile)
    if last not in events or inventory.get('active_chip'):
        return [], last
    half = inventory['halves']['first' if last == 19 else 'second']
    return [name for name, row in half.items() if row['status'] == 'available'], last


def placements(names, events, profile, context):
    """Every legal {event: chip}, including leaving chips unused."""
    found = []
    for choice in product((None, *events), repeat=len(names)):
        used = [e for e in choice if e is not None]
        if len(set(used)) != len(used):
            continue
        plan = {e: n for e, n in zip(choice, names) if e is not None}
        try:
            found.append(validate_chip_plan(plan, profile, events, **context))
        except ValueError:
            continue  # for example a free hit in two rounds in a row
    return found


def plan_chips(bundle, profile, *, max_per_gw=2, max_total=4, time_limit=30, progress=None):
    """Compare placements for the chips that expire; None when no chip does."""
    from fpl_model.sequence_planner import _evaluate
    events = bundle['events']
    names, last = expiring_chips(profile, events)
    if not names:
        return None
    context = dict(deadlines=bundle['metadata']['deadlines'], origin_at=bundle['metadata']['forecast_origin_at'])
    legal = placements(names, [e for e in events if e <= last], profile, context)
    rows = relevant_rows(bundle['rows'], {r['player_id'] for r in profile['players']}
                         | {r['player_id'] for r in (profile.get('pre_transfer_state') or {}).get('players', [])})
    labels = {r['player_id']: r['name'] for r in bundle['rows'][events[0]]}
    cache, solved, values = {}, {}, {}
    key = lambda plan: tuple(sorted(plan.items()))

    def solve(plan):
        if key(plan) in solved:
            return
        if progress:
            progress(f'Chipplan {len(solved)+1} …')
        try:
            result = optimize_sequence(rows, profile, first_count=None, free_count=True, max_per_gw=max_per_gw,
                                       max_total=max_total, time_limit=time_limit, chip_plan=plan, chip_context=context)
        except NoTransferSolution:
            return
        refine_plan(result, bundle, cache)
        weekly, _ = _evaluate(result, bundle)
        values[key(plan)] = np.sum(weekly, axis=0)
        first = result['steps'][0]
        solved[key(plan)] = dict(chips=plan, objective=float(result['objective']), points=float(values[key(plan)].mean()),
                                 first_in=[labels[i] for i in first['in']] if first['chip'] != 'free_hit' else [],
                                 first_out=[labels[i] for i in first['out']] if first['chip'] != 'free_hit' else [])

    if len(legal) <= MAX_JOINT:
        for plan in legal:
            solve(plan)
    else:  # one chip at a time first, then the combinations that look best together
        for plan in legal:
            if len(plan) <= 1:
                solve(plan)
        if () not in solved:
            return None
        single = lambda item: solved[(item,)]['objective']-solved[()]['objective'] if (item,) in solved else -np.inf
        ranked = sorted((p for p in legal if len(p) > 1), key=lambda p: -sum(map(single, p.items())))
        for plan in ranked[:MAX_JOINT-3]:
            solve(plan)
    if () not in solved:
        return None
    best = max(solved.values(), key=lambda o: o['objective'])
    chosen = best
    if 'free_hit' in best['chips'].values():
        # A free hit is also insurance against injuries, so of equal rounds take the latest.
        when = lambda o: next(e for e, n in o['chips'].items() if n == 'free_hit')
        close = [o for o in solved.values() if set(o['chips'].values()) == set(best['chips'].values())
                 and o['objective'] >= best['objective']-CLOSE]
        chosen = max(close, key=lambda o: (when(o), o['objective']))
    per_chip = {}
    for name in names:
        # Loss from using this chip in another round, with everything else free to adapt.
        by_round = {e: max((o['objective'] for o in solved.values() if o['chips'].get(e) == name), default=None)
                    for e in events if e <= last}
        event = next((e for e, n in chosen['chips'].items() if n == name), None)
        without = solved.get(key({e: n for e, n in chosen['chips'].items() if n != name}))
        difference = values[key(chosen['chips'])]-values[key(without['chips'])] if event and without else None
        per_chip[name] = dict(event=event, gain=float(difference.mean()) if difference is not None else None,
                              p_positive=float((difference > 0).mean()) if difference is not None else None,
                              rounds={str(e): None if v is None else float(v-chosen['objective']) for e, v in by_round.items()})
    text = lambda o: dict(o, chips={str(e): n for e, n in o['chips'].items()})
    return dict(version=VERSION, last_event=last, model_version=bundle['metadata']['model_version'],
                chosen=text(chosen), without_chips=text(solved[()]),
                chips=per_chip, options=[text(o) for o in sorted(solved.values(), key=lambda o: -o['objective'])],
                tried=len(solved), legal=len(legal))


INSURANCE = 3.  # points: a free hit worth less than this is mainly kept for injuries


def chip_lines(advice, event):
    """One plain Danish sentence group per expiring chip, in the order they are used."""
    from fpl_model.chips import LABELS
    from fpl_model.saved_reports import STANDARD_MODEL, model_label
    from fpl_model.ui.presentation import da
    if not advice:
        return []
    last, lines = advice['last_event'], []
    points = lambda v: f"{da(v, 0, sign=True)} point"
    for name, row in sorted(advice['chips'].items(), key=lambda item: item[1]['event'] or 99):
        label, when, gain = LABELS[name], row['event'], row['gain']
        if when is None or gain is None:
            lines.append(f'**{label}** ser ikke ud til at give flere point, før den udløber efter GW{last}.')
            continue
        asked = advice.get('other') or {}
        other = asked.get('chips', {}).get(name, {}).get('event')
        who = 'Den tidligere model' if asked.get('model') in (None, STANDARD_MODEL) else model_label(asked['model'])
        doubt = f' {who} foretrækker GW{other}, så valget er tæt.' if other and other != when else ''
        if name == 'free_hit' and gain < INSURANCE and when > event:
            expiry = 'Bagefter udløber det' if when == last else f'Det udløber efter GW{last}'
            lines.append(f'**Brug dit Free Hit i GW{when}.** {expiry}. Det ventes kun at give {points(gain)}, '
                         'så det er mest en forsikring: brug det før, hvis flere af dine spillere bliver skadet.')
            continue
        because = {'bench_boost': ', fordi hele bænken tæller med', 'triple_captain': ', fordi anføreren tæller tre gange'}.get(name, '')
        rest = {int(e): v for e, v in row['rounds'].items() if v is not None and int(e) != when and int(e) >= event}
        behind = f' Den næstbedste runde er GW{max(rest, key=rest.get)}, {da(max(0, -max(rest.values())))} point efter.' if rest and not doubt else ''
        lines.append(f'**Brug {label} i GW{when}.** Den ventes at give {points(gain)}{because}.{doubt or behind}')
    return lines
