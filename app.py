"""FPL Lab: the answer first; the tools behind it on their own pages."""
from pathlib import Path
import runpy
import sys
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'src'))
st.set_page_config(page_title='FPL Lab · Mit hold', page_icon='⚽', layout='wide')
from fpl_model.ui.presentation import apply_theme
from fpl_model.ui.guest_state import guest_mode
apply_theme()
with st.sidebar:
    st.html('<div class="lab-brand">FPL<span> / </span>LAB</div>')
    st.caption('DIT HOLD. DIN NÆSTE BESLUTNING.')
guest = guest_mode()
# Guests have no saved advice, so their Mit hold is the full planner.
pages = ['Mit hold', 'Model'] if guest else ['Mit hold', 'Justér', 'Model', 'Analyse og eksperimenter']
if 'page' not in st.session_state and not guest and 'player_id' in st.query_params:
    st.session_state['page'] = 'Justér'  # a player link reloads the app; the forecast is shown there
page = st.sidebar.radio('Side', pages, key='page')
if page == 'Mit hold' and not guest:
    from fpl_model.ui.home import render
    render()
elif page in ('Mit hold', 'Justér'):
    from fpl_model.ui.my_team import render
    render()
elif page == 'Model':
    from fpl_model.ui.model_guide import render
    render()
else:
    view=st.sidebar.radio('Analysevisning',['Prognoser og evaluering','Transferlaboratorium'])
    if view=='Transferlaboratorium':
        from fpl_model.ui.my_team import render
        render(experimental_mode=True)
    else:
        runpy.run_path(str(ROOT/'src/fpl_model/ui/experiments.py'))
