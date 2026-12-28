"""The autopilot on GitHub: what is saved, fetched, sent and written, without any network."""
from datetime import datetime, timedelta, timezone
import io
import json
import shutil
import tarfile

import pytest

from fpl_model import cloud
from fpl_model.cloud_messages import FAILED, plan, tell

NOW = datetime(2026, 12, 25, 8, tzinfo=timezone.utc)
KEYS = {'component_v4': 'a'*64, 'component_v3': 'b'*64}


class Folder:
    """A release that is just a folder."""
    def __init__(self, path):
        self.path = path; path.mkdir(); self.log = []
    def names(self): return sorted(p.name for p in self.path.iterdir())
    def upload(self, path): self.log.append(('op', path.name)); shutil.copy(path, self.path/path.name)
    def download(self, name, folder): self.log.append(('ned', name)); return shutil.copy(self.path/name, folder)
    def delete(self, name): self.log.append(('slet', name)); (self.path/name).unlink()


def write(root, name, value):
    path = root/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value))
    return path


def snapshot(root, name, source, purpose=None):
    write(root, f'data/raw/{name}/manifest.json', dict(files=[dict(source=source)], run_metadata=dict(purpose=purpose)))
    write(root, f'data/raw/{name}/COMPLETE', 'x')


def report(root, name, model, created, event=17, deadline='2026-12-26T11:00:00Z', used=None):
    write(root, f'artifacts/transfers/{name}/report.json', dict(
        created_at=created, players_by_event={str(event): []},
        forecast=dict(model_version=model+'__x', deadlines={str(event): deadline}, cache_key=KEYS[model],
                      snapshot_path=f'{root}/data/raw/{used}')))
    write(root, f'artifacts/transfer_forecasts/{KEYS[model]}/bundle.json', dict(model=model))


@pytest.fixture
def root(tmp_path):
    root = tmp_path/'mac'
    for day in range(1, 6):
        snapshot(root, f'2026-12-0{day}', 'fpl_api', 'official_context_refresh')
    snapshot(root, '2026-11-01_odds', 'the_odds_api_players')
    write(root, 'data/raw/2026-12-06/manifest.json', dict(files=[]))  # never finished
    report(root, 'gammel', 'component_v4', '2026-12-24T08:00:00+00:00', used='2026-12-01')
    report(root, 'ny', 'component_v4', '2026-12-25T08:00:00+00:00', used='2026-12-02')
    report(root, 'v3', 'component_v3', '2026-12-25T08:00:00+00:00', used='2026-12-02')
    write(root, 'artifacts/forecast_reviews/r1/report.json', dict(events={}))
    write(root, 'artifacts/autopilot/state.json', dict(finished_at='1'))
    write(root, cloud.CHOICES[0], dict(bank=5))
    write(root, cloud.CHOICES[1], dict(use_odds=False))
    write(root, '.env', 'ODDS_API_KEY=hemmelig')
    return root


def test_only_what_counts_is_saved_and_a_fresh_machine_gets_all_of_it(root, tmp_path):
    store = Folder(tmp_path/'lager')
    paths = {str(p) for p in cloud.state_paths(root)}
    assert 'artifacts/transfers/ny' in paths and 'artifacts/transfers/gammel' not in paths
    assert {p for p in paths if p.startswith('data/raw')} == {
        'data/raw/2026-12-05', 'data/raw/2026-12-04', 'data/raw/2026-12-02', 'data/raw/2026-11-01_odds'}
    cloud.save(root, store)
    assert b'hemmelig' not in b''.join(p.read_bytes() for p in store.path.iterdir()) and '.env' not in ' '.join(paths)
    fresh = tmp_path/'github'
    assert cloud.restore(fresh, store) == []
    assert (fresh/'data/processed/my_team.json').read_text() == (root/'data/processed/my_team.json').read_text()
    assert {p.name for p in (fresh/cloud.SCENARIOS).iterdir()} == set(KEYS.values())
    assert not list((fresh/'artifacts').glob('.hentet-*'))


