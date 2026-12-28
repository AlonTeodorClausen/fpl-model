"""A clock on this Mac that asks GitHub to start the autopilot every hour from 6 to 23.

GitHub's own schedule skips most starts. macOS runs this one by itself whenever the Mac is
awake, and once right after it wakes; neither the app nor anything else has to be open. It uses
the sign-in the `gh` command already has. The autopilot decides whether there is anything to do.

    .venv/bin/python scripts/mac_clock.py install     (again after moving the project)
    .venv/bin/python scripts/mac_clock.py remove
    .venv/bin/python scripts/mac_clock.py status
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = 'dk.fpllab.autopilot'
HOURS, MINUTE = range(6, 24), 5
# macOS keeps background programs out of the Desktop folder, so the script and its log live here.
FOLDER = Path.home()/'Library/Application Support/FPL Lab'
PLIST = Path.home()/f'Library/LaunchAgents/{NAME}.plist'
RECENT = 50*60  # seconds: another start this close is enough, and GitHub's free minutes are limited

SCRIPT = '''#!/bin/sh
# Written by scripts/mac_clock.py. Asks GitHub to start the autopilot, unless it has just been started.
log="$(dirname "$0")/ur.log"
say() {{ echo "$(date '+%Y-%m-%d %H:%M') $1" >> "$log"; }}
tail -n 400 "$log" > "$log.new" 2>/dev/null && mv "$log.new" "$log"
for try in 1 2 3 4 5 6; do   # the network is a little slow right after the Mac wakes
  last=$({gh} run list --repo {repo} --workflow autopilot.yml --limit 1 --json createdAt -q '.[0].createdAt | fromdate' 2>/dev/null) && break
  sleep 20
done
if [ -z "$last" ]; then say "ingen forbindelse til GitHub"; exit 0; fi
if [ $(( $(date +%s) - last )) -lt {recent} ]; then say "allerede startet for nylig"; exit 0; fi
if {gh} workflow run autopilot.yml --repo {repo} > /dev/null 2>&1; then say "startet"; else say "GitHub sagde nej"; fi
'''


def plist(script):
    return dict(Label=NAME, ProgramArguments=['/bin/sh', str(script)], ProcessType='Background',
                StartCalendarInterval=[dict(Hour=h, Minute=MINUTE) for h in HOURS])


def script_text(repo, gh):
    return SCRIPT.format(repo=repo, gh=f"'{gh}'", recent=RECENT)


def launchctl(*args):
    return subprocess.run(['launchctl', *args], capture_output=True, text=True)


def install():
    repo = json.loads((ROOT/'data/processed/cloud.json').read_text())['repo']
    gh = shutil.which('gh')
    if not gh:
        raise SystemExit('GitHubs program gh mangler.')
    FOLDER.mkdir(parents=True, exist_ok=True)
    script = FOLDER/'start-autopilot.sh'
    script.write_text(script_text(repo, gh))
    script.chmod(0o700)
    PLIST.parent.mkdir(exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(plist(script)))
    launchctl('bootout', f'gui/{os.getuid()}/{NAME}')
    done = launchctl('bootstrap', f'gui/{os.getuid()}', str(PLIST))
    if done.returncode:
        raise SystemExit(f'macOS tog ikke imod uret: {done.stderr.strip()}')
    print('Uret kører.')


def remove():
    launchctl('bootout', f'gui/{os.getuid()}/{NAME}')
    PLIST.unlink(missing_ok=True)
    (FOLDER/'start-autopilot.sh').unlink(missing_ok=True)
    print('Uret er fjernet.')


def status():
    print('Uret kører.' if not launchctl('print', f'gui/{os.getuid()}/{NAME}').returncode else 'Uret er ikke sat op.')
    log = FOLDER/'ur.log'
    print('\n'.join(log.read_text().splitlines()[-10:]) if log.is_file() else 'Det har ikke kørt endnu.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', choices=('install', 'remove', 'status'))
    if sys.platform != 'darwin':
        raise SystemExit('Kun på Mac.')
    dict(install=install, remove=remove, status=status)[parser.parse_args().what]()
