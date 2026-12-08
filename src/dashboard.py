"""Shared cached inputs and model resources for Streamlit pages."""
import streamlit as st

from config import ROOT, CLUSTER_COUNTS
from src.clustering import fit_candidates, project_users
from src.data_loader import load_dataset, load_split
from src.evaluation import evaluate
from src.preprocessing import rating_features, rating_matrix
from src.recommendation import Recommender


def configure(title):
    st.set_page_config(page_title=f"{title} · CineScope", page_icon="🎬", layout="wide", initial_sidebar_state="collapsed")
    st.markdown((ROOT / "assets" / "style.css").read_text(), unsafe_allow_html=True)
    if title not in {"Find a movie", "Personalized Recommendations"}:
        st.page_link("app.py", label="Find a movie", icon=":material/arrow_back:")


@st.cache_data(show_spinner="Loading MovieLens 100K…")
def cached_data():
    return load_dataset()


def data():
    try:
        return cached_data()
    except (RuntimeError, OSError, ValueError) as exc:
        st.error(str(exc))
        if st.button("Retry loading MovieLens"):
            cached_data.clear()
            st.rerun()
        st.stop()


@st.cache_resource(show_spinner="Fitting K-Means models and projecting users…")
def catalog_models(ratings, movies):
    matrix = rating_matrix(ratings, movies.index)
    features = rating_features(matrix)
    models, diagnostics = fit_candidates(features, CLUSTER_COUNTS)
    projection = project_users(features, matrix.index)
    return matrix, features, models, diagnostics, projection


def cluster_count(diagnostics):
    best = int(diagnostics["Silhouette"].idxmax())
    stored = st.session_state.get("active_clusters", best)
    count = st.selectbox("Number of clusters", list(CLUSTER_COUNTS),
                         index=list(CLUSTER_COUNTS).index(stored),
                         key="cluster_picker")
    st.session_state["active_clusters"] = count
    return count


@st.cache_resource(show_spinner="Building the recommendation model…", max_entries=7)
def catalog_engine(ratings, movies, count):
    matrix, features, models, _, _ = catalog_models(ratings, movies)
    return Recommender(matrix, features, models[count].labels_, movies)


@st.cache_data(show_spinner="Fitting on training data and scoring the holdout…")
def evaluation(movies, k):
    train, test = load_split(movies)
    metrics, count, users = evaluate(train, test, movies, k)
    return metrics, count, users, len(train), len(test)


def film_stats(ratings, movies):
    totals = ratings.groupby("movie_id").agg(
        Ratings=("rating", "size"), Average=("rating", "mean")
    )
    return movies.join(totals).fillna({"Ratings": 0}).astype({"Ratings": int})


def film_table(frame):
    st.dataframe(frame.rename(columns={"title": "Movie", "genres": "Genres"}),
                 hide_index=True, width="stretch", column_config={
                     "Average": st.column_config.NumberColumn(format="%.2f")
                 })