def test_saving_again_replaces_old_files_only_after_the_new_are_there(root, tmp_path):
    store = Folder(tmp_path/'lager')
    for hour in range(5):
        cloud.save(root, store, now=NOW+timedelta(hours=hour))
    names = store.names()
    assert sum(n.startswith('tilstand-') for n in names) == cloud.KEEP_STATES
    assert sum(n.startswith('scenarier-gw17-') for n in names) == 1 and names[-1].startswith('tilstand-20261225T12')
    KEYS2 = 'c'*64
    write(root, 'artifacts/transfer_forecasts/'+KEYS2+'/bundle.json', {})
    row = json.loads((root/'artifacts/transfers/ny/report.json').read_text())
    row['forecast']['cache_key'] = KEYS2; row['created_at'] = '2026-12-26T08:00:00+00:00'
    write(root, 'artifacts/transfers/nyere/report.json', row)
    store.log.clear()
    cloud.save(root, store, now=NOW+timedelta(hours=9))
    assert [step for step, _ in store.log] == ['op', 'slet', 'op', 'slet']
    assert sum(n.startswith('scenarier-gw17-') for n in store.names()) == 1


def test_a_choice_in_the_app_reaches_the_autopilot_and_is_not_overwritten(root, tmp_path):
    store, repo = Folder(tmp_path/'lager'), 'ejer/lager'
    cloud.save(root, store, now=NOW)
    write(root, cloud.CONFIG, dict(repo=repo))
    assert cloud.sync(root, store, NOW) and not cloud.sync(root, store, NOW)
    write(root, cloud.CHOICES[1], dict(use_odds=True))
    cloud.sync(root, store, NOW+timedelta(minutes=1))
    github = tmp_path/'github'
    used = cloud.restore(github, store)
    assert len(used) == 1 and json.loads((github/cloud.CHOICES[1]).read_text()) == dict(use_odds=True)
    # A run that began before the choice was made must not undo it.
    old = tmp_path/'gammel'; cloud.unpack(store.path/next(n for n in store.names() if n.startswith('tilstand')), old)
    cloud.save(old, store, now=NOW+timedelta(minutes=2))
    assert cloud.sync(root, store, NOW+timedelta(minutes=3))
    assert json.loads((root/cloud.CHOICES[1]).read_text()) == dict(use_odds=True)
    write(github, 'artifacts/autopilot/state.json', dict(finished_at='2'))
    cloud.save(github, store, used, now=NOW+timedelta(minutes=4))
    assert not [n for n in store.names() if n.startswith('valg-')]
    assert cloud.sync(root, store, NOW+timedelta(minutes=5))
    assert json.loads((root/'artifacts/autopilot/state.json').read_text()) == dict(finished_at='2')


def test_the_app_asks_rarely_and_survives_a_missing_network(root, monkeypatch):
    assert not cloud.sync_due(root, NOW)  # tests, and a Mac that runs the autopilot itself
    monkeypatch.delenv('FPL_CLOUD')
    assert not cloud.sync_due(root, NOW)
    write(root, cloud.CONFIG, dict(repo='ejer/lager'))
    assert cloud.sync_due(root, NOW)
    class Down:
        def names(self): raise RuntimeError('intet net')
    assert cloud.sync(root, Down(), NOW) is False
    assert not cloud.sync_due(root, NOW+timedelta(minutes=9)) and cloud.sync_due(root, NOW+timedelta(minutes=11))
    write(root, cloud.CONFIG, dict(repo='--flag; rm'))
    assert cloud.cloud_repo(root) is None


def test_files_outside_the_project_are_refused_and_existing_folders_kept(root, tmp_path):
    archive = tmp_path/'ond.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        info = tarfile.TarInfo('../ude.txt'); info.size = 1; tar.addfile(info, io.BytesIO(b'x'))
    with pytest.raises(tarfile.FilterError):
        cloud.unpack(archive, root)
    other = tmp_path/'anden'
    write(other, 'artifacts/transfers/ny/report.json', 'ændret'); write(other, 'src/kode.py', 'x')
    cloud.pack(other, archive, ['artifacts', 'src'])
    assert cloud.unpack(archive, root) == 0
    assert 'ændret' not in (root/'artifacts/transfers/ny/report.json').read_text() and not (root/'src').exists()


def state(captain='Haaland', reviews=(), problem=None, hours=27):
    return dict(next_event=17, deadlines={'17': (NOW+timedelta(hours=hours)).isoformat()}, problem=problem, reviews=list(reviews), finished_at=NOW.isoformat(),
                forecasts=[] if problem else [dict(sell=['A'], buy=['B'], chip='bboost', captain=captain)],
                briefing='# GW17: Sælg A · køb B\n\nDeadline.\n\n**GW16 bagefter:** forslaget gav 60 point.\n')


class Fake:
    def __init__(self, failures=()): self.log, self.failed = [], list(failures)
    def open(self, title, body): self.log.append(('open', title)); return 7
    def edit(self, number, title, body): self.log.append(('edit', number))
    def comment(self, number, body): self.log.append(('comment', number, body))
    def close(self, number): self.log.append(('close', number))
    def failures(self): return self.failed


