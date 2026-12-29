"""The weekly routine without a person pressing buttons.

One run: refresh official data, rebuild the team from public history, review
finished rounds, save one forecast per model for the next deadline and write a
short briefing. It never logs in to FPL and never changes the FPL team.

Safe to start often: `due` answers from local files whether anything needs
doing, so an unnecessary start makes no network request. Betting odds are fetched
with the user's own key, once per run in the last 36 hours before a deadline.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path

from fpl_model.chip_planner import chip_lines, plan_chips
from fpl_model.chips import LABELS, REBUILDS
from fpl_model.forecast_review import (STANDARD_MODEL, event_readiness, read_official_context,
                                       review_forecast)
from fpl_model.label_contracts import utc
from fpl_model.models.baseline import BaselineConfig
from fpl_model.model_evolution import model_v3, model_v4, model_v5, model_v6
from fpl_model.my_team import load_profile, save_profile, validate_profile
from fpl_model.prototype_data import snapshot_paths
from fpl_model.quick_refresh import (load_current_inputs, refresh_official_data,
                                     select_history_snapshot)
from fpl_model.readiness import assess_deadline_readiness
from fpl_model.market_blend import latest_market
from fpl_model.preferences import use_odds
from fpl_model.saved_reports import (ADVICE_MODEL, CANDIDATE_MODEL, CANDIDATE_ODDS_MODEL, GAIN_KEPT, NEWEST_MODEL, NEWEST_ODDS_MODEL, ODDS_MODEL,
                                     PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL, TRIAL_MODELS, counting_reports, model_label)
from fpl_model.sequence_planner import compare_sequences
from fpl_model.team_changes import at_current_prices
from fpl_model.team_import import capture_team, make_draft
from fpl_model.transfer_planner import forecast_bundle, save_report

SEASON = '2026-2027'
# Fixed settings, recorded in notes/evaluation_protocol.md.
HORIZON, DRAWS, SEED, MAX_PER_GW, MAX_TOTAL = 4, 3000, 42, 2, 4
# Per plan. Nobody waits for this run, and a slower machine must find the same plans.
SEARCH_SECONDS = 300
# One run at the first start after each of these times before a deadline. Starts may come
# late or often (notes/cloud_autopilot.md), and each run costs about 22 odds credits.
MARKS = tuple(timedelta(hours=h) for h in (36, 18, 5))
FORECAST_WINDOW = MARKS[0]
RETRY_AFTER = timedelta(hours=2)       # when a run near a deadline could not give advice
CHECK_RESULTS_EVERY = timedelta(hours=20)


def _now():
    return datetime.now(timezone.utc)


def _read(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def _write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(path.name+'.tmp')
    staged.write_text(text)
    os.replace(staged, path)


@contextmanager
def single_run(root, now):
    """Two overlapping starts must not both write forecasts."""
    lock = Path(root)/'artifacts/autopilot/lock'
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and now.timestamp()-lock.stat().st_mtime > 2*3600:
        lock.unlink()  # left behind by an interrupted run
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError('Autopiloten kører allerede.') from None
    os.close(handle)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def due(state, now):
    """Reason to run now, or None. Uses only the previous run's saved state."""
    if not state.get('deadlines'):
        return 'første kørsel'
    last = utc(state['finished_at'])
    upcoming = [utc(d) for d in state['deadlines'].values() if utc(d) > now]
    if not upcoming:
        return 'ingen kendt kommende deadline'
    deadline = min(upcoming)
    if any(last < deadline-mark <= now for mark in MARKS):
        return 'deadline nærmer sig'
    if deadline-now <= FORECAST_WINDOW and state.get('status') == 'problem' and now-last >= RETRY_AFTER:
        return 'sidste forsøg gav intet råd'
    if any(last < utc(d) <= now for d in state['deadlines'].values()):
        return 'en deadline er passeret siden sidst'
    if state.get('awaiting_results') and now-last >= CHECK_RESULTS_EVERY:
        return 'afventer resultater'
    return None


