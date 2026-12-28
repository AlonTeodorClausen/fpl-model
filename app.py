"""FPL Lab: the team, how it is going, and how it works. The tools behind them have no menu item."""
from pathlib import Path
import runpy
import sys
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'src'))
st.set_page_config(page_title='FPL Lab', page_icon='⚽', layout='wide')
from fpl_model.ui.navigation import back_bar, current_tool, navigation
from fpl_model.ui.presentation import apply_theme
from fpl_model.ui.guest_state import guest_mode
apply_theme()
guest = guest_mode()
tool = None if guest else current_tool()
if not guest:
    from fpl_model.ui.cloud_files import fetch_latest
    fetch_latest(ROOT)
page = back_bar(tool) if tool else navigation(guest)
if tool == 'analyse':
    view=st.sidebar.radio('Analysevisning',['Prognoser og evaluering','Transferlaboratorium'])
    if view=='Transferlaboratorium':
        from fpl_model.ui.my_team import render
        render(experimental_mode=True)
    else:
        runpy.run_path(str(ROOT/'src/fpl_model/ui/experiments.py'))
elif tool == 'juster':
    from fpl_model.ui.adjust import render
    render()
elif tool == 'planlaeg' or (guest and page == 'Mit hold'):
    # Guests have no saved advice, so their Mit hold is the full planner.
    from fpl_model.ui.my_team import render
    render()
elif tool == 'langplan':
    from fpl_model.ui.long_plan import render
    render()
elif tool == 'sammenlign':
    from fpl_model.ui.compare import render
    render()
elif page == 'Mit hold':
    from fpl_model.ui.home import render
    render()
elif page == 'Udvikling':
    from fpl_model.ui.progress import render
    render()
else:
    from fpl_model.ui.documentation import render
    render()
