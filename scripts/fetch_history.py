"""Download finished FPL seasons, pinned to one version, for offline season tests.

Source: Vaastav Anand, FPL Historical Dataset (MIT),
https://github.com/vaastav/Fantasy-Premier-League. The files stay local
(gitignored); checksums are recorded so a test can state exactly what it used.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
COMMIT = '7ca01d3821a68ced454cd1f2195be40ed697629b'
SEASONS = ('2022-23', '2023-24', '2024-25', '2025-26')
FILES = ('gws/merged_gw.csv', 'fixtures.csv', 'players_raw.csv', 'teams.csv')
BASE = f'https://raw.githubusercontent.com/vaastav/Fantasy-Premier-League/{COMMIT}/data/'


def fetch(name, root):
    target = root/name
    if not target.exists():
        response = requests.get(BASE+name, timeout=(10, 60))
        response.raise_for_status()
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = target.with_name(target.name+'.part')
        staged.write_bytes(response.content)
        os.replace(staged, target)
    body = target.read_bytes()
    return name, dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'data/historical')
    args = parser.parse_args(argv)
    names = [f'{season}/{name}' for season in SEASONS for name in FILES]
    with ThreadPoolExecutor(4) as pool:
        files = dict(pool.map(lambda name: fetch(name, args.output), names))
    (args.output/'manifest.json').write_text(json.dumps(dict(source=BASE, commit=COMMIT, files=files), indent=2)+'\n')
    print(f"{len(files)} filer · {sum(f['bytes'] for f in files.values())/1e6:.1f} MB")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
