"""Reusable Plotly visualization builders for JobScope.

Chart implementations will be added once the analytical layer and dashboard
requirements are ready for Phase 4.
"""

import pandas as pd
import plotly.graph_objects as go


def build_placeholder_figure(title: str = "JobScope Visualization") -> go.Figure:
    """Return an empty Plotly figure scaffold."""
    fig = go.Figure()
    fig.update_layout(title=title)
    return fig

