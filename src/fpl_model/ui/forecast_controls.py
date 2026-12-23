"""Experimental forecast controls, separated from the everyday team workflow.

Only model v3 (used on Mit hold), the earlier model and attacking+defensive
odds are offered. Retired experiments stay in git history and notes/experiments.md;
saved reports that used them can still be opened.
"""
import streamlit as st

BASELINE = 'Tidligere model'
ATTACK_ODDS = 'Odds til angreb og forsvar · William Hill'
MODEL_V3 = 'Model v3 · bruges på Mit hold'
MODELS = [MODEL_V3, BASELINE, ATTACK_ODDS]


def standard_forecast_settings():
    """What Mit hold uses."""
    from fpl_model.model_evolution import model_v3
    return dict(model='Model v3',experimental=False,set_pieces=False,role_only=False,
        uses_odds=False,evolution=model_v3(),roles=[],odds_scope='defence',set_piece_config=None,
        set_piece_path=None,bonus_config=None,season_prior_config=None,assist_config=None,odds_path=None)


def render_experimental_forecast_controls(data,events,labels,paths,root):
    from fpl_model.ui.my_team import _odds_paths
    settings=standard_forecast_settings()
    model=st.selectbox('Prognosemodel',MODELS)
    settings['model']=model
    if model!=MODEL_V3:
        settings['evolution']=None
    if model==ATTACK_ODDS:
        settings.update(uses_odds=True,odds_scope='attack_and_defence')
        st.info('Odds fordeles som mål- og assistrater efter xG/xA og forventede minutter. Clean sheets og '
                'indkasserede mål bruger også odds. Spilletiden er som i den tidligere model; kampe uden odds '
                'bruger den tidligere model.')
        odds_paths=_odds_paths(root)
        settings['odds_path']=st.selectbox('Gemt odds-snapshot',[None]+odds_paths,index=1 if odds_paths else 0,
            format_func=lambda p:p.name if p else 'Ingen odds · markeret fallback til den tidligere model')
    elif model==BASELINE:
        st.info('Modellen bag rådene indtil GW17. Den gemmes stadig hver runde som sammenligning.')
    else:
        st.info('Spilletiden er lært af to tidligere sæsoner, også for runder længere fremme. Holdenes styrke '
                'måles på xG og justeres for de modstandere, de har mødt.')
        st.caption('Bedre prognoser end den tidligere model i alle 35 runder af 2025/26. '
                   'Se notes/model_v3.md.')
    return settings
