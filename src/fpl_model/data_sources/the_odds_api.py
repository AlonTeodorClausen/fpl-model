"""Explicit optional EPL acquisition. One request, no hidden retries/redirects.

Never persist authenticated URLs, request headers or exception messages. Capture
raw bytes before contract validation. Caller owns finalization. API credit headers
are allowlisted, not an excuse to store the response/request objects.
"""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import http.client
import json
import logging
import os
import re
import shlex
import requests
from fpl_model.io import SnapshotWriter

URL = 'https://api.the-odds-api.com/v4/sports/soccer_epl/odds/'
PARAMS = dict(markets='h2h,totals',regions='uk',oddsFormat='decimal',dateFormat='iso')
TIMEOUT = (10,40)
# Odds on single players, stored under their own source name so that they are never read as match odds.
PLAYER_SOURCE = 'the_odds_api_players'
EVENTS_URL = 'https://api.the-odds-api.com/v4/sports/soccer_epl/events'
PLAYER_PARAMS = dict(markets='player_goal_scorer_anytime,player_assists',regions='us',oddsFormat='decimal',dateFormat='iso')
PLAYER_COST = 2      # credits per match: two markets in one region
MAX_MATCHES = 15     # one fetch can never cost more than 30 credits
KEEP_CREDITS = 100   # left alone every month for the match odds that the advice uses


@dataclass(frozen=True)
class OddsFetchResult:
    status: str
    raw_path: str | None
    quota: dict
    http_status: int | None = None


@contextmanager
def _quiet_transport():
    # urllib3 debug and http.client debug can expose the authenticated URL.
    previous=logging.root.manager.disable
    debug=http.client.HTTPConnection.debuglevel
    logging.disable(logging.CRITICAL)
    http.client.HTTPConnection.debuglevel=0
    try:yield
    finally:
        logging.disable(previous)
        http.client.HTTPConnection.debuglevel=debug


def local_key(path):
    """ODDS_API_KEY from a local .env, read as text and never as shell code. GitHub gives it as a variable."""
    if not path.exists() and os.environ.get('ODDS_API_KEY'):return os.environ['ODDS_API_KEY']
    keys=[]
    try:
        for line in path.read_text().splitlines():
            line=line.strip()
            if line.startswith('export '):line=line[7:]
            if line.partition('=')[0].strip()=='ODDS_API_KEY':
                values=shlex.split(line.partition('=')[2],comments=True)
                if len(values)!=1:raise ValueError()
                keys.extend(values)
    except (OSError,ValueError):raise ValueError('Cannot read an unambiguous local ODDS_API_KEY') from None
    if len(keys)!=1:raise ValueError('Cannot read an unambiguous local ODDS_API_KEY')
    return keys[0]


def _quota(response):
    values={name:response.headers.get('x-requests-'+name,'') for name in ('last','used','remaining')}
    return {name:int(v) if re.fullmatch(r'[0-9]{1,12}',v) else None for name,v in values.items()}


def fetch_odds(writer: SnapshotWriter, *, api_key: str, session=None,
               clock=lambda: datetime.now(timezone.utc)) -> OddsFetchResult:
    provenance=dict(source='the_odds_api',required=False,request_url=URL,
                    request_params=PARAMS,request_context={'sport':'soccer_epl'})
    if not api_key:
        writer.record_failure(**provenance,outcome='skipped',error_code='missing_credentials')
        return OddsFetchResult('skipped',None,{})
    if not re.fullmatch(r'[A-Za-z0-9_-]+',api_key):raise ValueError('Invalid credential format')
    started=clock()
    context=requests.Session() if session is None else nullcontext(session)
    try:
        with _quiet_transport(),context as client:
            with client.get(URL,params={**PARAMS,'apiKey':api_key},timeout=TIMEOUT,allow_redirects=False) as response:
                body=response.content;retrieved=clock();status=response.status_code
                content_type=response.headers.get('Content-Type','').replace(api_key,'[REDACTED]')
                quota=_quota(response)
    except requests.RequestException as exc:
        writer.record_failure(**provenance,request_started_at=started,
                              error_code='timeout' if isinstance(exc,requests.Timeout) else 'transport_error')
        return OddsFetchResult('request_failed',None,{})
    relative='the_odds_api/soccer_epl/odds.json';raw_path='raw/'+relative
    echoed=api_key.encode() in body
    if echoed:body=body.replace(api_key.encode(),b'[REDACTED]')
    provenance['request_context'].update({'quota_'+k:str(v) for k,v in quota.items() if v is not None})
    provenance['request_context']['response_credentials_redacted']=str(echoed).lower()
    writer.write_raw(relative,body,**provenance,request_started_at=started,retrieved_at=retrieved,
                     available_at=retrieved,http_status=status,content_type=content_type)
    error='credential_echo_redacted' if echoed else 'http_error' if status!=200 else None
    if error is None:
        try:
            payload=json.loads(body)
            if not isinstance(payload,list) or any(not isinstance(e,dict) or e.get('sport_key')!='soccer_epl' for e in payload):
                error='invalid_payload'
        except (ValueError,UnicodeError):error='invalid_payload'
    if error:
        writer.record_failure(**provenance,request_started_at=started,relative_path=raw_path,error_code=error)
    return OddsFetchResult(error or 'success',raw_path if not error else None,quota,status)


