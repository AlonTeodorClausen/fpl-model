"""Summaries of saved transfer reports, without loading them into the UI.

ADVICE_MODEL gives the advice on Mit hold; ODDS_MODEL is the same model with betting
odds, which the user can choose instead. PREVIOUS_MODEL gave the advice before it and
STANDARD_MODEL before that. Both are still saved every round, as the evaluation
protocol needs them. Mit hold lists only these; the transfer lab shows every model.
CANDIDATE_MODEL and NEWEST_MODEL are on trial: saved every round and scored, but they give no advice.
"""
from datetime import timedelta
import json
from pathlib import Path

from fpl_model.forecast_review import STANDARD_MODEL, model_family

MODEL_LABELS = {
    STANDARD_MODEL: 'Tidligere model',
    'component_minutes_v2': 'Minutmodel v2 (første udgave)',
    'component_minutes_v2_1': 'Minutmodel v2.1',
    'component_v6': 'Model v6',
    'component_v6_odds': 'Model v6 med odds',
    'component_v5': 'Model v5',
    'component_v5_odds': 'Model v5 med odds',
    'component_v4': 'Model v4',
    'component_v4_odds': 'Model v4 med odds',
    'component_v3': 'Model v3',
    'component_v3_odds': 'Model v3 med odds',
    'component_attacking_odds_v1': 'Odds til angreb og forsvar',
}
ADVICE_MODEL, ODDS_MODEL = 'component_v4', 'component_v4_odds'
PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL = 'component_v3', 'component_v3_odds'
HOME_MODELS = (ADVICE_MODEL, ODDS_MODEL, PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL, STANDARD_MODEL)
CANDIDATE_MODEL, CANDIDATE_ODDS_MODEL = 'component_v5', 'component_v5_odds'
NEWEST_MODEL, NEWEST_ODDS_MODEL = 'component_v6', 'component_v6_odds'
TRIAL_MODELS = (CANDIDATE_MODEL, CANDIDATE_ODDS_MODEL, NEWEST_MODEL, NEWEST_ODDS_MODEL)
SCORED_MODELS = (*HOME_MODELS, *TRIAL_MODELS)
# Share of the promised transfer gain over four rounds that came true in the 2025-26
# season test (notes/model_v5.md for v4; notes/model_v3.md, notes/odds_blend.md, notes/season_backtest.md).
GAIN_KEPT = {ADVICE_MODEL: .80, ODDS_MODEL: .80, PREVIOUS_MODEL: .55, PREVIOUS_ODDS_MODEL: .58, STANDARD_MODEL: .65}


def model_label(family):
    return MODEL_LABELS.get(family, family or 'Ukendt model')


def report_summary(path):
    """Model family, first GW, its deadline and creation time; None if unreadable."""
    try:
        report = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    forecast = report.get('forecast') or {}
    events = sorted(int(e) for e in (report.get('players_by_event') or {}))
    deadlines = forecast.get('deadlines') or {}
    event = events[0] if events else None
    # Older reports without a model name were made with the standard model.
    family = model_family(forecast.get('model_version')) or STANDARD_MODEL
    return dict(path=Path(path), model=family, event=event,
                deadline_at=deadlines.get(str(event)) if event is not None else None,
                created_at=report.get('created_at'))


def saved_reports(root, *, models=None):
    """Newest first, optionally only some models."""
    rows = []
    for path in sorted((Path(root)/'artifacts/transfers').glob('*/report.json'), reverse=True):
        if path.parent.name.startswith('.'):
            continue
        summary = report_summary(path)
        if summary is None or (models is not None and summary['model'] not in models):
            continue
        rows.append(summary)
    return rows


def counting_reports(root):
    """The run that counts for every GW and model: the last one saved before the deadline."""
    from fpl_model.label_contracts import utc
    latest = {}
    for row in saved_reports(root):
        if not (row['deadline_at'] and row['created_at']) or not _before(row['created_at'], row['deadline_at']):
            continue
        key = (row['event'], row['model'])
        if key not in latest or utc(row['created_at']) > utc(latest[key]['created_at']):
            latest[key] = row
    return [row for _, row in sorted(latest.items())]


def latest_for_deadline(reports, event, deadline_at, model=ADVICE_MODEL):
    """The run that counts for a GW so far: the model's last one before the deadline."""
    rows = [r for r in reports if r['model'] == model and r['event'] == event
            and _before(r['created_at'], deadline_at)]
    return max(rows, key=lambda r: r['created_at']) if rows else None


