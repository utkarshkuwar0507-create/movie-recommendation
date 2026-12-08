import pandas as pd
import streamlit as st

from src.dashboard import catalog_engine, catalog_models, configure, data

configure("Movie Recommendations")
st.title("Movie Recommendations")
ratings, movies = data()
_, _, _, diagnostics, _ = catalog_models(ratings, movies)
count = st.session_state.get("active_clusters", int(diagnostics["Silhouette"].idxmax()))
engine = catalog_engine(ratings, movies, count)
user_id = st.selectbox("User ID", engine.users.tolist())
history = ratings.loc[ratings["user_id"].eq(user_id)].join(movies, on="movie_id")
left, middle, right = st.columns(3)
left.metric("User cluster", f"{engine.membership.loc[user_id]} of {count}")
middle.metric("Movies rated", len(history))
right.metric("Mean rating", f"{history['rating'].mean():.2f} / 5")

with st.expander("Rating history"):
    history = history.sort_values("timestamp", ascending=False).copy()
    timestamp = history["timestamp"].where(history["timestamp"].gt(0))
    history["Date"] = pd.to_datetime(timestamp, unit="s", utc=True, errors="coerce").dt.date
    st.dataframe(history.rename(columns={"title": "Movie", "genres": "Genres",
                                         "rating": "Rating"})[
        ["Movie", "Genres", "Rating", "Date"]
    ], hide_index=True, width="stretch")

st.subheader("Top 10 unseen movies")
st.caption("Hybrid score out of 5 · 65% similar-user estimate, 35% cluster estimate")
results = engine.recommend(user_id)
if results.empty:
    st.info("This user has rated every movie with rating evidence.")
else:
    for rank, movie in enumerate(results.itertuples(), start=1):
        with st.container(border=True):
            title, score = st.columns([4, 1])
            title.markdown(f"**{rank}. {movie.title}**")
            title.caption(movie.genres)
            score.markdown(f"**{movie.score:.2f}** / 5")
            st.write(movie.explanation)