def test_a_round_gives_one_message_then_only_changes_and_the_last_run(tmp_path):
    issues = Fake()
    def run(value, hours):
        issues.log.clear(); tell(tmp_path, value, issues, NOW+timedelta(hours=hours)); return [x[0] for x in issues.log]
    assert run(state(), -20) == []                       # more than 36 hours left
    assert [s['do'] for s in plan(state(), {}, NOW-timedelta(hours=20), timedelta(days=30))] == ['open']  # asked for by hand
    assert run(state(), 0) == ['open'] and issues.log[0][1] == 'GW17: Sælg A · køb B'
    assert run(state(), 7) == ['edit']
    assert run(state('Palmer'), 8) == ['comment', 'edit'] and 'ændret' in issues.log[0][2]
    assert run(state('Palmer'), 20) == ['edit']
    assert run(state('Palmer'), 24) == ['comment', 'edit'] and 'det samme' in issues.log[0][2]
    assert run(state('Palmer'), 25) == ['edit']
    assert run(state(), 28) == []                        # the deadline has passed


def test_the_result_is_written_on_the_round_it_belongs_to():
    sent = dict(rounds={'16': dict(issue=3, advice={})})
    steps = plan(state(reviews=[dict(event=16), dict(event=16), dict(event=15)]), sent, NOW-timedelta(days=2))
    assert [(s['do'], s['event']) for s in steps] == [('comment', '16'), ('close', '16')] and '60 point' in steps[0]['body']


def test_a_failed_message_is_tried_again_and_old_failures_are_closed(tmp_path):
    tell(tmp_path, state(), Fake(), NOW)
    class Broken(Fake):
        def comment(self, *a): raise RuntimeError('GitHub')
    with pytest.raises(RuntimeError):
        tell(tmp_path, state('Palmer'), Broken(), NOW+timedelta(hours=1))
    issues = Fake([9]); tell(tmp_path, state('Palmer'), issues, NOW+timedelta(hours=2))
    assert [x[:2] for x in issues.log] == [('close', 9), ('comment', 7), ('edit', 7)]


def test_the_github_run_saves_after_success_and_says_so_when_it_fails(root, tmp_path, monkeypatch):
    from scripts import cloud_autopilot as script
    store = Folder(tmp_path/'lager'); cloud.save(root, store, now=NOW)
    told, seen = [], []
    class Issues(Fake):
        def report_failure(self, reason): told.append(reason)
    write(root, 'data/processed/my_team.json', dict(import_provenance=dict(entry_id=5)))
    def run(result):
        def fake(folder, *, entry_id, force, log):
            seen.append((entry_id, force))
            if isinstance(result, Exception): raise result
            return result
        monkeypatch.setattr(script, 'run', fake)
        return script.main(['--force'] if seen else [], root=root, store=store, issues=Issues())
    before = store.names()
    assert run(dict(status='idle')) == 0 and store.names() == before
    assert run(ValueError('hemmelig adresse')) == 1 and store.names() == before
    assert told == ['Fejlen var: ValueError.']
    late = state(); late['deadlines'] = {'17': (datetime.now(timezone.utc)+timedelta(hours=20)).isoformat()}
    assert run(dict(late, status='ready')) == 0 and len(store.names()) == len(before)+1
    assert seen[-1][1] is True


def test_the_mac_leaves_the_work_to_github(root, capsys, monkeypatch):
    from scripts import autopilot as script
    monkeypatch.setattr(script, 'run', lambda *a, **k: pytest.fail('kørte'))
    write(root, cloud.CONFIG, dict(repo='ejer/lager'))
    assert script.main(['--root', str(root)]) == 0 and 'STATUS: idle' in capsys.readouterr().out
    assert FAILED


def test_the_key_comes_from_github_only_when_there_is_no_file(tmp_path, monkeypatch):
    from fpl_model.data_sources.the_odds_api import local_key
    monkeypatch.setenv('ODDS_API_KEY', 'fra-github')
    assert local_key(tmp_path/'.env') == 'fra-github'
    (tmp_path/'.env').write_text('ODDS_API_KEY=fra-fil\n')
    assert local_key(tmp_path/'.env') == 'fra-fil'
    monkeypatch.setenv('ODDS_API_KEY', '')
    (tmp_path/'.env').unlink()
    with pytest.raises(ValueError):
        local_key(tmp_path/'.env')
