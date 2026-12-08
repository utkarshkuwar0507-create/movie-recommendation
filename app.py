"""Preference-first entry point for CineScope."""
import re

import streamlit as st

from src.cinema_ui import LIBRARY, PREFERENCES, PROFILE, RESULTS, films, poster_markup, profile, save, values
from src.dashboard import configure
from src.preferences import recommend
from src.trending import poster_rail, trending_catalog

STARTERS = (
    "Toy Story (1995)", "Star Wars (1977)", "Fargo (1996)",
    "Jurassic Park (1993)", "Contact (1997)", "Princess Bride, The (1987)",
)

configure("Find a movie")
catalogue = films()
saved = profile()
by_title = {film["title"]: film for film in catalogue}
starters = [by_title[title] for title in STARTERS if title in by_title]
starter_ids = {film["id"] for film in starters}
other_titles = {film["id"]: film["title"] for film in sorted(catalogue, key=lambda film: film["title"].casefold())
                if film["id"] not in starter_ids}
favorites = set(saved.get("favorites", []))
available_genres = [genre for genre in values(catalogue, "genres") if genre != "Unknown"]

with st.container(key="home-masthead"):
    brand, search, browse, watchlist = st.columns([2.4, 1, 1.2, 1])
    brand.markdown('<p class="home-wordmark">CineScope</p>', unsafe_allow_html=True)
    search.markdown('<a class="home-search-link" href="#preferences">Search titles</a>', unsafe_allow_html=True)
    browse.page_link(LIBRARY, label="Browse movies")
    watchlist.page_link(PROFILE, label="Watchlist")

with st.container(key="home-feature"):
    st.markdown('<p class="home-feature-kicker">Featured film · 2009</p>', unsafe_allow_html=True)
    st.title("Find a movie")
    st.caption("Get recommendations from the movies and genres you love.")
    st.markdown(
        '<div class="home-feature-actions">'
        '<a class="home-primary-action" href="#preferences">Pick your favorites</a>'
        '<a class="home-secondary-action" href="#trending">Explore the catalog</a>'
        '</div><p class="home-feature-credit">Avatar <span>2009</span></p>',
        unsafe_allow_html=True,
    )

with st.form("movie_preferences", border=False):
    st.subheader("Your preferences", anchor="preferences")
    others = st.multiselect("Find more favorites", list(other_titles),
                           default=[movie for movie in other_titles if movie in favorites],
                           format_func=other_titles.__getitem__, placeholder="Search for a movie")
    with st.container(key="favorite-picks"):
        picks = []
        for column, film in zip(st.columns(len(starters) or 1), starters):
            with column:
                st.markdown(poster_markup(film, "favorite-poster"), unsafe_allow_html=True)
                title = re.sub(r"\s+\(\d{4}\)$", "", film["title"]).replace("Princess Bride, The", "The Princess Bride")
                if st.checkbox(title, value=film["id"] in favorites, key=f"start-{film['id']}"):
                    picks.append(film["id"])
    genres = st.pills("Genres you want to watch", available_genres, selection_mode="multi",
                      default=[genre for genre in saved.get("genres", []) if genre in available_genres])
    submitted = st.form_submit_button("Show my recommendations", type="primary")

if submitted:
    favorites = picks + others
    if not (favorites or genres):
        st.error("Choose at least one favorite movie or genre.")
    elif set(genres).intersection(saved.get("exclude_genres", [])) or set(favorites).intersection(saved.get("disliked", [])):
        st.error("A pick conflicts with a saved exclusion. Update your advanced preferences or change the pick.")
    else:
        save({**saved, "genres": genres, "favorites": favorites, "order": "Best match"})
        st.session_state.pop("similar_movie", None)
        st.session_state.recommendation_offset = 0
        st.switch_page(RESULTS)

with st.container(key="trending-collection"):
    trending_catalog(catalogue)
    st.subheader("Browse by genre")
    spotlights = ["Action", "Comedy", "Drama", "Animation", "Sci-Fi", "Thriller"]
    genre = st.pills("Catalog genre", [name for name in spotlights if name in available_genres],
                     default=next((name for name in spotlights if name in available_genres), None),
                     label_visibility="collapsed")
    if genre:
        discoverable = [film for film in catalogue if film.get("tmdb_id") or film.get("imdb_id")]
        movies, _ = recommend(discoverable, {"genres": [genre], "limit": 12})
        if movies:
            poster_rail(movies, f"{genre} movies")
        else:
            st.caption("No linked titles are available in this genre.")

st.divider()
with st.container(key="cinema-footer"):
    for column, (page, label) in zip(st.columns(2), [
        (PREFERENCES, "Advanced preferences"), ("pages/5_About_Project.py", "About"),
    ]):
        column.page_link(page, label=label)
