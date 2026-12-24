"""The user's own choices in the app, shared with the autopilot. Kept locally."""
import json
import os
from pathlib import Path


def _path(root):
    return Path(root)/'data/processed/preferences.json'


def use_odds(root):
    """Whether Mit hold and the briefing lead with the forecast that counts betting odds."""
    try:
        return json.loads(_path(root).read_text()).get('use_odds') is True
    except (OSError, ValueError, AttributeError):
        return False


def set_use_odds(root, value):
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(path.name+'.tmp')
    staged.write_text(json.dumps(dict(use_odds=bool(value)))+'\n')
    os.replace(staged, path)
