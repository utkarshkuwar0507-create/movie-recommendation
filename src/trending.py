"""Weekly movie discovery with a dated box-office fallback."""
from html import escape
import re

import streamlit as st

from src.cinema import TMDb, year_of
from src.cinema_ui import poster_markup


@st.cache_data(ttl=1800, show_spinner=False)
def weekly_trending():
    client = TMDb()
    if not client.key:
        return []
    try:
        rows = client.get("trending/movie/week").get("results", [])
    except RuntimeError:
        return []
    return [
        dict(tmdb_id=row["id"], title=row["title"], poster=row.get("poster_path"),
             year=year_of(row.get("release_date")))
        for row in rows if isinstance(row.get("id"), int) and row.get("title")
    ]


def trending_catalog(catalogue):
    movies = weekly_trending()
    if movies:
        st.subheader("Trending this week", anchor="trending")
        st.caption("Weekly trending movies on TMDb")
    else:
        movies = sorted((film for film in catalogue if film.get("worldwide_rank")),
                        key=lambda film: film["worldwide_rank"])
        if not movies:
            return
        st.subheader("Popular at the box office", anchor="trending")
        date = movies[0].get("chart_date")
        st.caption(f"Worldwide all-time box-office chart · saved {date}"
                   if date else "Saved worldwide all-time box-office chart")
    poster_rail(movies[:12], "Trending and box-office movies")


def poster_rail(movies, label):
    cards = []
    for film in movies:
        poster = poster_markup(film, "trending-poster")
        content = f'{poster}<h3>{escape(film["title"])}</h3><span>{film["year"] or ""}</span>'
        if film.get("tmdb_id"):
            url = f'https://www.themoviedb.org/movie/{int(film["tmdb_id"])}'
        elif re.fullmatch(r"tt[0-9]+", film.get("imdb_id") or ""):
            url = f'https://www.imdb.com/title/{film["imdb_id"]}/'
        else:
            url = None
        cards.append(f'<a class="trending-tile" href="{url}" target="_blank" rel="noopener noreferrer">{content}</a>'
                     if url else f'<article class="trending-tile">{content}</article>')
    st.markdown(f'<div class="trending-rail" role="region" aria-label="{escape(label)}" tabindex="0">'
                + "".join(cards) + "</div>", unsafe_allow_html=True)