def fetch_player_odds(writer: SnapshotWriter, *, api_key: str, wanted, session=None,
                      clock=lambda: datetime.now(timezone.utc)) -> dict:
    """Goalscorer and assist odds, one request per match for which wanted(event) is true.

    The list of matches is free. Stops at the first sign of trouble, and before
    the month's last KEEP_CREDITS are touched. Same secrecy rules as fetch_odds.
    """
    if not re.fullmatch(r'[A-Za-z0-9_-]+',api_key or ''):raise ValueError('Invalid credential format')
    done=dict(status='success',matches=0,remaining=None)

    def get(client,url,params,name,valid):
        provenance=dict(source=PLAYER_SOURCE,required=False,request_url=url,request_params=params,
                        request_context={'sport':'soccer_epl'})
        started=clock()
        try:
            with client.get(url,params={**params,'apiKey':api_key},timeout=TIMEOUT,allow_redirects=False) as response:
                body=response.content;retrieved=clock();status=response.status_code;quota=_quota(response)
        except requests.RequestException as exc:
            writer.record_failure(**provenance,request_started_at=started,
                                  error_code='timeout' if isinstance(exc,requests.Timeout) else 'transport_error')
            return None
        if quota['remaining'] is not None:done['remaining']=quota['remaining']
        echoed=api_key.encode() in body
        if echoed:body=body.replace(api_key.encode(),b'[REDACTED]')
        relative=f'{PLAYER_SOURCE}/soccer_epl/{name}.json'
        writer.write_raw(relative,body,**provenance,request_started_at=started,retrieved_at=retrieved,
                         available_at=retrieved,http_status=status)
        try:payload=json.loads(body)
        except (ValueError,UnicodeError):payload=None
        if echoed or status!=200 or not valid(payload):
            writer.record_failure(**provenance,request_started_at=started,relative_path='raw/'+relative,
                                  error_code='credential_echo_redacted' if echoed else 'http_error' if status!=200 else 'invalid_payload')
            return None
        return payload

    context=requests.Session() if session is None else nullcontext(session)
    with _quiet_transport(),context as client:
        events=get(client,EVENTS_URL,{'dateFormat':'iso'},'events',
                   lambda p:isinstance(p,list) and all(isinstance(e,dict) for e in p))
        if events is None:return dict(done,status='request_failed')
        chosen=[e['id'] for e in events if re.fullmatch(r'[0-9a-f]{32}',str(e.get('id'))) and wanted(e)]
        for event_id in chosen[:MAX_MATCHES]:
            if done['remaining'] is None or done['remaining']-PLAYER_COST<KEEP_CREDITS:
                return dict(done,status='quota_kept')
            odds=get(client,f'{EVENTS_URL}/{event_id}/odds',PLAYER_PARAMS,event_id,
                     lambda p:isinstance(p,dict) and p.get('id')==event_id and isinstance(p.get('bookmakers'),list))
            if odds is None:return dict(done,status='request_failed')
            done['matches']+=bool(odds['bookmakers'])
    return done
