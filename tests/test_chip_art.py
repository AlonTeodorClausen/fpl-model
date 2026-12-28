"""How chips are shown: a drawing for each, the right state on its card, and a pitch of its own."""
from xml.etree import ElementTree

import pytest

from fpl_model.chips import CHIPS, LABELS
from fpl_model.ui import chip_art
from fpl_model.ui.home import pitch_html
from test_chips import ready_profile


def test_every_chip_has_a_drawing_that_reaches_the_page_and_its_own_colours():
    css, theme = chip_art.stylesheet(), (chip_art.ART.parent/'theme.css').read_text()
    for chip in CHIPS:
        assert ElementTree.parse(chip_art.ART/f'{chip}.svg').getroot().tag.endswith('svg')
        assert f'.chip-{chip}{{--chip-art:url("data:image/svg+xml;base64,' in css and f'.chip-{chip} {{ --chip-dark:' in theme
    assert '<' not in css                              # st.html would cut the stylesheet short


def test_the_cards_say_what_is_used_planned_ready_and_new():
    profile = ready_profile()
    first = profile['chip_inventory']['halves']['first']
    for name, event in (('wildcard', 3), ('triple_captain', 7), ('bench_boost', 17)):
        first[name].update(status='used', used_event=event)
    before, after = chip_art.halves(profile, 18, {'19': 'free_hit'})
    assert before == ('Til og med GW19', [('wildcard', 'used', 'Brugt i GW3'), ('free_hit', 'planned', 'Planlagt i GW19'),
                                          ('triple_captain', 'used', 'Brugt i GW7'), ('bench_boost', 'used', 'Brugt i GW17')])
    assert after[0] == 'Fra GW20 til GW38' and {(state, label) for _, state, label in after[1]} == {('later', 'Ny fra GW20')}
    assert dict((c, label) for c, _, label in chip_art.halves(profile, 18)[0][1])['free_hit'] == 'Brug senest GW19'
    only, = chip_art.halves(profile, 20, {'22': 'wildcard'})
    assert only[1][0] == ('wildcard', 'planned', 'Planlagt i GW22') and only[1][1] == ('free_hit', 'ready', 'Brug senest GW38')
    first['free_hit'].update(status='unknown')
    assert ('free_hit', 'unknown', 'Ikke bekræftet') in chip_art.halves(profile, 18)[0][1]
    html = chip_art.cards_html(*reversed(before))
    assert html.count('<li class="chip-card') == 4 and 'chip-free_hit is-planned' in html and 'chip-wildcard is-used' in html


@pytest.mark.parametrize('chip', [None, *CHIPS])
def test_a_round_with_a_chip_gets_its_own_pitch(chip):
    rows = [dict(player_id=i, name=f'Spiller {i}', position=1 if i in (1, 12) else 2 if i < 6 else 3 if i < 10 else 4, xp=4.) for i in range(1, 16)]
    lineup = dict(starters=list(range(1, 12)), bench=[12, 13, 14, 15], captain=9, vice_captain=8)
    html = pitch_html(rows, lineup, media={}, games=lambda pid: ['LIV (H)'], flags={}, event=19, chip=chip)
    assert html.count('class="home-player') == 15
    assert ('chip-banner' in html) == ('chip-pitch' in html) == bool(chip)
    if chip:
        assert f'{LABELS[chip]} i GW19' in html and chip_art.EFFECT[chip] in html
    assert (html.count('Tæller med') == 4) == ('is-boosted' in html) == (chip == 'bench_boost')
    assert ('>3×</b>' in html) == (chip == 'triple_captain')
