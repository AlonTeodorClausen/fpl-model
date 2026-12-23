"""Playing time v3: start chances learned from finished seasons.

Three small logistic models (start, appearance given no start, full match given
start), one set per number of rounds ahead. Coefficients are trained by
scripts/train_minutes_v3.py on 2023-24 and 2024-25 only and stored beside this
file, so a forecast never trains anything. Minutes given role come from v2.1.
"""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

from fpl_model.minutes_v2 import _sorted, apply_minutes_v2

VERSION = 'component_v3'
MAX_AHEAD = 3
NAMES = ('konstant', 'startede 1', 'startede 2', 'startede 3', 'starter, halvering 2', 'starter, halvering 5',
         'starter, sæson', 'minutter 1', 'minutter, halvering 2', 'spillede, halvering 2', 'spillede, halvering 5',
         'kampe misset i træk', 'mindst to misset', 'målmand', 'forsvarer', 'angriber')


def features(rows, position):
    """Only earlier matches, newest first; a missing lag uses the player's own mean."""
    start = np.array([r['starts'] for r in rows][::-1], float)
    minutes = np.array([r['minutes'] for r in rows][::-1], float)/90
    played = (minutes > 0).astype(float)
    n = len(rows)
    lag = lambda x, k: x[k] if n > k else x.mean()

    def recent(x, half_life):
        w = .5**(np.arange(n)/half_life)
        return (x*w).sum()/w.sum()

    missed = next((k for k, p in enumerate(played) if p), n)
    return np.array([1., lag(start, 0), lag(start, 1), lag(start, 2), recent(start, 2), recent(start, 5),
                     (start.sum()+.45)/(n+1), lag(minutes, 0), recent(minutes, 2), recent(played, 2), recent(played, 5),
                     min(missed, 6)/6, float(missed >= 2), position == 1, position == 2, position == 4], float)


@lru_cache(maxsize=1)
def coefficients():
    return json.loads(Path(__file__).with_name('minutes_v3.json').read_text())


def _chance(name, ahead, x):
    return float(1/(1+np.exp(-x@np.array(coefficients()['models'][name][ahead]))))


def apply_minutes_v3(par, history, prior, *, ahead):
    """v2.1 first; replace its three probabilities unless its data rules made it fall back."""
    apply_minutes_v2(par, history, prior)
    e = par['explanation']
    if e['role']['status'] != 'estimated':
        e['role']['method'] = VERSION
        return
    ahead = min(max(ahead, 0), MAX_AHEAD)
    x = features(_sorted(history), prior['position'])
    p_start = _chance('start', ahead, x)
    p_sub_ns = _chance('sub_given_no_start', ahead, x)
    p_full = _chance('full_given_start', ahead, x)
    p_sub, factor = (1-p_start)*p_sub_ns, e['injury_factor']
    par.update(p_start=p_start*factor, p_sub=p_sub*factor, full_match_prob=p_full,
               start_minutes=p_full*90+(1-p_full)*par['early_exit_minutes'])
    e.update(pre_injury_start=p_start, pre_injury_sub=p_sub)
    e['role'].update(method=VERSION, rounds_ahead=ahead, p_start_given_available=p_start,
                     p_sub_given_available=p_sub, p_sub_given_no_start=p_sub_ns, full_match_prob=p_full,
                     features=dict(zip(NAMES, x.tolist())))
