"""Experimental forecast controls, separated from the everyday team workflow.

Only models v6, v5, v4 and v3 with and without odds, the earlier model and the earlier
odds model are offered. Retired experiments stay in git history and notes/experiments.md;
saved reports that used them can still be opened.
"""
import streamlit as st

BASELINE = 'Tidligere model'
ATTACK_ODDS = 'Odds til angreb og forsvar · William Hill'
MODEL_V4 = 'Model v4 · bruges på Mit hold'
MODEL_V4_ODDS = 'Model v4 med odds'
MODEL_V6 = 'Model v6 · på prøve'
MODEL_V6_ODDS = 'Model v6 med odds · på prøve'
MODEL_V5 = 'Model v5 · på prøve'
MODEL_V5_ODDS = 'Model v5 med odds · på prøve'
MODEL_V3 = 'Model v3'
MODEL_V3_ODDS = 'Model v3 med odds'
MODELS = [MODEL_V4, MODEL_V4_ODDS, MODEL_V6, MODEL_V6_ODDS, MODEL_V5, MODEL_V5_ODDS, MODEL_V3, MODEL_V3_ODDS, BASELINE, ATTACK_ODDS]


def standard_forecast_settings(root=None):
    """What Mit hold uses, with odds if the user has chosen that there."""
    from fpl_model.preferences import use_odds
    from fpl_model.model_evolution import model_v4
    return dict(model='Model v4',experimental=False,set_pieces=False,role_only=False,
        blend_odds=root is not None and use_odds(root),uses_odds=False,evolution=model_v4(),roles=[],odds_scope='defence',set_piece_config=None,
        set_piece_path=None,bonus_config=None,season_prior_config=None,assist_config=None,odds_path=None)


def render_experimental_forecast_controls(data,events,labels,paths,root):
    from fpl_model.ui.my_team import _odds_paths
    settings=standard_forecast_settings()
    model=st.selectbox('Prognosemodel',MODELS)
    settings['model']=model
    if model in (MODEL_V6,MODEL_V6_ODDS):
        from fpl_model.model_evolution import model_v6
        settings['evolution']=model_v6()
    elif model in (MODEL_V5,MODEL_V5_ODDS):
        from fpl_model.model_evolution import model_v5
        settings['evolution']=model_v5()
    elif model in (MODEL_V3,MODEL_V3_ODDS):
        from fpl_model.model_evolution import model_v3
        settings['evolution']=model_v3()
    elif model in (BASELINE,ATTACK_ODDS):
        settings['evolution']=None
    if model==ATTACK_ODDS:
        settings.update(uses_odds=True,odds_scope='attack_and_defence')
        st.info('Odds fordeles som mål- og assistrater efter xG/xA og forventede minutter. Clean sheets og '
                'indkasserede mål bruger også odds. Spilletiden er som i den tidligere model; kampe uden odds '
                'bruger den tidligere model.')
        odds_paths=_odds_paths(root)
        settings['odds_path']=st.selectbox('Gemt odds-snapshot',[None]+odds_paths,index=1 if odds_paths else 0,
            format_func=lambda p:p.name if p else 'Ingen odds · markeret fallback til den tidligere model')
    elif model in (MODEL_V6_ODDS,MODEL_V5_ODDS,MODEL_V4_ODDS,MODEL_V3_ODDS):
        settings['blend_odds']=True
        st.info('Holdenes forventede mål er halvt modellens og halvt bookmakernes. Spilletiden er den samme.')
    elif model==BASELINE:
        st.info('Modellen bag rådene indtil GW17. Den gemmes stadig hver runde som sammenligning.')
    elif model==MODEL_V6:
        st.info('Som v5, men spilletiden i næste runde ser også på, hvem andre køber og sælger. Pointfordelingen justeres en smule til sidst.')
        st.caption('Se notes/model_search.md for test og resultat.')
    elif model==MODEL_V5:
        st.info('Som v4, men spilletiden er lært af kampene og FPL\'s skadesstatus på én gang. Spillere, der vender tilbage, får en rimelig chance.')
        st.caption('Bedre prognoser end v4 i alle 35 runder af 2025/26, men ikke flere transferpoint. Se notes/model_v5.md.')
    elif model==MODEL_V4:
        st.info('Lært af fire sæsoner: spilletid, mål, assists og bonus. Pointfordelingen regnes ud i stedet for at blive trukket.')
        st.caption('Bedre prognoser end v3 i 30 af 35 runder af 2025/26 og i 11 af 13 runder i denne sæson. Se notes/model_v4.md.')
    else:
        st.info('Spilletiden er lært af to tidligere sæsoner, også for runder længere fremme. Holdenes styrke '
                'måles på xG og justeres for de modstandere, de har mødt.')
        st.caption('Bedre prognoser end den tidligere model i alle 35 runder af 2025/26. '
                   'Se notes/model_v3.md.')
    return settings
