"""Summaries of saved transfer reports, without loading them into the UI.

Mit hold must only show and count runs made with the standard model; the
transfer lab shows every model, labelled. This module is the one place that
reads a saved report's model, first gameweek and deadline.
"""
import json
from pathlib import Path

from fpl_model.forecast_review import STANDARD_MODEL, model_family

MODEL_LABELS = {
    STANDARD_MODEL: 'Standardmodel',
    'component_minutes_v2': 'Minutmodel v2 (første udgave)',
    'component_minutes_v2_1': 'Minutmodel v2.1',
    'component_v3': 'Model v3',
    'component_attacking_odds_v1': 'Odds til angreb og forsvar',
}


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


def saved_reports(root, *, standard_only=False):
    """Newest first. standard_only keeps only standard-model runs (Mit hold)."""
    rows = []
    for path in sorted((Path(root)/'artifacts/transfers').glob('*/report.json'), reverse=True):
        if path.parent.name.startswith('.'):
            continue
        summary = report_summary(path)
        if summary is None or (standard_only and summary['model'] != STANDARD_MODEL):
            continue
        rows.append(summary)
    return rows


def latest_for_deadline(reports, event, deadline_at, model=STANDARD_MODEL):
    """The run that counts for a GW so far: the model's last one before the deadline."""
    rows = [r for r in reports if r['model'] == model and r['event'] == event
            and _before(r['created_at'], deadline_at)]
    return max(rows, key=lambda r: r['created_at']) if rows else None


def same_team(report, profile):
    """Whether a saved report was computed for exactly this team and economy."""
    def key(p):
        return (sorted((r['player_id'], r['selling_price']) for r in p.get('players', [])),
                p.get('bank'), p.get('free_transfers'), p.get('transfers_made'))
    return bool(profile) and key(report.get('profile') or {}) == key(profile)


# Prospective assessment rounds for the candidate model (notes/evaluation_protocol.md).
CANDIDATE_MODEL = 'component_v3'
ASSESSMENT_EVENTS = (17, 18, 19, 20)
ASSESSMENT_WINDOW = f'GW{ASSESSMENT_EVENTS[0]}–{ASSESSMENT_EVENTS[-1]}'


def reviewed_events(root):
    """GWs with a saved post-round review of a standard-model forecast."""
    done = set()
    for path in (Path(root)/'artifacts/forecast_reviews').glob('*/report.json'):
        try:
            review = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if (model_family(review.get('model_version')) or STANDARD_MODEL) != STANDARD_MODEL:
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

    standard, candidate = saved(STANDARD_MODEL), saved(CANDIDATE_MODEL)
    steps = [
        dict(title='Hent nye data', state='done' if data_ready else 'todo',
             detail=f'Hentet {data_at}' if data_ready else 'Brug «Hent seneste data» nedenfor'),
        dict(title='Opdatér dit hold', state='done' if team_ready else 'todo',
             detail=team_detail if team_ready else 'Bekræft bank, gratis transfers og spillere, og gem holdet'),
        dict(title='Gem forslag med standardmodellen', state='done' if standard else 'todo',
             detail=('Gemt · kør gerne igen tæt på deadline' if standard else
                     'Den sidste kørsel før deadline tæller'),
             created_at=standard['created_at'] if standard else None),
    ]
    if event in ASSESSMENT_EVENTS:
        steps.append(dict(title='Gem forsøg med model v3', state='done' if candidate else 'todo',
                          detail=('Gemt' if candidate else 'Analyse og eksperimenter → Transferlaboratorium → Model v3'),
                          created_at=candidate['created_at'] if candidate else None))
    else:
        steps.append(dict(title='Gem forsøg med model v3', state='skip',
                          detail=f'Ikke nødvendig i GW{event} · afprøves i {ASSESSMENT_WINDOW}'))
    if last_finished_event:
        done = last_finished_event in reviewed
        saved_before = any(r['event'] == last_finished_event and r['model'] == STANDARD_MODEL
                           and _before(r['created_at'], r['deadline_at']) for r in reports)
        steps.append(dict(title=f'Efterkontrol af GW{last_finished_event}', state='done' if done else 'todo' if saved_before else 'skip',
                          detail=('Gemt' if done else 'Hent data, og brug Analyse og eksperimenter → Efter runden'
                                  if saved_before else 'Ingen prognose blev gemt før deadline')))
    return steps
