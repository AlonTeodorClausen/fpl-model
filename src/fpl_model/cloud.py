"""Moves the autopilot's files between this Mac and the private GitHub repository that runs it.

The repository has one release, `tilstand`, with three kinds of files:
- tilstand-<time>.tar.gz        reports, reviews, official data and the autopilot's own notes
- scenarier-gw<NN>-<id>.tar.gz  the full scenarios behind the runs that count for one round
- valg-<time>.tar.gz            choices made in the app that the autopilot has not used yet

The autopilot starts by unpacking them and ends by saving a new `tilstand`. The app
fetches the newest `tilstand` and sends the user's choices. Saved folders are written
once and never changed, so unpacking only adds what is missing. Saved reports point to
their data by full path, so GitHub must use the same project folder name as the Mac.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading

from fpl_model.saved_reports import counting_reports

TAG = 'tilstand'
RAW, SCENARIOS = 'data/raw', 'artifacts/transfer_forecasts'
FOLDERS = (RAW, SCENARIOS, 'artifacts/transfers', 'artifacts/forecast_reviews')
CHOICES = ('data/processed/my_team.json', 'data/processed/preferences.json')
# The state comes last, so the app never sees a new state before the reports it names.
FILES = (*CHOICES, 'data/processed/my_team.previous.json', 'artifacts/autopilot/messages.json',
         'artifacts/autopilot/briefing.md', 'artifacts/autopilot/state.json')
CONFIG = 'data/processed/cloud.json'
NOTE = 'artifacts/autopilot/cloud_sync.json'
KEEP_STATES = 3      # older ones are only there in case the newest is damaged
KEEP_SNAPSHOTS = 2   # per kind of data, besides everything a saved run was built on
CHECK_EVERY = timedelta(minutes=10)
_busy = threading.Lock()


def _read(path):
    try:
        value = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _stamp(now=None):
    return (now or datetime.now(timezone.utc)).strftime('%Y%m%dT%H%M%S%fZ')


class Store:
    """The release's files, through GitHub's own command-line tool and its sign-in."""

    def __init__(self, repo):
        self.repo = repo
        self.gh = shutil.which('gh') or '/opt/homebrew/bin/gh'

    def _run(self, *args, timeout=900):
        done = subprocess.run([self.gh, 'release', *args, '--repo', self.repo], capture_output=True, text=True, timeout=timeout)
        if done.returncode:
            raise RuntimeError(f'GitHub: {done.stderr.strip()[:200]}')
        return done.stdout

    def names(self):
        assets = json.loads(self._run('view', TAG, '--json', 'assets', timeout=20))['assets']
        return sorted(a['name'] for a in assets if a.get('state') == 'uploaded')  # not a broken upload

    def upload(self, path):
        self._run('upload', TAG, str(path))

    def download(self, name, folder):
        self._run('download', TAG, '--pattern', name, '--dir', str(folder))
        return Path(folder)/name

    def delete(self, name):
        self._run('delete-asset', TAG, name, '--yes')


def pack(root, archive, paths):
    with tarfile.open(archive, 'w:gz', compresslevel=6) as tar:
        for path in paths:
            tar.add(Path(root)/path, arcname=str(path))


def unpack(archive, root, skip=()):
    """Add missing folders whole and replace the few files that change; returns the number of new folders."""
    root, new = Path(root), 0
    (root/'artifacts').mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.hentet-', dir=root/'artifacts'))
    try:
        with tarfile.open(archive) as tar:
            tar.extractall(staging, filter='data')  # refuses paths outside the folder
        for folder in FOLDERS:
            for unit in sorted((staging/folder).glob('[!.]*')):
                target = root/folder/unit.name
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(unit, target)
                    new += 1
        for name in FILES:
            if name not in skip and (staging/name).is_file():
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                os.replace(staging/name, root/name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return new


def _snapshots(root, texts):
    """Data that a kept run was built on, every saved betting price, and the newest of each kind."""
    named = {name for text in texts for name in re.findall(r'/data/raw/([^"/\\]+)', text)}
    kinds, keep = {}, []
    for path in sorted((Path(root)/RAW).glob('[!.]*'), reverse=True):
        if not (path/'COMPLETE').is_file():
            continue
        manifest = _read(path/'manifest.json')
        sources = tuple(sorted({f['source'] for f in manifest.get('files', [])}))
        metadata = manifest.get('run_metadata') or {}
        same = kinds.setdefault((sources, metadata.get('purpose'), metadata.get('overall')), [])
        if path.name in named or any(s.startswith('the_odds_api') for s in sources) or len(same) < KEEP_SNAPSHOTS:
            keep.append(path)
        same.append(path)
    return keep


def state_paths(root):
    """Everything the next run and the app need, except the large scenario files."""
    root = Path(root)
    reports = [row['path'].parent for row in counting_reports(root)]
    reviews = sorted((root/'artifacts/forecast_reviews').glob('[!.]*/'))
    texts = [p.read_text() for p in (*(r/'report.json' for r in reports), root/CHOICES[0]) if p.is_file()]
    paths = [*_snapshots(root, texts), *reports, *reviews, *(root/n for n in FILES if (root/n).is_file())]
    return [p.relative_to(root) for p in paths]


def _open_rounds(root):
    """Scenario folders per round that still awaits its review."""
    from fpl_model.autopilot import unreviewed
    rounds = {}
    for row in unreviewed(root):
        key = (_read(row['path']).get('forecast') or {}).get('cache_key')
        if isinstance(key, str) and re.fullmatch(r'[0-9a-f]{64}', key):
            rounds.setdefault(row['event'], set()).add(key)
    return rounds


def _round_prefix(event):
    return f'scenarier-gw{event:02d}-'


def restore(root, store):
    """Fetch what the last run saved. Returns the user's choices that are now in use."""
    names = store.names()
    states = [n for n in names if n.startswith('tilstand-')]
    if not states:
        raise RuntimeError('Der er ingen gemt tilstand at starte fra.')
    with tempfile.TemporaryDirectory() as folder:
        unpack(store.download(states[-1], folder), root)
        choices = [n for n in names if n.startswith('valg-')]
        for name in choices:
            unpack(store.download(name, folder), root)
        for event in _open_rounds(root):
            for name in (n for n in names if n.startswith(_round_prefix(event))):
                unpack(store.download(name, folder), root)
    return choices


