"""Interactive, dark-theme figures used by the dashboard."""
import plotly.express as px

COLORS = ["#a581f4", "#55d9a0", "#ffbd73", "#ed9abc", "#75c3ff",
          "#b7e583", "#d2a1ff", "#ffc3ae"]


def style(figure):
    return figure.update_layout(
        template="plotly_dark", paper_bgcolor="#1b1e24", plot_bgcolor="#171a1f",
        font_color="#e8eef9", margin=dict(l=12, r=12, t=48, b=12),
        legend_title_text=None,
    )


def bars(data, x, y, title, horizontal=False):
    fig = px.bar(data, x=x, y=y, title=title, color_discrete_sequence=COLORS,
                 orientation="h" if horizontal else "v")
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return style(fig)


def pca_chart(data):
    return style(px.scatter(
        data, x="PC 1", y="PC 2", color="Cluster", hover_name="User",
        title="User preferences in two principal components",
        color_discrete_sequence=COLORS,
    ).update_traces(marker=dict(size=7, opacity=0.75)))


def comparison(metrics, columns, title):
    long = metrics[columns].reset_index().melt(id_vars="Method", var_name="Metric",
                                              value_name="Value")
    return style(px.bar(long, x="Metric", y="Value", color="Method", barmode="group",
                        title=title, color_discrete_sequence=COLORS))

