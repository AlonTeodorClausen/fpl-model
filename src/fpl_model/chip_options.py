"""Good rounds for each chip in the rest of the season: possibilities, never one certain round.

FPL's fixture list has one match per club until cup ties move some of them. CUPS says where that is
expected, and as soon as the fixture list itself shows it, the list decides.
Rules, sources and the test behind them: notes/chip_options.md.
"""
from collections import Counter

from fpl_model.chips import CHIPS, normalize_chip_inventory

FIRST, LAST = 20, 38
SURE = {'planned': 'Planlagt', 'confirmed': 'Bekræftet', 'likely': 'Meget sandsynligt', 'maybe': 'Muligt', 'model': 'Fra modellen'}
# size: clubs expected to be without a match, or to have two. Last season's cup rounds gave 4 to 6 clubs.
CUPS = dict(season='2026-2027', checked='2026-12-28', rounds=(
    dict(events=(30,), kind='blank', size=4, sure='likely', why='Ligacupfinalen. 4 klubber mangler kamp.',
         clubs=('EVE', 'TOT', 'MCI', 'MUN', 'FUL', 'LIV', 'IPS', 'CRY')),
    dict(events=(33,), kind='blank', size=6, sure='likely', why='FA Cup-semifinaler. Op til 8 klubber mangler kamp.'),
    dict(events=(32,), kind='double', size=4, sure='maybe', why='Udsatte kampe kan blive lagt her, så nogle klubber spiller to gange.'),
    dict(events=(35, 36), kind='double', size=2, sure='maybe', why='En af dem kan få udsatte kampe, så nogle klubber spiller to gange.')))
# Points in three past seasons.
TESTED = {'wildcard': '+12 point over 8 runder lige før en dobbeltrunde, −2 i andre runder. Tallet er meget usikkert.',
          'free_hit': '15 point i snit, når klubber manglede kamp. 8 i en almindelig runde.',
          'triple_captain': '8 point i snit i dobbeltrunder. 6 i en almindelig runde.',
          'bench_boost': '9 point i snit i dobbeltrunder, 7 i en almindelig runde og kun 3, når klubber manglede kamp.'}


def name_of(events):
    return f'GW{events[0]}' if len(events) == 1 else f'GW{events[0]}\u2060–\u2060{events[-1]}'  # never split over two lines


def _clubs(count):
    return f"{count} klub{'ber' if count != 1 else ''}"


def special_rounds(data, first):
    """Rounds from `first` on where some clubs have two matches or none: confirmed by the fixture list, or expected."""
    found, waiting = [], any(f.get('event') is None for f in data['fixtures'])
    for event in range(first, LAST+1):
        games = Counter(t for f in data['fixtures'] if f.get('event') == event for t in (f['team_h'], f['team_a']))
        twice, none = {t for t, n in games.items() if n > 1}, {t['id'] for t in data['teams']}-set(games)
        if not games:
            continue
        if twice:
            found.append(dict(events=(event,), kind='double', size=len(twice), sure='confirmed', clubs=twice, why=f'{_clubs(len(twice))} spiller to gange.'))
        if none:
            found.append(dict(events=(event,), kind='blank', size=len(none), sure='confirmed', clubs=none, why=f'{_clubs(len(none))} mangler kamp.'))
    if data['season'] == CUPS['season']:
        known = {(r['kind'], e) for r in found for e in r['events']}
        ids = {t.get('short_name'): t['id'] for t in data['teams']}
        expected = [dict(r, clubs={ids[c] for c in r.get('clubs', ()) if c in ids}) for r in CUPS['rounds']
                    if r['events'][-1] >= first and not any((r['kind'], e) in known for e in r['events'])]
        settled = not waiting and not any(r['kind'] == 'blank' for r in expected)  # every moved match has its new round
        found += [r for r in expected if r['kind'] == 'blank' or not settled]
    return sorted(found, key=lambda r: (r['events'], r['kind']))


