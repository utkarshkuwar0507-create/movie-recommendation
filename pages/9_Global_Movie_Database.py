from collections import Counter
from datetime import date

import pandas as pd
import streamlit as st

from src.cinema import LANGUAGES, TMDb, database, enrich_lens, ingest
from src.cinema_ui import films, heading, label_language
from src.dashboard import configure
from src.visualization import bars

configure("Global Movie Database")
heading("Global Movie Database", "Inspect local coverage and import verified movie metadata from TMDb.")
client = TMDb()
if not client.key:
    st.info("Set TMDB_API_KEY in .env to enable imports. MovieLens and previously imported titles remain available.")
with st.container(border=True):
    st.subheader("Catalog import")
    operation = st.selectbox("Operation", [
        "Import Global Movies", "Update Movie Catalog", "Import Indian Movies",
        "Import Hollywood Movies", "Import International Movies", "Import by Language",
        "Import by Country", "Import by Release Year", "Search and Import New Movies",
        "Enrich MovieLens titles",
    ])
    current_year = date.today().year
    movie_query = ""
    params = {"include_adult": "false", "sort_by": "popularity.desc"}
    endpoint = "discover/movie"
    refresh = operation == "Update Movie Catalog"
    regions = {
        "Import Global Movies": ["en", "hi", "te", "ta", "kn", "ml", "bn", "mr", "pa",
                                 "ko", "ja", "zh", "fr", "es", "de"],
        "Import International Movies": ["ko", "ja", "zh", "fr", "es", "de", "it", "tr", "fa"],
        "Import Indian Movies": ["hi", "te", "ta", "kn", "ml", "bn", "mr", "pa"],
    }
    jobs = []
    if operation in regions or operation == "Import by Release Year":
        year = st.number_input("Discovery year", 1870, 2100, current_year - 2)
        params["primary_release_year"] = year
    if operation == "Import by Country":
        country = st.text_input("Country code", "IN", max_chars=2).strip().upper()
        params["with_origin_country"] = country
    if operation == "Import Hollywood Movies":
        params["with_origin_country"] = "US"
    if operation == "Import by Language":
        params["with_original_language"] = st.selectbox("Original language", list(LANGUAGES),
                                                        format_func=label_language)
    if refresh:
        feed = st.selectbox("Refresh feed", ["Recently released", "Popular", "Top rated", "Upcoming"])
        if feed == "Recently released":
            params.update({"primary_release_date.gte": f"{current_year - 1}-01-01",
                           "primary_release_date.lte": date.today().isoformat()})
        else:
            endpoint = {"Popular": "movie/popular", "Top rated": "movie/top_rated",
                        "Upcoming": "movie/upcoming"}[feed]
            params = {}
    if operation == "Search and Import New Movies":
        endpoint = "search/movie"
        movie_query = st.text_input("Movie title").strip()
        params = {"query": movie_query, "include_adult": "false"}
    if operation == "Enrich MovieLens titles":
        lens = [film for film in films() if film.get("lens_id") and not film.get("tmdb_id")]
        options = {film["id"]: film for film in lens}
        selected = st.multiselect("Select MovieLens titles", list(options),
                                  format_func=lambda key: options[key]["title"], max_selections=10)
    else:
        pages = st.slider("Pages per discovery filter", 1, 5, 1)
    if operation in regions:
        jobs = [(endpoint, {**params, "with_original_language": language,
                            **({"with_origin_country": "IN"} if operation == "Import Indian Movies" else {})})
                for language in regions[operation]]
    else:
        jobs = [(endpoint, params)]
    if st.button("Start or resume import", type="primary", disabled=not client.key):
        status = st.empty()
        try:
            if operation == "Enrich MovieLens titles":
                if not selected:
                    st.error("Select at least one MovieLens title.")
                else:
                    matched = 0
                    for index, key in enumerate(selected, 1):
                        film = options[key]
                        status.info(f"Checking title {index} of {len(selected)}…")
                        matched += enrich_lens(film["lens_id"], film["title"], film["year"], client)
                    status.success(f"{matched} verified links saved. {len(selected) - matched} titles had no unambiguous match.")
            elif endpoint == "search/movie" and not movie_query:
                st.error("Enter a movie title.")
            elif operation == "Import by Country" and (len(country) != 2 or not country.isascii() or not country.isalpha()):
                st.error("Enter a two-letter country code.")
            else:
                written = skipped = finished = 0
                for index, (path, query) in enumerate(jobs, 1):
                    def progress(stored, duplicates, page):
                        status.info(f"Filter {index}/{len(jobs)} · page {page} saved · "
                                    f"{written + stored} saved · {skipped + duplicates} duplicates or fresh records skipped")

                    count, duplicates, done = ingest(path, query, pages, refresh, progress, client)
                    written += count
                    skipped += duplicates
                    finished += done
                status.success(f"{written} records saved · {skipped} skipped · "
                               f"{finished}/{len(jobs)} searches complete. Run again to resume unfinished searches.")
        except RuntimeError as exc:
            status.error(str(exc))

catalogue = films()
with database() as db:
    latest = db.execute("SELECT MAX(completed) FROM sync").fetchone()[0]
rated = sum(film["rating"] is not None for film in catalogue)
missing = sum(not film.get("language") or not film.get("countries") or not film.get("runtime")
              for film in catalogue)
metrics = {"Catalog titles": len(catalogue), "With ratings": rated,
           "Without ratings": len(catalogue) - rated, "Missing core metadata": missing}
for column, (name, value) in zip(st.columns(4), metrics.items()):
    column.metric(name, f"{value:,}")
st.caption(f"Last completed discovery job · {latest or 'None'}")
dimensions = {"Country": "countries", "Language": "language", "Industry": "industries",
              "Genre": "genres", "Release year": "year"}
for (title, key), tab in zip(dimensions.items(), st.tabs(list(dimensions))):
    with tab:
        counts = Counter()
        for film in catalogue:
            value = film.get(key)
            counts.update(value if isinstance(value, list) and value else
                          [label_language(value) if key == "language" else str(value or "Unavailable")])
        frame = pd.DataFrame(counts.most_common(20), columns=[title, "Movies"])
        st.plotly_chart(bars(frame, "Movies", title, f"Movies by {title.lower()}", horizontal=True))
table = pd.DataFrame(catalogue)
with st.expander("View Database"):
    st.dataframe(table[["id", "title", "year", "genres", "rating", "rating_source"]], hide_index=True)
st.download_button("Export Movie Metadata to CSV", table.to_csv(index=False), "movie-catalog.csv", "text/csv")
