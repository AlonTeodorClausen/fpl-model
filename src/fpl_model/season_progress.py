"""The team's season and the model's record, round by round. Reads saved files only.

The season comes from the latest saved public FPL history. The model's record
comes from the saved post-round reviews: for each round and model, the last
forecast made before that round's deadline (notes/evaluation_protocol.md).
"""
import json
from pathlib import Path

from fpl_model.forecast_review import STANDARD_MODEL, model_family
from fpl_model.label_contracts import utc
from fpl_model.public_economy import CHIP_NAMES
from fpl_model.saved_reports import (ADVICE_MODEL, ASSESSMENT_EVENTS, ODDS_MODEL, PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL,
                                     SCORED_MODELS)


def latest_history(raw_root, entry_id=None):
    """history, bootstrap and capture folder of the newest complete team import; None without one."""
    for folder in sorted(Path(raw_root).glob('*'), reverse=True):
        if not (folder/'COMPLETE').is_file():
            continue
        for path in folder.glob(f"raw/fpl_team/{entry_id or '*'}/history.json"):
            try:
                return dict(history=json.loads(path.read_text()),
                            bootstrap=json.loads(path.with_name('bootstrap.json').read_text()), folder=folder)
            except (OSError, ValueError):
                continue
    return None


def season_rows(history, bootstrap):
    """One row per round whose points and bonus are final. Points are after transfer hits."""
    final = {e['id']: e for e in bootstrap['events'] if e.get('finished') and e.get('data_checked')}
    chips = {c['event']: CHIP_NAMES.get(c['name'], c['name']) for c in history.get('chips', [])}
    rows = []
    for week in sorted(history['current'], key=lambda w: w['event']):
        event = final.get(week['event'])
        if event is None:
            continue
        points, average = week['points']-week['event_transfers_cost'], event['average_entry_score']
        rows.append(dict(event=week['event'], points=points, average=average, difference=points-average,
                         total=week['total_points'], rank=week['overall_rank'],
                         percentile=_number(week.get('overall_rank_percentage')), bench=week['points_on_bench'],
                         transfers=week['event_transfers'], hits=week['event_transfers_cost'],
                         value=week['value']/10, chip=chips.get(week['event'])))
    return rows


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def past_seasons(history):
    """Earlier seasons as the share of all teams you finished ahead of."""
    rows = [dict(season=s['season_name'], points=s['total_points'], rank=s['rank'], percentile=_number(s.get('rank_percentage')))
            for s in history.get('past', [])]
    return [dict(r, ahead=100-r['percentile']) for r in rows if r['percentile'] is not None]


def scored_reviews(root):
    """{(event, model): row} for the last forecast before each deadline."""
    best = {}
    for path in sorted((Path(root)/'artifacts/forecast_reviews').glob('*/report.json')):
        try:
            review = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        family = model_family(review.get('model_version')) or STANDARD_MODEL
        plans = {int(w['event']): w for w in ((review.get('team_comparison') or {}).get('per_gw') or [])}
        made, deadline = review.get('forecast_origin_at'), review.get('deadline_at')
        if family not in SCORED_MODELS or not made or not deadline or utc(made) >= utc(deadline):
            continue  # made before its first round, so also before every later one
        for event, result in (review.get('events') or {}).items():
            model, reference = (result or {}).get('model') or {}, (result or {}).get('reference') or {}
            if not model.get('n'):
                continue
            key = int(event), family
            if key in best and utc(best[key]['made_at']) > utc(made):
                continue
            plan = plans.get(int(event), {})
            suggested, hold = plan.get('suggested_net_points'), plan.get('hold_net_points')
            best[key] = dict(event=int(event), model=family, made_at=made, error=model['points']['mae'],
                             simple_error=(reference.get('points') or {}).get('mae'), crps=model['points']['crps'],
                             suggested=suggested, hold=hold, promised=plan.get('predicted_gain'),
                             gain=None if suggested is None or hold is None else suggested-hold)
    return best


def model_record(best):
    """One row per round for the model that gave the advice: the current one where it has a score."""
    order = (ADVICE_MODEL, PREVIOUS_MODEL, STANDARD_MODEL, ODDS_MODEL, PREVIOUS_ODDS_MODEL)
    return [next(best[e, m] for m in order if (e, m) in best) for e in sorted({event for event, model in best if model in order})]


def duel(best, events=ASSESSMENT_EVENTS, *, model=ADVICE_MODEL, against=PREVIOUS_MODEL):
    """Two models on the rounds fixed in advance. Lower error is better."""
    rows = []
    for event in events:
        new, old = best.get((event, model)), best.get((event, against))
        done = bool(new and old)
        rows.append(dict(event=event, new=new['crps'] if done else None, old=old['crps'] if done else None))
    return rows