def advice_row(reports, event, deadline_at, use_odds):
    """The run Mit hold shows. With odds chosen, the plain run steps in when the odds run is missing or older.

    The previous model is shown until the current one has been run for this deadline.
    """
    from fpl_model.label_contracts import utc
    for plain_model, odds_model in ((ADVICE_MODEL, ODDS_MODEL), (PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL)):
        plain = latest_for_deadline(reports, event, deadline_at, plain_model)
        odds = latest_for_deadline(reports, event, deadline_at, odds_model) if use_odds else None
        if odds and plain and utc(plain['created_at'])-utc(odds['created_at']) > timedelta(hours=1):
            return plain  # the autopilot saves both within minutes; a clearly newer run has newer injury news
        if odds or plain:
            return odds or plain
    return None


def same_team(report, profile):
    """Whether a saved report was computed for exactly this team and economy."""
    def key(p):
        return (sorted((r['player_id'], r['selling_price']) for r in p.get('players', [])),
                p.get('bank'), p.get('free_transfers'), p.get('transfers_made'))
    return bool(profile) and key(report.get('profile') or {}) == key(profile)


# Prospective assessment rounds, fixed in advance (notes/evaluation_protocol.md): v3 and v4 first, then v5 and v6.
ASSESSMENT_EVENTS = (17, 18, 19, 20)
CANDIDATE_EVENTS = (18, 19, 20, 21)
NEWEST_EVENTS = (19, 20, 21, 22)


def reviewed_events(root):
    """GWs with a saved post-round review of a forecast that gave the advice."""
    done = set()
    for path in (Path(root)/'artifacts/forecast_reviews').glob('*/report.json'):
        try:
            review = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if (model_family(review.get('model_version')) or STANDARD_MODEL) not in HOME_MODELS:
            continue
        for event, result in (review.get('events') or {}).items():
            if ((result or {}).get('model') or {}).get('n'):
                done.add(int(event))
    return done


def _before(created, deadline):
    from fpl_model.label_contracts import utc
    return bool(created and deadline) and utc(created) < utc(deadline)


def week_checklist(*, event, deadline_at, last_finished_event, data_ready, data_at,
                   team_ready, team_detail, reports, reviewed):
    """The weekly routine as steps with state 'done', 'todo' or 'skip'.

    reports: saved_reports(root) rows (every model). Only runs made before the
    deadline count, per model, as in the evaluation protocol.
    """
    def saved(model):
        return latest_for_deadline(reports, event, deadline_at, model)

    advice = next((r for r in map(saved, HOME_MODELS[:4]) if r), None)
    # The rounds are fixed in advance: every model they compare must be there.
    compared = [saved(m) for m in ((STANDARD_MODEL, PREVIOUS_MODEL) if event in ASSESSMENT_EVENTS else ())
                + ((CANDIDATE_MODEL,) if event in (*CANDIDATE_EVENTS, *NEWEST_EVENTS) else ()) + ((NEWEST_MODEL,) if event in NEWEST_EVENTS else ())]
    reference = compared[0] if compared and all(compared) else None
    steps = [
        dict(title='Hent nye data', state='done' if data_ready else 'todo',
             detail=f'Hentet {data_at}' if data_ready else 'Brug «Hent seneste data» nedenfor'),
        dict(title='Opdatér dit hold', state='done' if team_ready else 'todo',
             detail=team_detail if team_ready else 'Bekræft bank, gratis transfers og spillere, og gem holdet'),
        dict(title='Få ugens forslag', state='done' if advice else 'todo',
             detail=('Gemt · kør gerne igen tæt på deadline' if advice else
                     'Den sidste kørsel før deadline tæller'),
             created_at=advice['created_at'] if advice else None),
    ]
    if compared:
        steps.append(dict(title='Gem sammenligning', state='done' if reference else 'todo',
                          detail=('Gemt' if reference else 'Autopiloten kører også de andre modeller, så vi kan se, hvem der har ret'),
                          created_at=reference['created_at'] if reference else None))
    if last_finished_event:
        done = last_finished_event in reviewed
        saved_before = any(r['event'] == last_finished_event and r['model'] in HOME_MODELS
                           and _before(r['created_at'], r['deadline_at']) for r in reports)
        steps.append(dict(title=f'Efterkontrol af GW{last_finished_event}', state='done' if done else 'todo' if saved_before else 'skip',
                          detail=('Gemt' if done else 'Autopiloten laver den ved næste kørsel'
                                  if saved_before else 'Ingen prognose blev gemt før deadline')))
    return steps
