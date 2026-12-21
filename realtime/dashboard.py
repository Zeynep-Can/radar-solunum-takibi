"""Web panosu (K13): Pi'de Dash sunucusu, laptop/telefondan http://<pi-ip>:8050 ile izlenir.

Panoda: durum, sınıf etiketi, nefes/dk, son 20 sn göğüs hareketi, nefes/dk geçmişi,
intra/inter skorları, kare kaybı/gecikme/doygunluk sayaçları ve işleme gecikmesi.
Yenileme: 1 sn (dcc.Interval).
"""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from config import DEFAULT

STATE_TR = {
    "NO_PRESENCE": "Kimse yok",
    "DETERMINE_DISTANCE": "Kişi bulundu, mesafe belirleniyor",
    "ESTIMATE_BREATHING": "Solunum ölçülüyor",
    "MOVING": "Hareket var, ölçüm durdu",
}


def build_app(shared) -> Dash:
    app = Dash(__name__, title="Radar Solunum")
    card = {"padding": "12px 18px", "border": "1px solid #ddd", "borderRadius": "10px", "minWidth": "180px"}
    app.layout = html.Div(style={"fontFamily": "sans-serif", "maxWidth": "1100px", "margin": "auto"}, children=[
        html.H2("Radar ile Temassız Solunum Takibi"),
        html.Div(style={"display": "flex", "gap": "12px", "flexWrap": "wrap"}, children=[
            html.Div([html.Div("Durum"), html.H3(id="state")], style=card),
            html.Div([html.Div("Sınıf"), html.H3(id="label")], style=card),
            html.Div([html.Div("Nefes/dk"), html.H1(id="bpm")], style=card),
            html.Div([html.Div("Göğüs segmenti"), html.H3(id="segment")], style=card),
        ]),
        dcc.Graph(id="disp", style={"height": "260px"}),
        dcc.Graph(id="bpmhist", style={"height": "220px"}),
        dcc.Graph(id="scores", style={"height": "220px"}),
        html.Pre(id="health", style={"background": "#f6f6f6", "padding": "8px"}),
        dcc.Interval(id="tick", interval=1000),
    ])

    @app.callback(
        [Output("state", "children"), Output("label", "children"), Output("bpm", "children"),
         Output("segment", "children"), Output("disp", "figure"), Output("bpmhist", "figure"),
         Output("scores", "figure"), Output("health", "children")],
        Input("tick", "n_intervals"))
    def refresh(_):
        s = shared.snapshot()
        fs = DEFAULT.radar.frame_rate_hz
        d = np.asarray(s["displacement"])
        f1 = go.Figure(go.Scatter(x=np.arange(len(d)) / fs, y=d, mode="lines"))
        f1.update_layout(title="Göğüs hareketi (son pencere, mm)", margin=dict(t=40, b=30, l=40, r=10))
        bh = s["bpm_history"]
        f2 = go.Figure(go.Scatter(x=[a for a, _ in bh], y=[b for _, b in bh], mode="lines+markers"))
        f2.update_layout(title="Nefes/dk geçmişi", margin=dict(t=40, b=30, l=40, r=10))
        sc = s["score_history"]
        f3 = go.Figure([go.Scatter(x=[a for a, _, _ in sc], y=[b for _, b, _ in sc], name="intra (hızlı)"),
                        go.Scatter(x=[a for a, _, _ in sc], y=[c for _, _, c in sc], name="inter (yavaş)")])
        f3.update_layout(title="Varlık skorları", margin=dict(t=40, b=30, l=40, r=10))
        n = max(s["frames"], 1)
        health = (f"kare={s['frames']}  kayıp={s['dropped']} (%{100 * s['dropped'] / n:.2f})  "
                  f"gecikmeli={s['delayed']}  doygun={s['saturated']}  işleme gecikmesi={s['latency_ms']:.1f} ms")
        bpm = "–" if s["bpm"] is None else f"{s['bpm']:.1f}"
        return (STATE_TR.get(s["state"], s["state"]), s["label"], bpm, s["segment_m"], f1, f2, f3, health)

    return app
