import streamlit as st

from config import GENRES
from src.dashboard import configure, data, film_stats, film_table
from src.visualization import bars

configure("Dataset Explorer")
st.title("Dataset Explorer")
ratings, movies = data()
films = film_stats(ratings, movies)

left, right = st.columns([2, 1])
query = left.text_input("Search by movie title")
genres = right.multiselect("Genres (match any)", GENRES)
matches = films.loc[films["title"].str.contains(query.strip(), case=False, regex=False)]
if genres:
    matches = matches.loc[matches["genres"].map(
        lambda value: bool(set(value.split(" | ")).intersection(genres))
    )]
st.caption(f"{len(matches):,} matching films")
if matches.empty:
    st.info("No titles match your search and genre filters.")
else:
    film_table(matches)

st.subheader("Across the full catalog")
distribution = ratings["rating"].value_counts().sort_index().rename_axis("Stars")
distribution = distribution.rename("Ratings").reset_index()
by_genre = ratings.join(movies["genres"], on="movie_id")["genres"]
by_genre = by_genre.str.split(" | ", regex=False).explode().value_counts().head(19)
by_genre = by_genre.rename_axis("Genre").rename("Ratings").reset_index()
left, right = st.columns(2)
left.plotly_chart(bars(distribution, "Stars", "Ratings", "Rating distribution"))
right.plotly_chart(bars(by_genre, "Ratings", "Genre", "Genre popularity", True))
st.caption("A rating counts once for each genre assigned to its movie.")

left, right = st.columns(2)
popular = films.nlargest(10, "Ratings").rename(columns={"title": "Movie"})
highest = films.loc[films["Ratings"].ge(30)].nlargest(10, ["Average", "Ratings"])
highest = highest.rename(columns={"title": "Movie"})
left.plotly_chart(bars(popular, "Ratings", "Movie", "Top 10 most-rated movies", True))
right.plotly_chart(bars(highest, "Average", "Movie",
                        "Top 10 highest-rated movies · 30+ ratings", True))