# The advice first; the earlier models are saved too, as the protocol's references.
MODELS = ((ADVICE_MODEL, model_v4), (PREVIOUS_MODEL, model_v3), (STANDARD_MODEL, lambda: None),
          (CANDIDATE_MODEL, model_v5), (NEWEST_MODEL, model_v6))
WITH_ODDS = ((NEWEST_ODDS_MODEL, model_v6), (CANDIDATE_ODDS_MODEL, model_v5), (PREVIOUS_ODDS_MODEL, model_v3), (ODDS_MODEL, model_v4))


def fetch_fresh_odds(root):
    """One request with the user's own key. Odds are optional, so this never stops a run."""
    from fpl_model.data_sources.the_odds_api import fetch_odds, local_key
    from fpl_model.io import SnapshotStateError, SnapshotWriter
    try:
        key = local_key(Path(root)/'.env')
    except ValueError:
        return 'ingen nøgle til odds'
    try:
        writer = SnapshotWriter(Path(root)/'data/raw')
        result = fetch_odds(writer, api_key=key)
        try:
            writer.finalize()
        except SnapshotStateError:
            pass  # kept unfinished; it is never read as odds
        return 'hentet' if result.status == 'success' else 'odds kunne ikke hentes'
    except Exception as exc:  # the message may hold the request address, so only its type is used
        return f'odds kunne ikke hentes ({type(exc).__name__})'


def save_player_odds(root, data, event):
    """Collect goalscorer and assist odds for a later test (notes/scorer_odds.md). The advice never reads them."""
    from fpl_model.data_sources.the_odds_api import fetch_player_odds, local_key
    from fpl_model.defensive_odds import match_fixture
    from fpl_model.io import SnapshotStateError, SnapshotWriter
    coming = {f['id'] for f in data['fixtures'] if f.get('event') == event}
    try:
        key = local_key(Path(root)/'.env')
    except ValueError:
        return 'ingen nøgle til odds'
    try:
        writer = SnapshotWriter(Path(root)/'data/raw')
        result = fetch_player_odds(writer, api_key=key, wanted=lambda row: match_fixture(
            row, data['teams'], data['fixtures'], api=True).get('fixture_id') in coming)
        try:
            writer.finalize()
        except SnapshotStateError:
            pass  # kept unfinished; it is never read as odds
        stopped = {'success': '', 'quota_kept': ', stoppet for at spare opslag'}.get(result['status'], ', stoppet af en fejl')
        return f"{result['matches']} kampe gemt{stopped}, {result['remaining']} opslag tilbage"
    except Exception as exc:  # the message may hold the request address, so only its type is used
        return f'kunne ikke hentes ({type(exc).__name__})'


def saved_entry_id(root):
    """The FPL team ID of the team saved in the app, or None."""
    try:
        profile = json.loads((Path(root)/'data/processed/my_team.json').read_text())
        return profile['import_provenance']['entry_id']
    except (OSError, ValueError, KeyError):
        return None


def current_team(root, data, entry_id, now):
    """A team the user confirmed for this GW wins; otherwise rebuild it from public history."""
    path = Path(root)/'data/processed/my_team.json'
    saved = load_profile(path) if path.exists() else None
    imported = capture_team(entry_id, Path(root)/'data/raw', with_economy=True)
    provenance = (saved or {}).get('import_provenance') or {}
    if saved and provenance.get('event') == imported['event'] and not saved.get('price_estimate_ids'):
        saved = at_current_prices(saved, data['players'])  # a price may have fallen since it was saved
        try:
            validate_profile(saved, data['players'], season=data['season'])
            return saved, 'gemt hold'
        except ValueError:
            pass  # rebuild below
    if not imported.get('economy'):
        raise ValueError('Holdets bank og transfers kunne ikke beregnes sikkert: '
                         + imported.get('economy_error', 'ukendt årsag'))
    draft = make_draft(imported, data)
    validate_profile(draft, data['players'], season=data['season'])
    if saved:
        _write(path.with_name('my_team.previous.json'), path.read_text())
    save_profile(draft, path)
    return draft, 'beregnet fra offentlig historik'


