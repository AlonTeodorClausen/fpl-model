"""Run the weekly FPL routine if something is due; prints the briefing.

First line is always STATUS: idle | ready | problem | failed.
"""
import argparse
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))

from fpl_model.autopilot import run, saved_entry_id
from fpl_model.cloud import cloud_repo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--team', help='FPL team ID; default is the team saved in the app')
    parser.add_argument('--force', action='store_true', help='Run even if nothing is due')
    args = parser.parse_args(argv)
    if cloud_repo(args.root) and not args.force:
        print('STATUS: idle\nAutopiloten kører på GitHub. Brug --force for at køre den her alligevel.')
        return 0
    entry = args.team or saved_entry_id(args.root)
    if not entry:
        print('STATUS: failed\nIntet gemt hold. Hent det i appen, eller angiv --team.')
        return 1
    try:
        state = run(args.root, entry_id=entry, force=args.force,
                    log=lambda text: print(text, file=sys.stderr, flush=True))
    except Exception as exc:  # an unattended run must always say that it failed
        traceback.print_exc()
        print(f'STATUS: failed\n{type(exc).__name__}: {exc}')
        return 1
    print(f"STATUS: {state['status']}")
    if state['status'] != 'idle':
        print(state['briefing'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
