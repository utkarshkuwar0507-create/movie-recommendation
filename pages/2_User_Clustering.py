import pandas as pd
import streamlit as st

from src.clustering import cluster_profile
from src.dashboard import catalog_models, cluster_count, configure, data, film_table
from src.visualization import bars, pca_chart

configure("User Clustering")
st.title("User Clustering")
ratings, movies = data()
matrix, _, models, diagnostics, projection = catalog_models(ratings, movies)
count = cluster_count(diagnostics)
best = diagnostics["Silhouette"].idxmax()
st.caption(f"Highest silhouette among the tested values: {best} clusters. "
           "Higher silhouette indicates better-separated groups.")
with st.expander("Compare cluster counts"):
    left, right = st.columns(2)
    left.line_chart(diagnostics["Inertia"])
    right.line_chart(diagnostics["Silhouette"])
    st.dataframe(diagnostics.style.format("{:.3f}"), width="stretch")

membership = pd.Series(models[count].labels_ + 1, index=matrix.index, name="Cluster")
points = projection.assign(Cluster=membership.astype(str), User=matrix.index)
left, right = st.columns([3, 1.25])
with left.container(border=True):
    st.plotly_chart(pca_chart(points))
with right.container(border=True):
    active = membership.value_counts().sort_index().rename_axis("Cluster").reset_index(name="Users")
    active["Cluster"] = active["Cluster"].astype(str)
    st.plotly_chart(bars(active, "Users", "Cluster", "Cluster sizes", horizontal=True))
st.caption("PCA shows a 2D view. K-Means uses the full normalized rating vectors.")

summary = []
profiles = {}
for cluster in sorted(membership.unique()):
    group, films, genres = cluster_profile(ratings, movies, membership, cluster)
    profiles[cluster] = films
    summary.append({"Cluster": str(cluster), "Users": int(membership.eq(cluster).sum()),
                    "Average rating": group["rating"].mean(),
                    "Top genres (4–5 stars)": ", ".join(genres.head(3).index)})
stats = pd.DataFrame(summary)
left, right = st.columns(2)
left.dataframe(points[["User", "PC 1", "PC 2", "Cluster"]], hide_index=True, width="stretch")
right.plotly_chart(bars(stats, "Cluster", "Average rating", "Mean rating by cluster"))
st.dataframe(stats.style.format({"Average rating": "{:.2f}"}), hide_index=True,
             width="stretch")

st.subheader("Movie preferences")
cluster = st.selectbox("Inspect a cluster", list(profiles))
films = profiles[cluster]
minimum = min(10, int(films["size"].max()))
st.caption(f"Highest average ratings in cluster {cluster} among films with "
           f"at least {minimum} cluster ratings.")
film_table(films.loc[films["size"].ge(minimum)].nlargest(10, ["mean", "size"])
           .rename(columns={"size": "Ratings", "mean": "Average"}))