def save(root, store, used_choices=(), now=None):
    """Upload the new files first and only then remove the ones they replace."""
    root, names = Path(root), store.names()
    with tempfile.TemporaryDirectory() as folder:
        for event, keys in sorted(_open_rounds(root).items()):
            found = sorted(k for k in keys if (root/SCENARIOS/k/'bundle.json').is_file())
            name = f"{_round_prefix(event)}{hashlib.sha256(''.join(found).encode()).hexdigest()[:8]}.tar.gz"
            if not found or name in names:
                continue
            pack(root, Path(folder)/name, [f'{SCENARIOS}/{k}' for k in found])
            store.upload(Path(folder)/name)
            for old in (n for n in names if n.startswith(_round_prefix(event))):
                store.delete(old)
        name = f'tilstand-{_stamp(now)}.tar.gz'
        pack(root, Path(folder)/name, state_paths(root))
        store.upload(Path(folder)/name)
    states = [n for n in names if n.startswith('tilstand-')]
    for old in (*states[:len(states)+1-KEEP_STATES], *(n for n in used_choices if n in names)):
        store.delete(old)
    return name


def _choices(root):
    return {n: hashlib.sha256((Path(root)/n).read_bytes()).hexdigest() for n in CHOICES if (Path(root)/n).is_file()}


def cloud_repo(root):
    """The private repository that runs the autopilot, or None if this Mac does it itself."""
    repo = _read(Path(root)/CONFIG).get('repo')
    return repo if isinstance(repo, str) and re.fullmatch(r'[\w.-]+/[\w.-]+', repo) else None


def sync_due(root, now=None):
    """Whether the app should ask GitHub now: every ten minutes, or at once after a new choice."""
    if os.environ.get('FPL_CLOUD') == '0' or not cloud_repo(root):
        return False
    note, now = _read(Path(root)/NOTE), now or datetime.now(timezone.utc)
    if note.get('choices') is not None and note['choices'] != _choices(root) and not note.get('failed'):
        return True
    try:
        return now-datetime.fromisoformat(note['checked_at']) >= CHECK_EVERY
    except (KeyError, TypeError, ValueError):
        return True


def sync(root, store=None, now=None):
    """Send the user's new choices and fetch the autopilot's newest files. Never raises; returns whether files came."""
    root, now = Path(root), now or datetime.now(timezone.utc)
    if not _busy.acquire(blocking=False):
        return False
    note, came = _read(root/NOTE), False
    try:
        store = store or Store(cloud_repo(root))
        names = store.names()
        mine = _choices(root)
        waiting = [n for n in names if n.startswith('valg-')]
        with tempfile.TemporaryDirectory() as folder:
            if mine and note.get('choices') is not None and mine != note['choices']:
                name = f'valg-{_stamp(now)}.tar.gz'
                pack(root, Path(folder)/name, list(mine))
                store.upload(Path(folder)/name)
                for old in waiting:
                    store.delete(old)
                waiting = [name]
                note['choices'] = mine
            newest = next((n for n in reversed(names) if n.startswith('tilstand-')), None)
            if newest and newest != note.get('fetched'):
                # A choice the autopilot has not used yet is newer than its files.
                unpack(store.download(newest, folder), root, skip=CHOICES if waiting else ())
                came, note['fetched'] = True, newest
        note.update(choices=_choices(root), checked_at=now.isoformat(), failed=False)
    except Exception:  # no network, or not signed in: the page shows what is already here
        note.update(checked_at=now.isoformat(), failed=True)
    finally:
        try:
            (root/NOTE).parent.mkdir(parents=True, exist_ok=True)
            (root/NOTE).write_text(json.dumps(note, indent=2)+'\n')
        finally:
            _busy.release()
    return came
