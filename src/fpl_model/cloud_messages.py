"""When the autopilot writes to the user, and what. One GitHub issue per round, which GitHub mails.

A round gives a message when the advice is ready, one more if the advice changes and one
from the last run before the deadline. The result follows as a comment, and the issue closes.
"""
from datetime import timedelta
import json
from pathlib import Path
import re
import subprocess

from fpl_model.autopilot import FORECAST_WINDOW, MARKS, danish_time
from fpl_model.label_contracts import utc

FAILED = 'FPL-autopiloten kunne ikke køre'
LAST_RUN = MARKS[-1]  # there is no planned run after this one before the deadline
FOOT = ('\n\n[Lav ændringerne i FPL](https://fantasy.premierleague.com/transfers). Du får besked, hvis rådet '
        'ændrer sig, og når den har regnet for sidste gang før deadline. Senest regnet {}.')


def plan(state, sent, now, window=FORECAST_WINDOW):
    """The writes this run calls for: dicts with do = open, edit, comment or close."""
    actions, rounds = [], sent.get('rounds') or {}
    head, _, body = state['briefing'].partition('\n')
    head = head.lstrip('# ').strip()
    for event in sorted({str(r['event']) for r in state['reviews']}):
        if event in rounds and not rounds[event].get('closed'):
            line = next((x for x in body.splitlines() if x.startswith(f'**GW{event} bagefter:**')), None)
            if line:
                actions.append(dict(do='comment', event=event, body=line))
            actions.append(dict(do='close', event=event))
    event = str(state['next_event'])
    if not state['next_event']:
        return actions
    left = utc(state['deadlines'][event])-now
    if not timedelta(0) < left <= window:
        return actions
    if state['problem'] or not state['forecasts']:
        advice = None
    else:
        main = state['forecasts'][0]
        advice = dict(sell=sorted(main['sell']), buy=sorted(main['buy']), chip=main.get('chip'), captain=main['captain'])
    title, text, last = head, body.strip()+FOOT.format(danish_time(state['finished_at'])), left <= LAST_RUN
    before = rounds.get(event)
    if before is None:
        return [*actions, dict(do='open', event=event, title=title, body=text, advice=advice, last=last)]
    # The comment first: if GitHub fails in between, the next run writes it again instead of never.
    if advice != before.get('advice'):
        actions.append(dict(do='comment', event=event, body=f'**Rådet er ændret.** {title}\n\n{text}'))
    elif last and not before.get('last'):
        actions.append(dict(do='comment', event=event, body=f'**Sidste beregning før deadline: rådet er det samme.** {title}'))
    return [*actions, dict(do='edit', event=event, title=title, body=text, advice=advice, last=last or before.get('last', False))]


class Issues:
    def __init__(self, repo):
        self.repo, self.owner = repo, repo.partition('/')[0]

    def _run(self, *args, body=None):
        done = subprocess.run(['gh', 'issue', *args, '--repo', self.repo, *(['--body-file', '-'] if body is not None else [])],
                              input=body, capture_output=True, text=True, timeout=60)
        if done.returncode:
            raise RuntimeError(f'GitHub: {done.stderr.strip()[:200]}')
        return done.stdout.strip()

    def open(self, title, body):
        # Naming the owner is what makes GitHub send the message.
        url = self._run('create', '--title', title[:250], '--assignee', self.owner, body=f'{body}\n\n@{self.owner}')
        return int(re.search(r'/issues/(\d+)$', url)[1])

    def edit(self, number, title, body):
        self._run('edit', str(number), '--title', title[:250], body=f'{body}\n\n@{self.owner}')

    def comment(self, number, body):
        self._run('comment', str(number), body=f'{body}\n\n@{self.owner}')

    def close(self, number):
        self._run('close', str(number))

    def failures(self):
        rows = json.loads(self._run('list', '--state', 'open', '--limit', '50', '--json', 'number,title'))
        return [r['number'] for r in rows if r['title'] == FAILED]

    def report_failure(self, reason):
        if not self.failures():
            self.open(FAILED, f'{reason}\n\nDen prøver igen ved næste faste tidspunkt. Dit seneste råd gælder stadig, '
                              'men det kan være ældre end de nyeste skader. Beskeden lukker selv, når det virker igen.')


def tell(root, state, issues, now, window=FORECAST_WINDOW):
    """Carry out the plan and remember each step, so a repeated run does not write twice."""
    path = Path(root)/'artifacts/autopilot/messages.json'
    try:
        sent = json.loads(path.read_text())
    except (OSError, ValueError):
        sent = {}
    rounds = sent.setdefault('rounds', {})
    try:
        for number in issues.failures():
            issues.close(number)
        for step in plan(state, sent, now, window):
            event = step['event']
            if step['do'] == 'open':
                rounds[event] = dict(issue=issues.open(step['title'], step['body']), advice=step['advice'], last=step['last'])
            elif step['do'] == 'edit':
                issues.edit(rounds[event]['issue'], step['title'], step['body'])
                rounds[event].update(advice=step['advice'], last=step['last'])
            elif step['do'] == 'comment':
                issues.comment(rounds[event]['issue'], step['body'])
            else:
                issues.close(rounds[event]['issue'])
                rounds[event]['closed'] = True
    finally:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sent, ensure_ascii=False, indent=2)+'\n')
