"""The Mac's clock asks once an hour, and its script is valid for the shell macOS uses."""
import plistlib
import subprocess
import sys

import pytest

from scripts import mac_clock


def test_the_clock_asks_every_hour_of_the_day():
    entry = plistlib.loads(plistlib.dumps(mac_clock.plist('/x/start.sh')))
    assert [t['Hour'] for t in entry['StartCalendarInterval']] == list(range(6, 24))
    assert entry['ProgramArguments'] == ['/bin/sh', '/x/start.sh']


@pytest.mark.skipif(sys.platform == 'win32', reason='needs sh and date')
@pytest.mark.parametrize('age,expected,started', [(9999, 'startet', True), (60, 'allerede startet for nylig', False), (None, 'ingen forbindelse', False)])
def test_the_script_starts_unless_a_run_is_recent(tmp_path, age, expected, started):
    answer = 'exit 1' if age is None else f'echo $(( $(date +%s) - {age} ))'
    gh = tmp_path/'gh'
    gh.write_text(f'#!/bin/sh\nif [ "$1" = run ]; then {answer}; else echo "$@" >> "{tmp_path}/started"; fi\n')
    gh.chmod(0o700)
    script = tmp_path/'start.sh'
    script.write_text(mac_clock.script_text('ejer/navn', str(gh)).replace('sleep 20', 'true'))
    subprocess.run(['/bin/sh', str(script)], check=True)
    assert expected in (tmp_path/'ur.log').read_text()
    assert (tmp_path/'started').exists() == started
    if started:
        assert (tmp_path/'started').read_text() == 'workflow run autopilot.yml --repo ejer/navn\n'
