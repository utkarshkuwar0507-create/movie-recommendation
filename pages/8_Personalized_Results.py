from collections import Counter

import plotly.express as px
import streamlit as st

from src.cinema_ui import PREFERENCES, films, label_language, profile, shelf
from src.dashboard import catalog_engine, catalog_models, configure, data
from src.preferences import MOODS, matching_moods, recommend
from src.visualization import style

configure("Personalized Recommendations")
saved = profile()
target = st.session_state.get("similar_movie")
with st.container(key="cinema-intro"):
    st.markdown('<p class="cinema-brand">CineScope</p>', unsafe_allow_html=True)
    st.title("Movies for you")
    st.page_link("app.py", label="Edit your picks", icon=":material/tune:")
generate_again = st.button("Show more matches")
catalogue = films()
p = dict(saved)
if target:
    title = next((film["title"] for film in catalogue if film["id"] == target), "")
    st.caption(f"Similar to {title}")
    p["favorites"] = [target]
history, predictions = [], {}
if user := p.get("lens_user"):
    ratings, movies = data()
    matrix, _, _, diagnostics, _ = catalog_models(ratings, movies)
    count = st.session_state.get("active_clusters", int(diagnostics["Silhouette"].idxmax()))
    engine = catalog_engine(ratings, movies, count)
    cluster = engine.membership.loc[user]
    all_scores, peers = engine.scores(user)
    history = [f"lens:{key}" for key in matrix.columns[matrix.loc[user].notna()]]
    for index, key in enumerate(movies.index):
        components = {}
        if peers[index]:
            components["collaborative"] = float(all_scores["Collaborative"][index] / 5)
        if engine.cluster_support[cluster][index]:
            components["cluster"] = float(all_scores["Cluster"][index] / 5)
        predictions[key] = components

limit = p.get("limit", 10)
eligible, excluded = recommend(catalogue, {**p, "limit": len(catalogue)}, history, predictions)
offset = st.session_state.get("recommendation_offset", 0)
if generate_again:
    offset += limit
if offset >= len(eligible):
    offset = 0
    if generate_again:
        st.caption("Showing the top matches again. Change preferences to explore a different set.")
st.session_state.recommendation_offset = offset
results = eligible[offset:offset + limit]
if offset:
    st.caption(f"Showing matches {offset + 1}–{offset + len(results)} of {len(eligible):,}.")
if len(eligible) < limit:
    st.info(f"{len(results)} of {limit} requested movies match your filters.")
    if excluded:
        st.caption("Most limiting rules · " + " · ".join(
            f"{name} ({count:,})" for name, count in excluded.most_common(5)
        ))
    st.page_link(PREFERENCES, label="Adjust or relax filters")
if results:
    favorite_ids = set(p.get("favorites", []))
    favorite_titles = [film["title"] for film in catalogue if film["id"] in favorite_ids]
    with st.container(key="taste-summary"):
        st.subheader("What shaped your picks")
        if favorite_titles:
            st.caption("Favorites · " + " · ".join(favorite_titles[:4])
                       + (f" · +{len(favorite_titles) - 4} more" if len(favorite_titles) > 4 else ""))
        if genres := p.get("genres"):
            st.caption("Genres · " + " · ".join(genres))
        if not (favorite_titles or p.get("genres")):
            st.caption("Ranked using your saved filters and available movie ratings.")
    shelf("Your matches", results, saved, "results", show_heading=False)

with st.expander("Movie taste analysis"):
    genres = p.get("genres", [])
    languages = [label_language(code) for code in p.get("languages", [])]
    moods = p.get("moods", [])
    st.write(
        f"Genres: {', '.join(genres) or 'Any'}. "
        f"Languages: {', '.join(languages) or 'Any'}. "
        f"Moods: {', '.join(moods) or 'Any'}. "
        f"Release period: {p.get('period', 'Any year')}."
    )
    distributions = {
        "Genres": (genres, Counter(genre for film in results for genre in film["genres"])),
        "Languages": (languages, Counter(label_language(film.get("language")) for film in results)),
        "Moods": (moods, Counter(mood for film in results for mood in matching_moods(film["genres"], film.get("keywords", []), MOODS))),
        "Release decades": ([], Counter(f"{film['year'] // 10 * 10}s" for film in results if film.get("year"))),
    }
    for (name, (selected, distribution)), tab in zip(distributions.items(), st.tabs(list(distributions))):
        with tab:
            if selected or distribution:
                labels = sorted(set(selected) | distribution.keys())
                chart = px.bar(x=labels, y=[distribution[label] for label in labels],
                               labels={"x": name, "y": "Recommended titles"})
                chart.update_traces(marker_color=["#e9b766" if label in selected else "#9a78ef" for label in labels])
                st.caption("Gold indicates a selected preference.")
                st.plotly_chart(style(chart))
            else:
                st.caption("No signals available for this view.")
    if results:
        st.plotly_chart(style(px.histogram(x=[film["score"] for film in results],
                                          title="Recommendation score distribution",
                                          labels={"x": "Match score"})).update_xaxes(tickformat=".0%"))
