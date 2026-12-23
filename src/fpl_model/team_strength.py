"""Attack and defence of each club from expected goals, adjusted for opponents.

Goals are noisy after a few matches; expected goals settle sooner. Each club's
rate is measured against the opponents it met, recent matches count more, and
every club is pulled towards average by a few average matches.
"""
import math

HALF_LIFE_MATCHES = 10.
PRIOR_MATCHES = 4.
XG_WEIGHT = .8
ROUNDS = 12


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def fit_strength(histories, past_fixtures):
    """Relative attack and defence (1 = average; higher defence concedes more)."""
    games = [f for f in past_fixtures if f.get('team_h_score') is not None and f.get('team_a_score') is not None]
    played = {f['id'] for f in games}
    expected = {}
    for r in histories:
        value = number(r.get('expected_goals'))
        if value is not None and r['fixture_id'] in played:
            key = r['fixture_id'], r['team_id']
            expected[key] = expected.get(key, 0.)+value
    order = sorted(games, key=lambda f: (f['kickoff_time'], f['id']))
    count, rows = {}, []
    for f in reversed(order):
        for team, opponent, home, goals in ((f['team_h'], f['team_a'], 1, f['team_h_score']),
                                            (f['team_a'], f['team_h'], 0, f['team_a_score'])):
            age = count.get(team, 0)
            count[team] = age+1
            xg = expected.get((f['id'], team))
            value = goals if xg is None else XG_WEIGHT*xg+(1-XG_WEIGHT)*goals
            rows.append((team, opponent, home, value, .5**(age/HALF_LIFE_MATCHES)))
    attack, defence = {t: 1. for t in count}, {t: 1. for t in count}
    level = [1.25, 1.55]  # away, home; also the starting point before any match
    for _ in range(ROUNDS if rows else 0):
        mean = sum(level)/2
        for own, other, side in ((attack, defence, 0), (defence, attack, 1)):
            top, bottom = {t: PRIOR_MATCHES*mean for t in count}, {t: PRIOR_MATCHES*mean for t in count}
            for r in rows:
                team, opponent = r[side], r[1-side]
                top[team] += r[4]*r[3]
                bottom[team] += r[4]*level[r[2]]*other[opponent]
            for t in count:
                own[t] = top[t]/bottom[t]
        for home in (0, 1):
            part = [r for r in rows if r[2] == home]
            level[home] = ((sum(r[4]*r[3] for r in part)+PRIOR_MATCHES*(1.25, 1.55)[home])
                           / (sum(r[4]*attack[r[0]]*defence[r[1]] for r in part)+PRIOR_MATCHES))
    return dict(attack=attack, defence=defence, away_goals=level[0], home_goals=level[1], matches=len(games))


def fixture_means(strength, fixture):
    """Expected goals for both sides, and how the opponent and venue change a player's own rate.

    A player's xG rate already contains his club's attack, so only the
    opponent's defence and the venue scale it.
    """
    a, d = strength['attack'], strength['defence']
    home, away = fixture['team_h'], fixture['team_a']
    mean = (strength['home_goals']+strength['away_goals'])/2
    clip = lambda v: min(max(v, .15), 4.5)
    goals = (clip(strength['home_goals']*a.get(home, 1.)*d.get(away, 1.)),
             clip(strength['away_goals']*a.get(away, 1.)*d.get(home, 1.)))
    player = (strength['home_goals']/mean*d.get(away, 1.), strength['away_goals']/mean*d.get(home, 1.))
    context = tuple(dict(team_attack=a.get(t, 1.), opponent_defence=d.get(o, 1.), venue_goal_base=strength[k])
                    for t, o, k in ((home, away, 'home_goals'), (away, home, 'away_goals')))
    return goals, player, context
