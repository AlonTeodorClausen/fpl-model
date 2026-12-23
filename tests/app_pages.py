"""Open the app where a test needs it."""
import os

from streamlit.testing.v1 import AppTest


def planner_app(script, **options):
    """The app on Justér, the full planner. Guests have it as their Mit hold."""
    app = AppTest.from_file(script, **options)
    if os.environ.get('FPL_PUBLIC_GUEST_MODE') != '1':
        app.session_state['page'] = 'Justér'
    return app
