"""The whole point distribution of one player in one match, calculated instead of drawn.

A simulation of 3,000 matches gives a slightly different answer every time.
Here every combination of playing time, goals, assists, clean sheet, goals
conceded, saves, cards, defensive points and bonus is added up directly, so
the answer carries no sampling noise. Within a match the parts depend on each
other: bonus follows the goals, assists and clean sheet of that outcome.
"""
import numpy as np
from scipy.special import gammaln
from scipy.stats import norm

LOWEST, HIGHEST = -8, 42
VALUES = np.arange(LOWEST, HIGHEST+1)
SIZE = 96  # room for every sum before the ends are cut off
START = 12  # index of 0 points while adding up
GOAL = {1: 10, 2: 6, 3: 5, 4: 4}
CLEAN = {1: 4, 2: 4, 3: 1, 4: 0}
MAX_GOALS, MAX_ASSISTS, MAX_CONCEDED, MAX_SAVES = 4, 3, 7, 14
SUB_MINUTES, START_MINUTES = (9, 22, 38), (50, 66, 76, 85, 90)
MINUTES = np.array(SUB_MINUTES+START_MINUTES)
SPREAD_SUB, SPREAD_START = 9., 12.


def poisson(mean, most):
    """Chances of 0..most; everything above is counted as `most`."""
    k, mean = np.arange(most+1), np.maximum(np.asarray(mean, float), 1e-12)[:, None]
    p = np.exp(k*np.log(mean)-mean-gammaln(k+1))
    p[:, -1] = np.maximum(0, 1-p[:, :-1].sum(axis=1))
    return p


def playing_time(q):
    """Chance of each typical number of minutes in MINUTES; the rest is not playing."""
    def parts(edges, mean, spread):
        c = norm.cdf((np.array(edges)[None, :]-mean[:, None])/spread)
        c[:, 0], c[:, -1] = 0, 1
        return np.diff(c, axis=1)
    sub = parts((0, 15.5, 30.5, 59.5), q['sub_minutes'], SPREAD_SUB)*q['p_sub'][:, None]
    early = parts((0, 59.5, 70.5, 80.5, 88.5), q['early_exit_minutes'], SPREAD_START)*(q['p_start']*(1-q['p_full']))[:, None]
    return np.column_stack([sub, early, q['p_start']*q['p_full']])


def _spread(n, *parts):
    """A small distribution as a transform: pairs of (points, chance)."""
    out = np.zeros((n, SIZE))
    for points, chance in parts:
        out[:, points % SIZE] += chance
    return np.fft.rfft(out, axis=1)