def count_played(data):
    """Let matches that are over count, although FPL has not confirmed their bonus points yet.

    In a busy week that can take until the next deadline. Only the forecast uses this;
    a review still waits for the final numbers. Returns how many matches it was.
    """
    waiting = {f['id'] for f in data['fixtures'] if f.get('finished_provisional') and not f.get('finished')}
    data['fixtures'] = [dict(f, finished=True) if f['id'] in waiting else f for f in data['fixtures']]
    return len(waiting)


def unreviewed(root):
    """The runs that count, per GW and model, and have no scored review yet."""
    scored = {}
    for path in (Path(root)/'artifacts/forecast_reviews').glob('*/report.json'):
        review = _read(path)
        for event, result in (review.get('events') or {}).items():
            if ((result or {}).get('model') or {}).get('n'):
                scored.setdefault(review.get('forecast_sha256'), set()).add(int(event))
    from fpl_model.prediction_evaluation import _sha
    return [row for row in counting_reports(root) if row['event'] not in scored.get(_sha(row['path']), set())]


def pending_reviews(root, context):
    """Unreviewed runs for the rounds that are finished."""
    return [row for row in unreviewed(root)
            if event_readiness(context, row['event'])['status'] == 'context_final_labels_still_required']


def review_summary(result, event, model):
    """The few numbers the briefing and the protocol log need."""
    scored = result['events'].get(str(event), result['events'].get(event))
    own, reference = scored['model'], scored['reference']
    if not own['n']:
        raise ValueError('ingen endelige spillertal endnu')
    plan = next((w for w in result['team_comparison']['per_gw'] if int(w['event']) == event), {})
    regular = own['by_history_group']['regular']
    return dict(event=event, model=model, point_crps=own['points']['crps'], point_mae=own['points']['mae'],
                reference_point_mae=reference['points']['mae'], regular_minute_mae=regular['minutes']['mae'],
                reference_regular_minute_mae=reference['by_history_group']['regular']['minutes']['mae'],
                suggested=plan.get('suggested_net_points'), hold=plan.get('hold_net_points'),
                predicted_gain=plan.get('predicted_gain'))


def advice(report):
    """The recommended plan for the next deadline, from the saved report alone."""
    plan = next(p for p in report['packages'] if p['plan_id'] == report['recommendation']['plan_id'])
    step, week = plan['steps'][0], plan['per_gw'][0]
    event = step['event']
    rows = report['players_by_event']
    names = {r['player_id']: r['name'] for r in rows.get(event, rows.get(str(event)))}
    lineup = plan['lineups'].get(event, plan['lineups'].get(str(event)))
    searched = (all((p.get('solver') or {}).get('status', 'optimal') == 'optimal' for p in report['packages'])
                and not any('tidsgrænse' in u['reason'] for u in report.get('unavailable_packages') or []))
    return dict(event=event, searched=searched, model=report['forecast']['model_version'].split('__')[0],
                # A free hit or wildcard is a new squad, not a list of transfers.
                sell=[] if step.get('chip') in REBUILDS else [names[i] for i in step['out']],
                buy=[] if step.get('chip') in REBUILDS else [names[i] for i in step['in']],
                chip=step.get('chip'), chip_advice=report.get('chip_advice'),
                gain_next=week['gain_mean'], p_beat=week['p_beat_hold'],
                gain_p10=week['gain_p10'], gain_p90=week['gain_p90'],
                gain_horizon=plan['total_gain'], horizon=[s['event'] for s in plan['steps']],
                bank_after=step['bank_after'], free_transfers_left=step['remaining'],
                captain=names[lineup['captain']], vice_captain=names[lineup['vice_captain']],
                starters=[names[i] for i in lineup['starters']], bench=[names[i] for i in lineup['bench']],
                expected_points=week['mean'])


