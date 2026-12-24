"""Download finished Premier League seasons with betting odds, for offline season tests.

Source: https://www.football-data.co.uk (free CSV files). Its notes say the odds
without a C in the name are collected on Friday afternoons for weekend games and
Tuesday afternoons for midweek games. The files stay local (gitignored).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SEASONS = ('2023-24', '2024-25', '2025-26')
BASE = 'https://football-data.co.uk/mmz4281/'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'data/historical/odds')
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    files = {}
    for season in SEASONS:
        url, target = f'{BASE}{season[2:4]}{season[5:7]}/E0.csv', args.output/f'{season}.csv'
        if not target.exists():
            response = requests.get(url, timeout=(10, 60), allow_redirects=False)
            response.raise_for_status()
            if response.status_code != 200 or not response.content.lstrip(b'\xef\xbb\xbf').startswith(b'Div,'):
                raise ValueError(f'{season}: svaret er ikke en oddsfil.')
            staged = target.with_name(target.name+'.part')
            staged.write_bytes(response.content)
            os.replace(staged, target)
        body = target.read_bytes()
        files[target.name] = dict(url=url, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    (args.output/'manifest.json').write_text(json.dumps(files, indent=2)+'\n')
    print(f"{len(files)} filer · {sum(f['bytes'] for f in files.values())/1e6:.1f} MB")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