def point_distribution(position, q, bonus, *, defensive=None):
    """Chances of LOWEST..HIGHEST given that the player plays, plus expected points per rule.

    `q` holds one array per input: chances of playing, goals and assists per 90
    minutes, goals the opponent is expected to score and rates for the rest.
    `bonus(goals, assists, clean, long, index)` gives the chances of 0-3 bonus.
    `defensive[index, minutes class]` is the chance of the two defensive points.
    """
    n = len(position)
    time = playing_time(q)
    playing = time.sum(axis=1)
    result = np.zeros((n, len(VALUES)))
    parts = {k: np.zeros(n) for k in ('appearance', 'goals', 'assists', 'clean_sheets', 'saves', 'bonus', 'yellow_cards',
                                      'red_cards', 'goals_conceded', 'own_goals', 'penalties_missed', 'penalties_saved',
                                      'defensive_contribution')}
    for pos in (1, 2, 3, 4):
        ix = np.flatnonzero((position == pos) & (playing > 0))
        if not len(ix):
            continue
        z, total, m90 = {k: v[ix] for k, v in q.items()}, 0, len(ix)
        known = {}
        for c, minutes in enumerate(MINUTES):
            w, m, long, sub = time[ix, c], minutes/90, minutes >= 60, c < len(SUB_MINUTES)
            base = 2 if long else 1
            yellow, red = np.minimum(z['yellow_cards']*m, .9), np.minimum(z['red_cards']*m, .5)
            minus = np.minimum((z['own_goals']+z['penalties_missed'])*m, .5)
            both = _spread(m90, (base, 1-yellow-red), (base-1, yellow), (base-3, red))*_spread(m90, (0, 1-minus), (-2, minus))
            if pos == 1:
                saves = poisson(z['saves']*m, MAX_SAVES)
                groups = [(t, saves[:, 3*t:3*t+3].sum(axis=1)) for t in range(MAX_SAVES//3+1)]
                penalty = np.minimum(z['penalties_saved']*m, .5)
                both = both*_spread(m90, *groups)*_spread(m90, (0, 1-penalty), (5, penalty))
                parts['saves'][ix] += w*sum(t*p for t, p in groups)
                parts['penalties_saved'][ix] += w*5*penalty
            elif defensive is not None:
                hit = defensive[ix, c]
                both = both*_spread(m90, (0, 1-hit), (2, hit))
                parts['defensive_contribution'][ix] += w*2*hit
            conceded = poisson(z['opponent_goals']*m, MAX_CONCEDED)
            clean = conceded[:, 0]
            goals = poisson(z['goals']*m*(z['sub_goals'] if sub else 1.), MAX_GOALS)
            assists = poisson(z['assists']*m*(z['sub_assists'] if sub else 1.), MAX_ASSISTS)
            with_clean, without = np.zeros((m90, SIZE)), np.zeros((m90, SIZE))
            for g in range(MAX_GOALS+1):
                for a in range(MAX_ASSISTS+1):
                    chance, at = goals[:, g]*assists[:, a], g*GOAL[pos]+3*a
                    for flag, out, share in ((1, with_clean, clean), (0, without, 1-clean)):
                        key = g, a, flag, bool(long)
                        if key not in known:
                            known[key] = bonus(g, a, flag, bool(long), ix)
                        extra = (chance*share)[:, None]*known[key]
                        out[:, at:at+4] += extra
                        parts['bonus'][ix] += w*(extra@np.arange(4))
            clean_points = CLEAN[pos] if long else 0
            total = total+both*w[:, None]*(np.fft.rfft(with_clean, axis=1)*_spread(m90, (clean_points, np.ones(m90))))
            lost = np.fft.rfft(without, axis=1)
            if pos <= 2:
                share = conceded/np.maximum(1-clean, 1e-12)[:, None]
                lost = lost*_spread(m90, *((-(j//2), share[:, j]) for j in range(1, MAX_CONCEDED+1)))
                parts['goals_conceded'][ix] -= w*sum((j//2)*conceded[:, j] for j in range(1, MAX_CONCEDED+1))
            total = total+both*w[:, None]*lost
            parts['appearance'][ix] += w*base
            parts['clean_sheets'][ix] += w*clean*clean_points
            parts['goals'][ix] += w*(goals@np.arange(MAX_GOALS+1))*GOAL[pos]
            parts['assists'][ix] += w*(assists@np.arange(MAX_ASSISTS+1))*3
            parts['yellow_cards'][ix] -= w*yellow
            parts['red_cards'][ix] -= w*red*3
            lost_share = minus/np.maximum((z['own_goals']+z['penalties_missed'])*m, 1e-12)*m*2
            parts['own_goals'][ix] -= w*z['own_goals']*lost_share
            parts['penalties_missed'][ix] -= w*z['penalties_missed']*lost_share
        summed = np.fft.irfft(total*np.fft.rfft(np.eye(SIZE)[START])[None, :], SIZE, axis=1)
        kept = np.maximum(summed[:, START+LOWEST:START+HIGHEST+1], 0)
        result[ix] = kept/kept.sum(axis=1, keepdims=True)
    return result, time, parts


def quantiles(distribution, share):
    """The value below which each share of the outcomes lies."""
    at = np.searchsorted(distribution.cumsum()*(1-1e-12), share, side='left')
    return VALUES[np.minimum(at, len(VALUES)-1)]
