"""How a chip looks: one drawing and one colour per chip, on cards, banners and the pitch.

st.html removes inline SVG, so the drawings in ui/art reach the page through the stylesheet.
The colours are in theme.css under the same class names.
"""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

from fpl_model.chips import CHIPS, LABELS, normalize_chip_inventory

ART = Path(__file__).with_name('art')
SHORT = {'wildcard': 'Nyt hold uden pointfradrag', 'free_hit': 'Nyt hold i én runde',
         'triple_captain': 'Anføreren tæller tre gange', 'bench_boost': 'Alle 15 spillere tæller'}
EFFECT = {'wildcard': 'Et nyt hold uden pointfradrag, og du beholder det bagefter.',
          'free_hit': 'Et helt nyt hold, kun i denne runde. Bagefter får du dit eget tilbage.',
          'triple_captain': 'Anføreren tæller tre gange i stedet for to.',
          'bench_boost': 'Alle fire på bænken tæller med i denne runde.'}
ICON = {'wildcard': ':material/playing_cards:', 'free_hit': ':material/bolt:',
        'triple_captain': ':material/filter_3:', 'bench_boost': ':material/keyboard_double_arrow_up:'}
HALVES = (('first', 19, 'Til og med GW19'), ('second', 38, 'Fra GW20 til GW38'))


@lru_cache(maxsize=1)
def stylesheet():
    """The drawings as style rules: .chip-free_hit { --chip-art: … }"""
    return ''.join(f'.chip-{name}{{--chip-art:url("data:image/svg+xml;base64,{b64encode((ART/f"{name}.svg").read_bytes()).decode()}")}}' for name in CHIPS)


def art_html():
    """The drawing of the chip named in a class further out. The name is always written beside it."""
    return '<span class="chip-art" aria-hidden="true"></span>'


def round_label(event, chip=None):
    """The text on the button for one round."""
    return f'{ICON[chip]} GW{event} · {LABELS[chip]}' if chip else f'GW{event}'


def banner_html(chip, title, text, css=''):
    return (f'<div class="chip-banner chip-{chip} {css}">{art_html()}<div><strong>{escape(title)}</strong><p>{escape(text)}</p></div></div>')


def halves(profile, event, planned=()):
    """[(title, [(chip, state, label)])] for each half of the season that is not over.

    planned: {round: chip}. States: used, planned, ready, later (the new chips before GW20) and unknown.
    """
    inventory, found = normalize_chip_inventory(profile)['halves'], []
    rounds = {(int(e) > 19, chip): int(e) for e, chip in dict(planned).items()}
    for key, last, title in HALVES:
        if last < event:
            continue
        cards = []
        for chip in CHIPS:
            row, when = inventory[key][chip], rounds.get((key == 'second', chip))
            if row['status'] == 'used':
                state, label = 'used', f"Brugt i GW{row['used_event']}" if row.get('used_event') else 'Brugt'
            elif row['status'] != 'available':
                state, label = 'unknown', 'Ikke bekræftet'
            elif when:
                state, label = 'planned', f'Planlagt i GW{when}'
            elif key == 'second' and event < 20:
                state, label = 'later', 'Ny fra GW20'
            else:
                state, label = 'ready', f'Brug senest GW{last}'
            cards.append((chip, state, label))
        found.append((title, cards))
    return found


def cards_html(cards, title):
    """One card per chip; used chips are grey and stamped."""
    return (f'<ul class="chip-row" aria-label="Chips, {escape(title)}">'
            + ''.join(f'<li class="chip-card chip-{chip} is-{state}">{art_html()}<strong>{LABELS[chip]}</strong>'
                      f'<small>{SHORT[chip]}</small><b>{escape(label)}</b></li>' for chip, state, label in cards)+'</ul>')