def _bench_round(report, taken):
    """The ordinary round in the long plan where the bench is expected to give most."""
    plan = next((p for p in report['plans'] if not p['wildcard']), None) if report else None
    best = None
    for event, lineup in (plan or dict(lineups={}))['lineups'].items():
        if int(event) < FIRST or int(event) in taken or report['chips'].get(str(event)):
            continue
        rows = report['players_by_event'].get(str(event)) or report['players_by_event'].get(int(event), [])
        points = sum(r['xp'] for r in rows if r['player_id'] in lineup['bench'])
        if best is None or points > best[1]:
            best = int(event), points
    return best


def options(data, profile, next_event, report=None):
    """{chip: [dict(events, sure, text)]} for the unused chips from GW20 on, the best suggestion first.

    report: the saved long plan, when it still fits the team.
    """
    first, half = max(next_event, FIRST), normalize_chip_inventory(profile)['halves']['second']
    planned = {name: int(e) for e, name in (report or dict(chips={}))['chips'].items() if int(e) >= first}
    special = special_rounds(data, first)
    largest = lambda kind: sorted((r for r in special if r['kind'] == kind), key=lambda r: (-r['size'], r['events']))
    blanks, doubles, taken = largest('blank'), largest('double'), {e for r in special for e in r['events']}
    team = {p['id']: p['team'] for p in data['players']}
    own = [team.get(p['player_id']) for p in profile['players']]
    option = lambda r, text: dict(events=r['events'], sure=r['sure'], text=text)

    def blank_text(r):
        hit = sum(t in r['clubs'] for t in own)
        return r['why']+(f" {hit} af dine spillere {'mangler kamp' if r['sure'] == 'confirmed' else 'kan blive ramt'}." if hit else '')

    def before(r):
        return f"Lige før {'dobbeltrunden' if r['sure'] == 'confirmed' else 'den mulige dobbeltrunde'} i {name_of(r['events'])}."

    def captain(r):
        text = f"{r['why']} Vælg en anfører fra en af dem." if r['sure'] == 'confirmed' else 'Brug den, hvis din anførers klub får to kampe.'
        return text+(' Så skal Bench Boost bruges i en anden runde.' if r is doubles[0] and len(doubles) > 1 and half['bench_boost']['status'] == 'available' else '')

    found = {'free_hit': [option(r, blank_text(r)) for r in blanks],
             'bench_boost': [option(r, r['why']) for r in doubles],
             # Two chips cannot share a round, and in the test a captain gained as much in the smaller ones.
             'triple_captain': [option(r, captain(r)) for r in (*doubles[1:], *doubles[:1])],
             'wildcard': [dict(events=(r['events'][0]-1,), sure=r['sure'], text=before(r)) for r in doubles if r['events'][0]-1 >= first]}
    if bench := _bench_round(report, taken):
        found['bench_boost'].append(dict(events=(bench[0],), sure='model', text='Bedste almindelige runde for din bænk. Reserve, hvis der ikke kommer dobbeltrunder.'))
    if report and report['best_wildcard'] and report['best_wildcard'] >= first:
        gain = next(p['gain'] for p in report['plans'] if p['wildcard'] == report['best_wildcard'])
        near = dict(events=(report['best_wildcard'],), sure='model', text=f"Bedst af de nærmeste runder{'.' if report['use_wildcard'] else ', men gem den hellere.'} Ventes at give {gain:+.0f} point.".replace('-', '−'))
        found['wildcard'].insert(0 if report['use_wildcard'] else len(found['wildcard']), near)
    for name, event in planned.items():
        found[name] = [dict(events=(event,), sure='planned', text='Det er planlagt på Mit hold.')]
    return {name: found[name][:3] for name in CHIPS if half[name]['status'] == 'available'}


def starting_point(found):
    """{chip: events}: the first suggestion for each chip, never two in the same round."""
    used, picks = set(), {}
    for name in sorted(found, key=lambda n: (found[n][:1] and found[n][0]['sure'] != 'planned', len(found[n]))):
        for row in found[name]:
            if not used & set(row['events']):
                picks[name] = row['events']
                used |= set(row['events'])
                break
    return picks
