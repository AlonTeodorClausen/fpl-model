"""Download FPL's own injury status shortly before each past deadline.

Source: fplcache (Unlicense), https://github.com/Randdalf/fplcache, which has
saved FPL's public bootstrap data four times a day since 2021. For every round
this takes the last file at least two hours before the deadline, pinned to one
version and checked against git's own signature. The files stay local
(gitignored) in data/historical/status; `status.csv` there has one row per
player and round. Run scripts/fetch_history.py first.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import lzma
import os
from pathlib import Path
import sys

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model.backtest.seasons import load_season
from fpl_model.label_contracts import utc
from train_model_v4 import FIRST, SEASONS, running_season

COMMIT = '46aaf416f85e263ad0e353abc4a8cde32a1ff529'
TREES = 'https://api.github.com/repos/Randdalf/fplcache/git/trees/'
RAW = f'https://raw.githubusercontent.com/Randdalf/fplcache/{COMMIT}/'
MARGIN = timedelta(hours=2)
FIELDS = ('status', 'chance_of_playing_next_round', 'news', 'news_added')


def listing(sha, deep=False):
    response = requests.get(TREES+sha+('?recursive=1' if deep else ''), timeout=(10, 60))
    response.raise_for_status()
    body = response.json()
    if body['truncated']:
        raise ValueError('Fillisten fra GitHub er ikke komplet.')
    return {x['path']: x for x in body['tree']}


def available(months):
    """Every saved file in the given (year, month) pairs: time, path and git signature."""
    years = listing(listing(COMMIT)['cache']['sha'])
    by_year = {y: listing(years[str(y)]['sha']) for y in sorted({y for y, _ in months})}

    def month(key):
        year, number = key
        return [(datetime(year, number, int(day), int(name[:2]), int(name[2:4]), tzinfo=timezone.utc), f'cache/{year}/{number}/{path}', x['sha'])
                for path, x in listing(by_year[year][str(number)]['sha'], deep=True).items() if path.endswith('.json.xz')
                for day, name in (path.split('/'),)]

    with ThreadPoolExecutor(4) as pool:
        return sorted(x for part in pool.map(month, sorted(months)) for x in part)


def fetch(task):
    target, path, sha = task
    if not target.exists():
        response = requests.get(RAW+path, timeout=(10, 60))
        response.raise_for_status()
        staged = target.with_name(target.name+'.part')
        staged.write_bytes(response.content)
        os.replace(staged, target)
    body = target.read_bytes()
    if hashlib.sha1(b'blob %d\0' % len(body)+body).hexdigest() != sha:
        target.unlink()
        raise ValueError(f'{path}: filen svarer ikke til arkivets signatur.')
    return len(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'data/historical/status')
    args = parser.parse_args(argv)
    deadlines = {(s, e['id']): utc(e['deadline_time']) for s in SEASONS
                 for e in load_season(ROOT/'data/historical', s, FIRST.get(s, (1, 4))[0])['events']}
    now = running_season()
    deadlines.update({(now['season'], e['id']): utc(e['deadline_time']) for e in now['events']})
    raw, manifest = args.output/'raw', args.output/'manifest.json'
    raw.mkdir(parents=True, exist_ok=True)
    saved = json.loads(manifest.read_text()) if manifest.exists() else {}
    known = {tuple(k.split('/')): v for k, v in saved.get('files', {}).items()} if saved.get('commit') == COMMIT else {}
    # GitHub allows few anonymous listings an hour, so only rounds that are new are looked up.
    chosen = {key: (utc(known[s, str(e)]['at']), known[s, str(e)]['path'], known[s, str(e)]['sha'])
              for key in deadlines for s, e in (key,) if (s, str(e)) in known}
    missing = {key: d for key, d in deadlines.items() if key not in chosen}
    if missing:
        files = available({((d-x).year, (d-x).month) for d in missing.values() for x in (timedelta(0), timedelta(days=2))})
        chosen.update({key: [f for f in files if f[0] <= d-MARGIN][-1] for key, d in missing.items()})
    name = lambda key: raw/f'{key[0]}_GW{key[1]:02d}.json.xz'
    with ThreadPoolExecutor(4) as pool:
        size = sum(pool.map(fetch, [(name(key), path, sha) for key, (_, path, sha) in chosen.items()]))
    count = 0
    with open(args.output/'status.csv', 'w', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(('season', 'event', 'player_id', 'code', 'team', 'observed_at', *FIELDS))
        for key, (at, _, _) in sorted(chosen.items()):
            for p in json.loads(lzma.decompress(name(key).read_bytes()))['elements']:
                writer.writerow((*key, p['id'], p['code'], p['team'], at.isoformat(), *(p.get(k) for k in FIELDS)))
                count += 1
    manifest.write_text(json.dumps(dict(source=RAW, commit=COMMIT, files={
        f'{s}/{e}': dict(at=at.isoformat(), path=path, sha=sha) for (s, e), (at, path, sha) in sorted(chosen.items())}), indent=1)+'\n')
    print(f'{len(chosen)} filer · {size/1e6:.1f} MB · {count} rækker')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
