"""One autopilot run on GitHub: fetch the saved files, run what is due, write to the user, save."""
import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))

from fpl_model.autopilot import run, saved_entry_id
from fpl_model.cloud import Store, restore, save
from fpl_model.cloud_messages import Issues, tell


def main(argv=None, *, root=ROOT, store=None, issues=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force', action='store_true', help='Run even if nothing is due')
    parser.add_argument('--message', action='store_true', help='Write to the user even if the deadline is far away')
    args = parser.parse_args(argv)
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    store, issues = store or Store(repo), issues or Issues(repo)
    log = lambda text: print(text, flush=True)
    try:
        used = restore(root, store)
        state = run(root, entry_id=saved_entry_id(root), force=args.force, log=log)
    except Exception as exc:
        traceback.print_exc()
        issues.report_failure(f'Fejlen var: {type(exc).__name__}.')
        return 1
    if state['status'] == 'idle':
        log('Intet at gøre.')
        return 0
    log(state['briefing'])
    unsent = None
    try:
        tell(root, state, issues, datetime.now(timezone.utc), **(dict(window=timedelta(days=30)) if args.message else {}))
    except Exception as exc:  # the forecasts are saved even if the message could not be sent
        unsent = exc
    log(f'Gemt: {save(root, store, used)}')
    if unsent is not None:
        raise unsent
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
