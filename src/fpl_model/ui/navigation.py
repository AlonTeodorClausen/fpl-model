"""Three pages in a bar at the top, visible on a phone too. Tools open from a link and lead back."""
import streamlit as st

PAGES = ('Mit hold', 'Udvikling', 'Dokumentation')
# ?vis=... opens a tool. Justér, langplan and sammenlign are linked from Mit hold, and planlaeg (every setting) from
# Justér; analyse is only for model work.
TOOLS = ('juster', 'planlaeg', 'langplan', 'sammenlign', 'analyse')


def current_tool():
    asked = st.query_params.get('vis')
    if asked in TOOLS:
        return asked
    # A player link inside the planner reloads the app without its own address.
    return 'planlaeg' if 'player_id' in st.query_params else None


def open_tool(name):
    st.query_params['vis'] = name


def close_tool():
    for key in ('vis', 'player_id', 'gw', 'spiller'):
        st.query_params.pop(key, None)


def _brand():
    st.html('<div class="lab-brand">FPL<span>/</span>LAB</div>', width='content')


def navigation(guest=False):
    pages = [p for p in PAGES if not guest or p != 'Udvikling']
    with st.container(horizontal=True, horizontal_alignment='distribute', vertical_alignment='center', key='lab_nav'):
        _brand()
        return st.segmented_control('Side', pages, default=pages[0], required=True, key='side',
                                    bind='query-params', label_visibility='collapsed')


def back_bar(tool):
    with st.container(horizontal=True, horizontal_alignment='distribute', vertical_alignment='center', key='lab_nav'):
        _brand()
        st.button('Tilbage til Mit hold', icon=':material/arrow_back:', on_click=close_tool)
    return tool
