"""Minutes model v2: start, cameo given no start, and minutes given role.

Pre-registered in notes/minutes_v2.md. The constants below are fixed; changing
any of them makes a new candidate that must restart prospective evaluation.
Only minutes change; every other component is baseline v1.
"""
from collections import defaultdict

import numpy as np

from fpl_model.history_coverage import history_window
from fpl_model.label_contracts import utc

# v2.1 = v2 without the return-from-absence rule, which treated fit bench players
# as returning starters (notes/minutes_v2.md, 23 December 2026).
VERSION = 'component_minutes_v2_1'
HALF_LIFE_MATCHES = 5.0
PRIOR_MATCHES = 2.0  # form level: weighted recent matches -> player's season level
SEASON_PRIOR_MATCHES = 1.0  # season level: player's season -> v1 start prior / position rates
FULL_MATCH_MINUTES = 89
EARLY_EXIT_SD = 12.0
FALLBACK_PRIOR = dict(full_match=0.6, early_exit_minutes=70.0)


def _known(rows):
    return all(r.get('starts') in (0, 1) and isinstance(r.get('minutes'), (int, float))
               and 0 <= r['minutes'] <= 90 for r in rows)


def _sorted(rows):
    return sorted(rows, key=lambda r: (utc(r['kickoff_time']), r['fixture_id']))


def position_priors(players, histories, past, config):
    """Pooled, unweighted rates per position from complete earlier histories."""
    by_player = defaultdict(list)
    for r in histories:
        by_player[r['player_id']].append(r)
    pooled = {pos: [] for pos in (1, 2, 3, 4)}
    for p in players:
        own = by_player.get(p['id'], [])
        if own and _known(own) and history_window(own, past, p['team'])['usable']:
            pooled[p['element_type']].extend(own)
    result = {}
    for pos, rows in pooled.items():
        starts = [r for r in rows if r['starts']]
        benched = [r for r in rows if not r['starts']]
        subs = [r for r in benched if r['minutes'] > 0]
        full = [r for r in starts if r['minutes'] >= FULL_MATCH_MINUTES]
        early = [r['minutes'] for r in starts if r['minutes'] < FULL_MATCH_MINUTES]
        result[pos] = dict(
            position=pos, rows=len(rows),
            start=len(starts)/len(rows) if rows else config.prior_start,
            sub_given_no_start=(len(subs)/len(benched) if benched else
                                config.prior_sub/max(1-config.prior_start, 1e-12)),
            full_match=len(full)/len(starts) if starts else FALLBACK_PRIOR['full_match'],
            early_exit_minutes=float(np.mean(early)) if early else FALLBACK_PRIOR['early_exit_minutes'],
            sub_minutes=float(np.mean([r['minutes'] for r in subs])) if subs else config.sub_minutes)
    return result


def apply_minutes_v2(par, history, prior):
    e = par['explanation']
    rows = _sorted(history)
    if len(rows) < 2 or par['history_coverage'] != 'complete_observed_window' or not _known(rows):
        e['role'] = dict(method=VERSION, status='fallback',
                         reason='requires_two_complete_final_rows_with_known_starts')
        return
    w = 2.0**(-np.arange(len(rows)-1, -1, -1)/HALF_LIFE_MATCHES)
    start = np.array([bool(r['starts']) for r in rows], dtype=bool)
    mins = np.array([r['minutes'] for r in rows], dtype=float)
    sub = ~start & (mins > 0)
    full = start & (mins >= FULL_MATCH_MINUTES)
    early = start & ~full
    k, c = PRIOR_MATCHES, SEASON_PRIOR_MATCHES

    def smooth(hits, weights, centre, strength):
        return float((hits+strength*centre)/(weights+strength))

    # Season level: unweighted own season, shrunk like v1 (start) or to position rates.
    season = dict(
        start=smooth(start.sum(), len(rows), e['prior_start'], c),
        sub_given_no_start=smooth(sub.sum(), (~start).sum(), prior['sub_given_no_start'], c),
        full_match=smooth(full.sum(), start.sum(), prior['full_match'], c),
        early_exit_minutes=smooth((mins*early).sum(), early.sum(), prior['early_exit_minutes'], c),
        sub_minutes=smooth((mins*sub).sum(), sub.sum(), prior['sub_minutes'], c))
    # Form level: recency-weighted matches, shrunk to the player's season level.
    p_start = smooth((w*start).sum(), w.sum(), season['start'], k)
    p_sub_ns = smooth((w*sub).sum(), (w*~start).sum(), season['sub_given_no_start'], k)
    p_full = smooth((w*full).sum(), (w*start).sum(), season['full_match'], k)
    early_minutes = smooth((w*mins*early).sum(), (w*early).sum(), season['early_exit_minutes'], k)
    sub_minutes = smooth((w*mins*sub).sum(), (w*sub).sum(), season['sub_minutes'], k)
    p_sub = (1-p_start)*p_sub_ns
    early_minutes = float(np.clip(early_minutes, 1, FULL_MATCH_MINUTES-1))
    sub_minutes = float(np.clip(sub_minutes, 1, 59))
    factor = e['injury_factor']
    par.update(p_start=p_start*factor, p_sub=p_sub*factor,
               start_minutes=p_full*90+(1-p_full)*early_minutes, sub_minutes=sub_minutes,
               full_match_prob=p_full, early_exit_minutes=early_minutes)
    e.update(pre_injury_start=p_start, pre_injury_sub=p_sub)
    e['role'] = dict(method=VERSION, status='estimated', position_prior=prior,
                     half_life_matches=HALF_LIFE_MATCHES, prior_matches=k,
                     season_prior_matches=c, season_level=season,
                     fixture_ids=[r['fixture_id'] for r in rows], weights=w.tolist(),
                     p_start_given_available=p_start, p_sub_given_available=p_sub,
                     p_sub_given_no_start=p_sub_ns, full_match_prob=p_full,
                     early_exit_minutes=early_minutes, sub_minutes=sub_minutes)


def draw_start_minutes(par, rng, draws):
    early = np.clip(np.rint(rng.normal(par['early_exit_minutes'], EARLY_EXIT_SD, draws)),
                    1, FULL_MATCH_MINUTES-1)
    return np.where(rng.random(draws) < par['full_match_prob'], 90, early)
