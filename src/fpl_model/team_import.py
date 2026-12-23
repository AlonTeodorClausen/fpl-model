"""Explicit public FPL team import. No login, private endpoint or guessed money."""
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit
import requests
from fpl_model.io import SnapshotWriter
from fpl_model.label_contracts import utc
from fpl_model.my_team import reconcile_sale_prices
from fpl_model.optimizer.squad import COUNTS
from fpl_model.public_economy import chip_inventory, derive_economy, selling_price

BASE='https://fantasy.premierleague.com/api/'


def parse_team_id(value):
    text=str(value).strip()
    if text.startswith('fantasy.premierleague.com/'):
        text='https://'+text
    if not re.fullmatch(r'[0-9]+',text):
        u=urlsplit(text)
        if u.scheme not in ('http','https') or u.netloc!='fantasy.premierleague.com':
            raise ValueError('Indsæt dit numeriske hold-ID eller et officielt FPL-holdlink.')
        match=re.fullmatch(r'/(?:en/)?entry/([0-9]+)(?:/(?:event/[0-9]+|history))?/?',u.path)
        if not match:raise ValueError('Linket skal være til holdets point- eller historikside med /entry/ID/.')
        text=match[1]
    if not 0<int(text)<=1000000000:raise ValueError('Ugyldigt hold-ID.')
    return int(text)


def _integer(value,low,high):
    if type(value) is not int or not low<=value<=high:raise ValueError('Uventet format i det offentlige FPL-svar.')
    return value


def _fetch(writer,client,endpoint,filename,clock):
    url=BASE+endpoint;started=clock()
    try:
        with client.get(url,timeout=(10,30),allow_redirects=False) as r:
            body=r.content;status=r.status_code;media=r.headers.get('Content-Type','');retrieved=clock()
    except requests.RequestException:
        writer.record_failure(source='fpl_team',required=True,request_url=url,request_started_at=started,error_code='transport')
        raise ValueError('FPL kunne ikke kontaktes. Dit gemte hold er uændret; prøv igen senere.') from None
    writer.write_raw(filename,body,source='fpl_team',required=True,request_started_at=started,
                     retrieved_at=retrieved,available_at=retrieved,request_url=url,http_status=status,content_type=media)
    if status!=200:
        if status==404:raise ValueError('Holdet eller den offentlige GW-opstilling blev ikke fundet (HTTP 404). Kontrollér hold-ID.')
        raise ValueError(f'FPL svarede HTTP {status}. Ingen automatisk gentagelse; prøv igen senere.')
    try:
        if media.partition(';')[0].strip().lower()!='application/json':raise ValueError()
        return json.loads(body),utc(retrieved).isoformat()
    except (ValueError,TypeError):
        writer.record_failure(source='fpl_team',required=True,request_url=url,error_code='invalid_json',relative_path='raw/'+filename)
        raise ValueError('FPL returnerede ikke et gyldigt JSON-svar. Dit gemte hold er uændret.') from None


