"""Keeps this Mac's files in step with the autopilot on GitHub while the app is open."""
import streamlit as st

from fpl_model.cloud import sync, sync_due


def fetch_latest(root):
    if sync_due(root):
        with st.spinner('Henter det nyeste fra autopiloten …'):
            sync(root)
