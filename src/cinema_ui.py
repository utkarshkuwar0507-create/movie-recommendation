"""Reusable discovery UI for the existing Streamlit application."""
import re
from csv import DictReader
from functools import lru_cache
from html import escape
from uuid import UUID, uuid4

import streamlit as st

from config import ROOT
from src.cinema import LANGUAGES, catalog, load_profile, save_profile
from src.dashboard import data
from src.preferences import recommend

LIBRARY = "pages/7_Movie_Library.py"
PREFERENCES = "pages/6_Find_Your_Movies.py"
RESULTS = "pages/8_Personalized_Results.py"
DATABASE = "pages/9_Global_Movie_Database.py"
PROFILE = "pages/10_Profile_and_Watchlist.py"


def films():
    return catalog(*data())


def profile_id():
    if "cinema_profile" not in st.session_state:
        try:
            identifier = UUID(st.query_params.get("profile", "")).hex
        except ValueError:
            identifier = uuid4().hex
        st.session_state.cinema_profile = identifier
    return st.session_state.cinema_profile


def profile():
    return load_profile(profile_id())


def save(values):
    save_profile(profile_id(), values)


def label_language(code):
    return LANGUAGES.get(code, code) or "Language information unavailable"


def heading(title, subtitle):
    st.title(title)
    st.caption(subtitle)


def image_url(path, size="w780"):
    if isinstance(path, str) and re.fullmatch(r"/[\w.-]+\.(?:jpg|jpeg|png|webp)", path):
        return f"https://image.tmdb.org/t/p/{size}{path}"
    return ""


@lru_cache(maxsize=1)
def local_poster_paths():
    path = ROOT / "assets" / "movielens_posters.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as source:
        return {int(row["lens_id"]): row["poster_path"] for row in DictReader(source)}


def poster_markup(film, css_class="film-art"):
    url = image_url(film.get("poster"), "w342")
    poster_url = film.get("poster_url", "")
    if not url and re.fullmatch(r"https://m\.media-amazon\.com/images/M/[\w.%,-]+\.jpg", poster_url):
        url = poster_url
    if not url:
        url = image_url(local_poster_paths().get(film.get("lens_id")), "w342")
    if not url:
        return ""
    return f'<div class="{css_class}"><img src="{escape(url, quote=True)}" alt="" loading="lazy"></div>'

def title_options(catalogue):
    return {film["id"]: film["title"] for film in catalogue}


def values(catalogue, field):
    return sorted({value for film in catalogue for value in film.get(field, [])})


def toggle(values_, key, movie_id):
    updated = set(values_.get(key, []))
    updated.symmetric_difference_update({movie_id})
    save({**values_, key: sorted(updated)})
    st.rerun()


def card(film, saved, namespace, actions=True):
    movie_id = film["id"]
    title = film["title"]
    rating = film["rating"]
    artwork = poster_markup(film)
    rating_text = f"★ {rating:.1f}/{film['scale']}" if rating is not None else "Unrated"
    genres = " · ".join(film["genres"])
    with st.container(border=True, key=f"card-{namespace}-{movie_id}"):
        st.markdown(
            f'<article class="film-card">{artwork}'
            f'<h3>{escape(title)}</h3><p>{escape(genres)}</p>'
            f'<small>{escape(rating_text)} · {escape(film["rating_source"])}</small></article>',
            unsafe_allow_html=True,
        )
        if "score" in film and namespace == "results":
            st.caption(" · ".join(film["reasons"][:2]))
        details = st.expander("Details and options")
        with details:
            if film.get("overview"):
                st.write(film["overview"])
            if film.get("language"):
                st.caption(label_language(film["language"]))
            if film.get("runtime"):
                st.caption(f"{film['runtime']} min")
            if film.get("directors"):
                st.caption("Directed by " + ", ".join(film["directors"]))
            if film.get("tmdb_id"):
                st.link_button("View on TMDb", f"https://www.themoviedb.org/movie/{int(film['tmdb_id'])}")
        if actions:
            key = f"{namespace}-{movie_id}"
            watch = movie_id in saved.get("watchlist", [])
            favorite = movie_id in saved.get("favorites", [])
            if st.button("Saved ✓" if watch else "+ Watchlist", key=f"watch-{key}", width="stretch"):
                toggle(saved, "watchlist", movie_id)
            with details:
                if st.button("Favorite ✓" if favorite else "♡ Favorite", key=f"fav-{key}"):
                    toggle(saved, "favorites", movie_id)
                if namespace == "results":
                    if st.button("Not interested", key=f"hide-{key}"):
                        toggle(saved, "disliked", movie_id)
                    if st.button("Similar movies", key=f"similar-{key}"):
                        st.session_state.similar_movie = movie_id
                        st.session_state.recommendation_offset = 0
                        st.rerun()