def run(root, *, entry_id, now=None, force=False, log=print, request_interval=.5):
    """Run what is due. Returns the state that was written, with status and briefing."""
    root, now = Path(root), now or _now()
    folder = root/'artifacts/autopilot'
    state = _read(folder/'state.json')
    reason = 'startet manuelt' if force else due(state, now)
    if reason is None:
        return dict(state, status='idle')
    with single_run(root, now):
        log(f'Autopilot: {reason}')
        raw = root/'data/raw'
        refreshed = refresh_official_data(raw, season=SEASON, known_paths=snapshot_paths(raw),
                                          request_interval=request_interval)
        context_path = refreshed['selected_snapshot']
        history_path = select_history_snapshot(snapshot_paths(raw), context_path, season=SEASON)
        if history_path is None:
            raise ValueError('Ingen komplet spillerhistorik.')
        data = load_current_inputs(context_path, history_path, season=SEASON, include_season_history=True)
        log(f'Data klar ({refreshed["status"]})')

        context, reviews = read_official_context(context_path), []
        source = {k: data['input_sources']['history'][k] for k in ('snapshot_id', 'snapshot_path', 'manifest_sha256')}
        source['as_of_at'] = data['input_sources']['history']['available_at']
        for row in pending_reviews(root, context):
            try:
                _, result = review_forecast(row['path'], data['histories'], root/'artifacts/forecast_reviews',
                                            season=SEASON, context=context, outcome_source=source)
                reviews.append(review_summary(result, row['event'], row['model']))
                log(f'Efterkontrolleret GW{row["event"]} · {model_label(row["model"])}')
            except Exception as exc:  # looking back must never cost the user the advice; it is tried again next time
                log(f'GW{row["event"]} · {model_label(row["model"])} kunne ikke gøres op: {type(exc).__name__}: {exc}')

        checked, unconfirmed = _now(), count_played(data)
        readiness = assess_deadline_readiness(data, checked)
        deadlines = {e['id']: e['deadline_time'] for e in data['events']}
        upcoming = sorted(i for i, d in deadlines.items() if utc(d) > checked)
        profile, team_source = current_team(root, data, entry_id, checked)
        forecasts, problem, odds = [], None, None
        if not upcoming:
            problem = 'Ingen kommende deadline.'
        elif readiness['new_forecast_status'] != 'ready':
            problem = 'Data er ikke komplette: '+', '.join(readiness['reasons'])
        else:
            events = upcoming[:HORIZON]
            if utc(deadlines[events[0]])-checked <= FORECAST_WINDOW:
                log(f'Odds: {fetch_fresh_odds(root)}')
                log(f'Målscorer-odds: {save_player_odds(root, data, events[0])}')
            market = latest_market(raw, data, events[0], _now())
            matches = sum(f.get('event') == events[0] for f in data['fixtures'])
            odds = dict(matches=matches, used=len(market['goals']) if market else 0,
                        available_at=market['available_at'] if market else None)
            other = None
            # The references first, so the advice can say whether v3 agrees on the chips.
            for family, evolution in (*reversed(MODELS), *(WITH_ODDS if market else ())):
                try:
                    bundle = forecast_bundle(data, events, BaselineConfig(), origin_at=_now().isoformat(),
                                             cache_root=root/'artifacts/transfer_forecasts', draws=DRAWS, seed=SEED,
                                             availability_policy='short_doubt_next_gw', evolution=evolution(),
                                             market=market if family in dict(WITH_ODDS) else None)
                    advises = family in (ADVICE_MODEL, ODDS_MODEL)
                    # Only the advice plans chips; v3 is asked too, for a second opinion.
                    chips = (plan_chips(bundle, profile, max_per_gw=MAX_PER_GW, max_total=MAX_TOTAL, time_limit=SEARCH_SECONDS)
                             if advises or family == PREVIOUS_MODEL else None)
                    report = compare_sequences(bundle, profile, max_per_gw=MAX_PER_GW, max_total=MAX_TOTAL, time_limit=SEARCH_SECONDS,
                                               chip_plan={int(e): c for e, c in chips['chosen']['chips'].items()} if chips and advises else {})
                    if chips:
                        report['chip_advice'] = dict(chips, other=other) if advises else chips
                        if not advises:
                            other = dict(model=family, chips=chips['chips'])
                    report['input_readiness'] = dict(readiness, explicitly_accepted=False)
                    path = save_report(report, root/'artifacts/transfers')
                    forecasts.insert(0, dict(advice(report), report=str(path)))
                    log(f'Gemt GW{events[0]} · {model_label(family)}')
                except Exception as exc:  # a model on trial must never cost the user the advice
                    if family not in TRIAL_MODELS:
                        raise
                    log(f'{model_label(family)} blev sprunget over: {type(exc).__name__}: {exc}')

        prefers_odds = use_odds(root)
        first = ODDS_MODEL if prefers_odds and odds and odds['used'] else ADVICE_MODEL
        forecasts.sort(key=lambda f: f['model'] != first)  # what the user has chosen leads the briefing
        pool = {p['id']: p for p in data['players']}
        squad = [pool[p['player_id']] for p in profile['players']]
        doubts = [dict(name=p['web_name'], news=p.get('news') or '', chance=p.get('chance_of_playing_next_round'))
                  for p in squad if p.get('status') != 'a' or p.get('chance_of_playing_next_round') not in (None, 100)]
        state = dict(status='problem' if problem else 'ready', reason=reason, problem=problem,
                     finished_at=_now().isoformat(), data_at=data['as_of_at'],
                     next_event=upcoming[0] if upcoming else None,
                     deadlines={str(i): d for i, d in deadlines.items()},
                     # Forecasts whose round is not final yet still need a later start.
                     awaiting_results=any(utc(d) <= checked and not next(e for e in data['events'] if e['id'] == i).get('data_checked')
                                          for i, d in deadlines.items()),
                     unconfirmed_matches=unconfirmed,
                     team=dict(source=team_source, bank=profile['bank'], free_transfers=profile['free_transfers'],
                               transfers_made=profile['transfers_made'], doubts=doubts,
                               chips=_remaining_chips(profile, upcoming[0] if upcoming else 38)),
                     forecasts=forecasts, reviews=reviews, odds=dict(odds, chosen=prefers_odds) if odds else None)
        state['briefing'] = briefing(state)
        _write(folder/'state.json', json.dumps(state, ensure_ascii=False, indent=2)+'\n')
        _write(folder/'briefing.md', state['briefing'])
        return state


