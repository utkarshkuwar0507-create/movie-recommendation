import streamlit as st

from src.cinema_ui import RESULTS, films, heading, label_language, profile, save, title_options, values
from src.dashboard import configure, data
from src.preferences import MOODS

configure("Find Your Movies")
heading("Find Your Movies", "Choose what you want to watch. Optional filters can stay empty.")
catalogue = films()
saved = profile()
titles = title_options(catalogue)
periods = {"Any year": None, "Before 1980": (1870, 1979), "1980–1990": (1980, 1990),
           "1991–2000": (1991, 2000), "2001–2010": (2001, 2010),
           "2011–2020": (2011, 2020), "2021 onwards": (2021, 2100), "Custom": None}
durations = {"Any duration": None, "Short": (0, 89), "Medium": (90, 119),
             "Long": (120, 180), "Custom": None}
p = dict(saved)


def multiselect(label, options, key, parent=st, **kwargs):
    p[key] = parent.multiselect(label, options, [item for item in saved.get(key, [])
                                              if item in options], **kwargs)


def choose(label, options, key, parent=st):
    selected = saved.get(key)
    p[key] = parent.selectbox(label, options, index=options.index(selected) if selected in options else 0)


with st.container(border=True):
    st.subheader("Genres and moods")
    genres = [genre for genre in values(catalogue, "genres") if genre != "Unknown"]
    p["genres"] = st.pills("Favorite genres", genres, selection_mode="multi",
                           default=[genre for genre in saved.get("genres", []) if genre in genres])
    left, right = st.columns(2)
    multiselect("Moods", list(MOODS), "moods", left)
    multiselect("Genres to exclude", [genre for genre in genres if genre != "Horror"], "exclude_genres", right)
    p["all_genres"] = left.checkbox("Require all selected genres", saved.get("all_genres", False))
    p["exclude_horror"] = right.checkbox("Exclude horror", saved.get("exclude_horror", False))
    if p["exclude_horror"]:
        p["exclude_genres"] = sorted(set(p["exclude_genres"]) | {"Horror"})

with st.container(border=True):
    st.subheader("Languages and industries")
    languages = sorted({film["language"] for film in catalogue if film.get("language")})
    industries = values(catalogue, "industries")
    if not languages:
        st.caption("Language information unavailable. Import verified TMDb metadata to enable language choices.")
    left, right = st.columns(2)
    multiselect("Original languages", languages, "languages", left, format_func=label_language,
                disabled=not languages)
    multiselect("Industries", industries, "industries", right)
    multiselect("Countries", values(catalogue, "countries"), "countries", left)
    multiselect("Industries to exclude", industries, "exclude_industries", right)
    p["strict_language"] = left.checkbox("Require selected languages", saved.get("strict_language", False))

with st.container(border=True):
    st.subheader("Year, rating and runtime")
    left, middle, right = st.columns(3)
    choose("Release period", list(periods), "period", left)
    p["years"] = periods[p["period"]]
    if p["period"] == "Custom":
        p["years"] = left.slider("Custom year range", 1870, 2100, tuple(saved.get("years") or (1980, 2026)))
    scale = middle.selectbox("Rating source", [5, 10], index=int(saved.get("rating_scale") == 10),
                             format_func=lambda n: "MovieLens / 5" if n == 5 else "TMDb / 10")
    p["rating_scale"] = scale
    p["minimum"] = middle.slider("Minimum rating", 0., float(scale),
                                  min(float(saved.get("minimum", 0)), scale), .5)
    runtime_available = any(film.get("runtime") for film in catalogue)
    if runtime_available:
        choose("Runtime", list(durations), "duration", right)
        p["runtime"] = durations[p["duration"]]
        if p["duration"] == "Custom":
            p["runtime"] = right.slider("Custom runtime in minutes", 0, 600,
                                         tuple(saved.get("runtime") or (80, 150)))
    else:
        right.caption("Verified runtime information unavailable.")

with st.container(border=True):
    st.subheader("Titles and people")
    left, right = st.columns(2)
    multiselect("Favorite movies", list(titles), "favorites", left, format_func=titles.get)
    multiselect("Disliked movies", list(titles), "disliked", right, format_func=titles.get)
    for key, label, column in (("actors", "Preferred actors", left),
                               ("directors", "Preferred directors", right),
                               ("keywords", "Movie themes", left)):
        if options := values(catalogue, key):
            multiselect(label, options, "themes" if key == "keywords" else key, column)
    if values(catalogue, "certifications"):
        p["family"] = st.checkbox("Family-friendly (verified US G or PG)", saved.get("family", False))
    if any(film.get("adult") is not None for film in catalogue):
        p["no_adult"] = st.checkbox("Require a verified non-adult indicator", saved.get("no_adult", False))

with st.container(border=True):
    left, middle, right = st.columns(3)
    choose("Rank by", ["Best match", "Highest rated", "Popular", "Hidden gems", "Recent"], "order", left)
    choose("Recommendations", [10, 5, 20], "limit", middle)
    ratings, _ = data()
    choose("Use an existing MovieLens profile", [None, *sorted(ratings.user_id.unique().tolist())],
           "lens_user", right)

left, middle, right = st.columns([2, 1, 1])
generate = left.button("Get My Personalized Movies", type="primary", width="stretch")
store = middle.button("Save preferences", width="stretch")
if right.button("Reset preferences", width="stretch"):
    save({key: value for key, value in saved.items() if key in {"watchlist", "watched"}})
    st.rerun()
if generate or store:
    conflict = set(p["genres"]) & set(p["exclude_genres"])
    conflict_industries = set(p["industries"]) & set(p["exclude_industries"])
    if conflict or conflict_industries or set(p["favorites"]) & set(p["disliked"]):
        st.error("Remove overlaps between included and excluded options, and between favorite and disliked movies.")
    else:
        save(p)
        if generate:
            st.session_state.pop("similar_movie", None)
            st.session_state.recommendation_offset = 0
            st.switch_page(RESULTS)
        st.success("Preferences saved.")


