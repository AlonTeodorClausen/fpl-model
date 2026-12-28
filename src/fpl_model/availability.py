"""Explicit manual availability scenarios, not calibrated injury diagnoses."""
from copy import deepcopy
from datetime import date
import math
import re
from fpl_model.label_contracts import utc


RETURN = re.compile(r'(?:Expected back|Suspended until) (\d{1,2}) ([A-Z][a-z]{2})')
MONTHS = ('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec')
# In 75 injuries this season 29 % played the first match after FPL's date and 57 % the third (notes/long_plan.md).
FIRST_MATCH_BACK = .5
LEARNED = 'learned_from_status'  # model v5: no rule, the chances already know the status


def return_date(player, today):
    """The date in FPL's own news, or None. The year is not written, so take the nearest one ahead."""
    found = RETURN.search(player.get('news') or '')
    if not found or found[2] not in MONTHS:
        return None
    try:
        day = date(today.year,MONTHS.index(found[2])+1,int(found[1]))
        return day if (today-day).days<=150 else day.replace(year=today.year+1)
    except ValueError:
        return None


def validate_assumptions(records, player_ids, events, origin):
    out=[]; seen=set()
    for r in records or []:
        pid,event=r.get('player_id'),r.get('event');factor=r.get('factor')
        if type(pid) is not int or pid not in player_ids or type(event) is not int or event not in events:
            raise ValueError('Skadesantagelsen har ukendt spiller/GW.')
        if (pid,event) in seen:raise ValueError('Flere skadesantagelser for samme spiller/GW.')
        if isinstance(factor,bool) or not isinstance(factor,(int,float)) or not math.isfinite(factor) or not 0<=factor<=1:
            raise ValueError('Tilgængelighedsfaktor skal være mellem 0 og 1.')
        if not isinstance(r.get('reason'),str) or not r['reason'].strip():
            raise ValueError('En manuel skadesantagelse kræver en begrundelse.')
        if utc(r['observed_at'])>utc(origin):raise ValueError('Skadesantagelsen er registreret efter prognosetidspunktet.')
        seen.add((pid,event));out.append(deepcopy(r))
    return sorted(out,key=lambda r:(r['event'],r['player_id']))


def resolve_horizon_availability(players, events, records, origin, policy='hold_current', fixtures=()):
    """An explicit planning scenario, never an inferred medical return date.

    Only the official `d` + 75% category is eligible. Severe/unknown injuries,
    suspensions and unavailable players are not automatically cleared. The first
    GW is unchanged and manual player/GW assumptions always take precedence.
    `return_dates` is for long plans: it also uses the dates FPL itself has published.
    """
    if policy not in ('hold_current','short_doubt_next_gw','return_dates',LEARNED):
        raise ValueError('Ukendt politik for fremtidig tilgængelighed.')
    manual=validate_assumptions(records,{p['id'] for p in players},events,origin)
    occupied={(r['player_id'],r['event']) for r in manual}
    derived=[]
    if policy in ('short_doubt_next_gw','return_dates'):
        for p in players:
            if p.get('status')!='d' or p.get('chance_of_playing_next_round')!=75:
                continue
            for event in sorted(events)[1:]:
                if (p['id'],event) in occupied:continue
                derived.append(dict(player_id=p['id'],event=event,factor=1.,official_factor=.75,
                    observed_at=utc(origin).isoformat(),kind='planning_assumption',source_url=None,
                    reason='Planlægningsscenarie: 75%-tvivl ophører efter første GW; ingen verificeret raskmelding.'))
    if policy=='return_dates':
        today=utc(origin).date();starts={}
        for f in fixtures:
            if f.get('event') in events and f.get('kickoff_time'):
                for team in (f['team_h'],f['team_a']):
                    starts.setdefault((team,f['event']),[]).append(utc(f['kickoff_time']).date())
        for p in players:
            back=return_date(p,today) if p.get('status') in ('i','s','d','n') else None
            if back is None:continue
            ready=[e for e in sorted(events) if starts.get((p['team'],e)) and min(starts[p['team'],e])>=back]
            for event in ready:
                if (p['id'],event) in occupied or any(r['player_id']==p['id'] and r['event']==event for r in derived):continue
                factor=FIRST_MATCH_BACK if p['status'] in ('i','d') and event==ready[0] else 1.
                derived.append(dict(player_id=p['id'],event=event,factor=factor,official_factor=(p.get('chance_of_playing_next_round') or 0)/100,
                    observed_at=utc(origin).isoformat(),kind='planning_assumption',source_url=None,
                    reason=f'FPL venter spilleren tilbage {back.isoformat()}; datoen kan flytte sig.'))
    return sorted(manual+derived,key=lambda r:(r['event'],r['player_id'])), sorted(derived,key=lambda r:(r['event'],r['player_id']))