def _remaining_chips(profile, event):
    half, last = ('first', 19) if event <= 19 else ('second', 38)
    rows = ((profile.get('chip_inventory') or {}).get('halves') or {}).get(half) or {}
    return dict(last_event=last, names=[LABELS[n] for n, r in rows.items() if r['status'] == 'available'])


def _da(value, places=1, sign=False):
    return (f'{value:+.{places}f}' if sign else f'{value:.{places}f}').replace('-', '−').replace('.', ',')


def danish_time(value):
    from fpl_model.ui.presentation import friendly_time
    return friendly_time(value)


def briefing(state):
    """Plain Danish, readable on a phone; every number comes from the saved run."""
    lines = []
    if state['problem']:
        lines += ['# FPL: ingen ny anbefaling', '', state['problem'], '']
    if state['forecasts']:
        main = state['forecasts'][0]
        move = (f"Sælg {', '.join(main['sell'])} · køb {', '.join(main['buy'])}" if main['buy']
                else '' if main.get('chip') in REBUILDS else 'Ingen transfer: behold holdet')
        move = ' · '.join(part for part in (move, f"brug {LABELS[main['chip']]}" if main.get('chip') else '') if part)
        deadline = danish_time(state['deadlines'][str(main['event'])])
        lines += [f"# GW{main['event']}: {move}", '', f'Deadline {deadline}.', '']
        if main['buy'] or main.get('chip'):
            span = f"GW{main['horizon'][0]}–{main['horizon'][-1]}"
            lines += [f"- Forventet gevinst: **{_da(main['gain_next'], sign=True)} point** i GW{main['event']}, "
                      f"{_da(main['gain_horizon'], sign=True)} over {span}",
                      f"- Bedre end at beholde i {main['p_beat']*100:.0f} % af scenarierne "
                      f"(typisk {_da(main['gain_p10'], 0, True)} til {_da(main['gain_p90'], 0, True)} point)",
                      f"- Bank bagefter: £{_da(main['bank_after']/10)}m · {main['free_transfers_left']} gratis tilbage"]
            # Tested for transfers alone, so not claimed for a plan with chips.
            if not ((main.get('chip_advice') or {}).get('chosen') or {}).get('chips'):
                lines.append(f"- I testen holdt cirka {GAIN_KEPT[main['model']]*100:.0f} % af den lovede gevinst")
        lines += [f"- Anfører: **{main['captain']}** (vice: {main['vice_captain']})",
                  f"- Bænk: {', '.join(main['bench'])}"]
        if not main.get('searched', True):
            lines.append('- Søgningen nåede ikke alle planer, så der kan findes en bedre. Tjek på siden Justér')
        if state.get('unconfirmed_matches'):
            lines.append('- FPL har ikke bekræftet bonuspoint fra sidste runde endnu, så de tal er foreløbige')
        odds = state.get('odds') or {}
        if main['model'] == ODDS_MODEL and odds['used'] < odds['matches']:
            lines.append(f"- Odds dækker {odds['used']} af {odds['matches']} kampe; resten regnes uden")
        elif odds.get('chosen') and not odds['used']:
            lines.append('- Der var ingen friske odds, så rådet er regnet uden')
        trial = CANDIDATE_ODDS_MODEL if main['model'] == ODDS_MODEL else CANDIDATE_MODEL
        for other in state['forecasts'][1:]:
            if other['model'] in TRIAL_MODELS and other['model'] != trial:
                continue  # one line about the models on trial is enough
            same = other['sell'] == main['sell'] and other['buy'] == main['buy'] and other['captain'] == main['captain']
            view = (('er enig om transfer og anfører' if main.get('chip') else 'er enig') if same else
                    (f"sælger {', '.join(other['sell'])} og køber {', '.join(other['buy'])}" if other['buy'] else 'beholder holdet')
                    + f", anfører {other['captain']}")
            lines.append(f"- {model_label(other['model'])} ({'på prøve' if other['model'] == trial else 'sammenligning'}) {view}")
        lines.append('')
    team = state['team']
    if team['doubts']:
        lines += ['**Hold øje med:** '+'; '.join(
            d['name']+(f" ({d['news']})" if d['news'] else '') for d in team['doubts']), '']
    chips = chip_lines(state['forecasts'][0].get('chip_advice'), state['forecasts'][0]['event']) if state['forecasts'] else []
    if chips:
        lines += ['**Chips**', '', *('- '+line for line in chips), '']
    elif team['chips']['names'] and state['next_event']:
        left = team['chips']['last_event']-state['next_event']+1
        if left <= 5:
            lines += [f"**Chips, der udløber:** {', '.join(team['chips']['names'])} skal bruges senest i "
                      f"GW{team['chips']['last_event']} ({left} runde{'r' if left != 1 else ''} tilbage).", '']
    # One line per round: the advice then given, which was an earlier model before GW17.
    seen = {(r['event'], r['model']) for r in state['reviews']}
    order = [ODDS_MODEL] if (state.get('odds') or {}).get('chosen') else []
    advised = {e: next((m for m in (*order, ADVICE_MODEL, PREVIOUS_MODEL) if (e, m) in seen), STANDARD_MODEL) for e, _ in seen}
    for r in state['reviews']:
        if r['suggested'] is not None and r['model'] == advised.get(r['event']):
            lines += [f"**GW{r['event']} bagefter:** forslaget gav {r['suggested']:.0f} point mod {r['hold']:.0f} "
                      f"ved at beholde (forventet {_da(r['predicted_gain'], sign=True)}).", '']
    lines.append(f"_Holdet er {team['source']}: bank £{_da(team['bank']/10)}m, {team['free_transfers']} gratis. "
                 'Transfers, du har lavet siden sidste deadline, er ikke med. Små gevinster kan være støj._')
    return '\n'.join(lines)+'\n'
