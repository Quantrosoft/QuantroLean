# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Figures: QuantroLean draws no vectorbt plots. plot() methods return a plotly Figure (empty, or with the series
as lines) when plotly is installed, else a stand-in that accepts the usual figure calls and does nothing."""
from __future__ import annotations


class _NoFigure:
    """a figure stand-in: every method call returns the figure itself"""

    def __init__(self):
        self.data = ()
        self.layout = {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self

    def show(self, *a, **k):
        return None


def empty_figure(*series):
    try:
        import plotly.graph_objects as go
    except ImportError:
        return _NoFigure()
    fig = go.Figure()
    for s in series:
        try:
            fig.add_trace(go.Scatter(x=list(s.index), y=list(s.values), name=str(getattr(s, "name", ""))))
        except Exception:  # noqa: BLE001 - a figure that cannot show a series stays empty
            pass
    return fig


class Scatter:
    def __init__(self, *a, **k):
        self.fig = k.get("fig") or empty_figure()

    def __getattr__(self, name):
        return getattr(self.fig, name)


Bar = Histogram = Box = Heatmap = Volume = Gauge = Scatter
