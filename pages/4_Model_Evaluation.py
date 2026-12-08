import plotly.express as px
import streamlit as st

from src.dashboard import configure, data, evaluation
from src.visualization import comparison, style

configure("Model Evaluation")
st.title("Model Evaluation")
_, movies = data()
k = st.selectbox("Ranking cutoff K", [5, 10, 20], index=1)
try:
    metrics, clusters, users, train_size, test_size = evaluation(movies, k)
except (RuntimeError, OSError, ValueError) as exc:
    st.error(f"Evaluation could not run. {exc}")
    st.stop()
st.caption(f"GroupLens u1 split · {train_size:,} training ratings · "
           f"{test_size:,} test ratings · {clusters} clusters selected on training data")
hybrid = metrics.loc["Hybrid"]
for column, (name, value) in zip(st.columns(len(hybrid)), hybrid.items()):
    column.metric(name, f"{value:.3f}")

st.dataframe(metrics.style.format("{:.4f}"), width="stretch")
precision = f"Precision@{k}"
recall = f"Recall@{k}"
f1 = f"F1@{k}"
st.write(
    f"Lowest RMSE: **{metrics['RMSE'].idxmin()}**. "
    f"Highest {precision}: **{metrics[precision].idxmax()}**. "
    f"Highest {recall}: **{metrics[recall].idxmax()}**. "
    f"Highest {f1}: **{metrics[f1].idxmax()}**."
)
with st.container(key="evaluation-board"):
    left, middle, right = st.columns(3)
    charts = (
        (left, comparison(metrics, ["RMSE", "MAE"], "Prediction error ↓")),
        (middle, comparison(metrics, [precision, recall, f1], "Top-K retrieval ↑")),
        (right, style(px.imshow(metrics[list(metrics.columns[2:])], text_auto=".3f",
                                 aspect="auto", color_continuous_scale="Blues",
                                 title="Ranking metrics by method"))),
    )
    for column, chart in charts:
        with column.container(border=True):
            chart.update_layout(height=290, colorway=["#f59958", "#68b7f7", "#ffd099", "#badfff"])
            if chart.data[0].type == "bar":
                for index, trace in enumerate(chart.data):
                    trace.marker.color = chart.layout.colorway[index]
                chart.update_layout(legend=dict(orientation="h", y=-.22))
            st.plotly_chart(chart)

st.markdown(f"""
RMSE and MAE measure how far predictions are from the held-out star ratings.
RMSE penalizes larger errors more heavily.

Precision@{k} is the fraction of the top {k} suggestions that match held-out
4–5-star movies. Recall@{k} is the share of those held-out favorites the system
retrieves. F1@{k} balances precision and recall per user. The dashboard averages
ranking metrics across {users:,} users with at least one held-out favorite.

The candidate set contains every movie with a training rating that the user did
not rate in training. Unlabeled movies cannot count as hits, so the ranking
metrics measure recovery of known favorites from a sparse catalog.
""")