def shelf(title, movies, saved, namespace, show_heading=True):
    if show_heading:
        st.subheader(title)
    for start in range(0, len(movies), 4):
        for column, film in zip(st.columns(4), movies[start:start + 4]):
            with column:
                card(film, saved, namespace)


def discovery():
    available = films()
    saved = profile()
    heading("Movie Library", "Browse titles by genre, language, or industry.")
    query = st.text_input("Search movies", placeholder="Search by movie title")
    filters = {}
    with st.expander("Filters and sorting", expanded=True):
        left, middle, right = st.columns(3)
        filters["genres"] = left.multiselect("Genres", values(available, "genres"))
        filters["industries"] = middle.multiselect("Industries", values(available, "industries"))
        filters["languages"] = right.multiselect("Original language", sorted({
            film["language"] for film in available if film.get("language")}),
            format_func=label_language)
        left, middle, right = st.columns(3)
        filters["countries"] = left.multiselect("Origin country", values(available, "countries"))
        if middle.checkbox("Filter release years"):
            filters["years"] = middle.slider("Years", 1870, 2100, (1980, 2026))
        if right.checkbox("Filter runtime"):
            filters["runtime"] = right.slider("Minutes", 0, 400, (60, 180))
        left, right = st.columns(2)
        filters["rating_scale"] = left.selectbox("Rating source", [5, 10],
                                                 format_func=lambda scale: "MovieLens / 5" if scale == 5 else "TMDb / 10")
        if left.checkbox("Filter by minimum rating"):
            filters["minimum"] = left.slider("Minimum rating", 0., float(filters["rating_scale"]), 3., .5)
        filters["order"] = right.selectbox("Sort by", ["Popular", "Highest rated", "Recent", "Hidden gems"])
    filters.update(strict_language=True, limit=16)
    pool = [film for film in available if query.strip().casefold() in film["title"].casefold()]
    ranked, _ = recommend(pool, filters)
    if not ranked:
        st.info("No movies match these filters.")
        return
    active = query.strip() or any(filters.get(key) for key in
                                 ("genres", "industries", "languages", "countries", "years", "runtime", "minimum"))
    if active:
        shelf("Search results", ranked, saved, "search")
        return
    personal, _ = recommend(available, {**saved, "limit": 4})
    if personal:
        shelf("For You" if saved else "Popular movies", personal, saved, "for-you")
    for genre in ("Action", "Comedy", "Drama"):
        row, _ = recommend(available, {"genres": [genre], "order": filters["order"], "limit": 4})
        if row:
            shelf(genre, row, saved, genre)
    known = [film for film in available if film.get("tmdb_id")]
    groups = {
        "Hollywood": {"Hollywood / US Cinema"}, "Bollywood": {"Bollywood / Hindi Cinema"},
        "Tollywood": {"Telugu Cinema"}, "Kollywood": {"Tamil Cinema"},
        "South Indian Cinema": {"Kannada Cinema", "Malayalam Cinema"},
        "Korean Cinema": {"Korean Cinema"}, "Japanese Cinema": {"Japanese Cinema"},
        "Chinese Cinema": {"Chinese Cinema"}, "European Cinema": {
            "French Cinema", "Spanish Cinema", "German Cinema", "Italian Cinema"},
    }
    for name, labels in groups.items():
        matches = [film for film in known if labels.intersection(film["industries"])]
        if matches:
            row, _ = recommend(matches, {"order": filters["order"], "limit": 4})
            shelf(name, row, saved, name)
    if known:
        for name, order in (("Latest movies", "Recent"), ("Highest rated", "Highest rated"),
                            ("Hidden gems", "Hidden gems")):
            row, _ = recommend(known, {"order": order, "limit": 4})
            if row:
                shelf(name, row, saved, name)
    if not known:
        st.subheader("World cinema")
        st.caption("Import TMDb metadata to browse Hollywood, Bollywood, Tollywood, Kollywood, and international cinema.")
        st.page_link(DATABASE, label="Open catalog management")







