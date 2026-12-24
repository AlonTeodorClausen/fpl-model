"""Shared chart look: one green for the subject, grey for context, Danish numbers, hover everywhere."""
import altair as alt
import streamlit as st

GREEN, GREY, INK, MUTED, GRID = '#1f8a5b', '#a9b5ad', '#1b3328', '#566b5e', '#e2e9e1'
FONT = 'Avenir Next, Helvetica Neue, Arial, sans-serif'
COMMA = "replace(datum.label, '.', ',')"


def show(chart, *, height=260, key=None):
    chart = (chart.properties(height=height, background='transparent', padding=dict(left=0, right=4, top=6, bottom=0))
             .configure(font=FONT).configure_view(stroke=None)
             .configure_axis(labelColor=MUTED, labelFontSize=12, titleColor=MUTED, titleFontSize=12, titleFontWeight='normal',
                             gridColor=GRID, domain=False, ticks=False, labelPadding=8, labelOverlap=True)
             .configure_legend(labelColor=INK, labelFontSize=13, orient='top', title=None, symbolStrokeWidth=3, offset=4))
    st.altair_chart(chart, width='stretch', theme=None, key=key)


def rounds_axis(events):
    """At most eight round names, so they never run together on a phone."""
    events = sorted(events)
    named = events[::-(-len(events)//8)]
    return alt.X('event:O', title=None, axis=alt.Axis(labelAngle=0, grid=False, values=named, labelExpr="'GW'+datum.label"))


def tips(*pairs):
    return [alt.Tooltip(f'{field}:N', title=title) for field, title in pairs]
