"""Open the app where a test needs it."""
import os

from streamlit.testing.v1 import AppTest


def planner_app(script, **options):
    """The app on the full planner with every setting. Guests have it as their Mit hold."""
    app = AppTest.from_file(script, **options)
    if os.environ.get('FPL_PUBLIC_GUEST_MODE') != '1':
        app.query_params['vis'] = 'planlaeg'
    return app


def open_tool(app, name):
    app.query_params['vis'] = name
    return app.run(timeout=30)


def show_page(app, name):
    """Choose one of the pages in the bar at the top."""
    next(w for w in app.segmented_control if w.label == 'Side').set_value(name)
    return app.run(timeout=30)