def capture_team(value,raw_root,*,session=None,clock=lambda:datetime.now(timezone.utc),with_economy=False):
    """Three bounded public requests; with_economy adds history and transfers (one more after a Free Hit)."""
    entry_id=parse_team_id(value);w=SnapshotWriter(raw_root,clock=clock)
    w.set_run_metadata(dict(purpose='public_team_import',entry_id=str(entry_id)))
    try:
        with requests.Session() if session is None else nullcontext(session) as client:
            prefix=f'fpl_team/{entry_id}/'
            boot,_=_fetch(w,client,'bootstrap-static/',prefix+'bootstrap.json',clock)
            entry,_=_fetch(w,client,f'entry/{entry_id}/',prefix+'entry.json',clock)
            if entry.get('id')!=entry_id:raise ValueError('FPL-svaret matcher ikke det ønskede hold-ID.')
            event=entry.get('current_event')
            if event is None:raise ValueError('Holdet har endnu ingen offentlig GW-opstilling. Brug manuel indtastning indtil første deadline.')
            _integer(event,1,38)
            picks,observed=_fetch(w,client,f'entry/{entry_id}/event/{event}/picks/',prefix+f'picks_gw{event}.json',clock)
            public_history=transfers=None
            if with_economy:
                public_history,_=_fetch(w,client,f'entry/{entry_id}/history/',prefix+'history.json',clock)
                transfers,_=_fetch(w,client,f'entry/{entry_id}/transfers/',prefix+'transfers.json',clock)
                if picks.get('active_chip')=='freehit' and event>1:
                    # The permanent squad is the one from the GW before the Free Hit.
                    permanent,_=_fetch(w,client,f'entry/{entry_id}/event/{event-1}/picks/',prefix+f'picks_gw{event-1}.json',clock)
                    picks=dict(permanent,active_chip=None,entry_history=dict(permanent['entry_history'],event=event))
        rows=picks['picks'];history=picks['entry_history']
        if history['event']!=event:raise ValueError('FPL returnerede en anden GW end den ønskede.')
        if picks.get('active_chip')=='freehit':
            raise ValueError('Seneste offentlige hold er et midlertidigt Free Hit-hold. Indtast din faste trup manuelt; den bliver ikke gættet.')
        if len(rows)!=15 or {_integer(p['position'],1,15) for p in rows}!=set(range(1,16)):
            raise ValueError('Den offentlige opstilling indeholder ikke 15 entydige pladser.')
        ids=[_integer(p['element'],1,1000000) for p in rows]
        pool={p['id']:p for p in boot['elements']}
        if len(set(ids))!=15 or not set(ids)<=pool.keys():raise ValueError('Opstillingen har dubletter eller ukendte spiller-ID’er.')
        if Counter(pool[i]['element_type'] for i in ids)!=COUNTS:raise ValueError('FPL-holdets positioner matcher ikke 2/5/5/3.')
        events={e['id']:e for e in boot['events']};deadline=utc(events[event]['deadline_time'])
        if deadline>utc(observed):raise ValueError('Den offentlige opstilling gælder en deadline, der endnu ikke er passeret.')
        start=utc(events[1]['deadline_time']);season=f'{start.year}-{start.year+1}'
        bank=history.get('bank')
        if bank is not None:_integer(bank,0,100000)
        result=dict(entry_id=entry_id,name=entry.get('name') or f'FPL #{entry_id}',event=event,season=season,
            observed_at=observed,deadline_at=deadline.isoformat(),bank_at_deadline=bank,
            active_chip=picks.get('active_chip'),picks=sorted(rows,key=lambda p:p['position']),
            players=[{k:pool[i].get(k) for k in ('id','code','team','element_type','web_name','now_cost')} for i in ids])
        if with_economy:
            try:
                result['economy']=derive_economy(ids,public_history,transfers,boot['elements'])
                result['economy']['chip_inventory']=chip_inventory(public_history,season=season,confirmed_at=observed)
            except ValueError as exc:
                result.update(economy=None,economy_error=str(exc))
        path=w.finalize()
        result.update(snapshot_path=str(path),snapshot_id=w.run_id)
        return result
    except BaseException as exc:
        w.mark_failed()
        if isinstance(exc,(KeyError,TypeError,AttributeError)):
            raise ValueError('FPL-svaret mangler nødvendige holdoplysninger; ingen ændringer er gemt.') from None
        raise


def make_draft(imported,data,*,previous=None,keep_existing=False):
    if imported['season']!=data['season']:raise ValueError('Holdets sæson matcher ikke dit valgte datagrundlag.')
    pool={p['id']:p for p in data['players']}
    for p in imported['players']:
        old=pool.get(p['id'])
        if old is None or p.get('code') is None or any(old.get(k)!=p.get(k) for k in ('code','team','element_type')):
            raise ValueError('Spilleridentitet eller klub matcher ikke prognosedata. Opdatér det officielle datagrundlag først.')
    provenance={k:imported[k] for k in ('entry_id','event','observed_at','deadline_at','snapshot_id','snapshot_path')}
    provenance['bank_at_deadline']=imported['bank_at_deadline']
    # The public picks contain player IDs, but not the owner's acquisition or
    # selling prices. Use list prices solely as marked planning estimates.
    prices=[]
    for p in imported['players']:
        values=(p.get('now_cost'),pool[p['id']].get('now_cost'))
        if any(type(v) is not int or v<=0 for v in values):
            raise ValueError('FPL mangler en gyldig aktuel pris for en af spillerne.')
        prices.append(min(values))
    if keep_existing:
        if not previous or previous.get('season')!=data['season'] or {p['player_id'] for p in previous['players']}!={p['id'] for p in imported['players']}:
            raise ValueError('Lokal økonomi kan kun genbruges for præcis samme trup og sæson.')
        draft=deepcopy(previous)
        draft,adjusted=reconcile_sale_prices(draft,[dict(id=p['id'],now_cost=price)
                                                     for p,price in zip(imported['players'],prices)])
        provenance['economy_source']='previous_local_values_with_marked_price_adjustments'
        provenance['adjusted_selling_price_ids']=adjusted
    else:
        draft=dict(schema_version=1,season=data['season'],
                   players=[dict(player_id=p['id'],selling_price=price)
                            for p,price in zip(imported['players'],prices)],
                   price_estimate_ids=sorted(p['id'] for p in imported['players']),
                   bank=None,free_transfers=None,transfers_made=None)
        provenance['economy_source']='public_list_price_estimates_not_actual_selling_prices'
        economy=imported.get('economy')
        if economy:
            # Verified against every published bank and hit; only transfers made
            # after the latest deadline are unknown and assumed to be zero.
            paid=economy['purchase_prices']
            draft.update(bank=economy['bank'],free_transfers=economy['free_transfers'],transfers_made=0,
                         price_estimate_ids=[],chip_inventory=economy['chip_inventory'],
                         players=[dict(player_id=p['id'],selling_price=selling_price(paid[p['id']],pool[p['id']]['now_cost']))
                                  for p in imported['players']])
            provenance['economy_source']='derived_from_public_history'
    draft['import_provenance']=provenance
    return draft
