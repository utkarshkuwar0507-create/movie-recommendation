import streamlit as st

from src.cinema_ui import PREFERENCES, films, heading, profile, profile_id, save, shelf
from src.dashboard import configure

configure("Profile and Watchlist")
heading("Profile & Watchlist", "Manage your preferences, saved titles, and viewing history.")
saved = profile()
household = st.text_input("Profile name", value=saved.get("name", ""))
if st.button("Save profile name"):
    save({**saved, "name": household.strip()})
    st.success("Profile name saved.")
if "profile" not in st.query_params:
    st.query_params["profile"] = profile_id()
profile_token = st.text_input("Open another local profile", placeholder="Paste the profile ID")
if st.button("Open profile"):
    from uuid import UUID
    try:
        identifier = UUID(profile_token.strip()).hex
    except ValueError:
        st.error("Enter a valid profile ID.")
    else:
        st.session_state.cinema_profile = identifier
        st.query_params["profile"] = identifier
        st.rerun()
with st.expander("Profile access"):
    st.caption("Bookmark this page URL or save this ID to reopen your local profile. Anyone with the ID and access to this app can open the profile.")
    st.code(profile_id())
st.page_link(PREFERENCES, label="Edit movie preferences")
catalogue = films()
titles = {film["id"]: film["title"] for film in catalogue}
watch, favorites, history = st.tabs(["Watchlist", "Favorites", "Watched"])
with watch:
    watched_now = st.multiselect("Move from watchlist to watched",
                                 [key for key in saved.get("watchlist", []) if key in titles],
                                 format_func=titles.get)
    if st.button("Mark selected as watched", disabled=not watched_now):
        save({**saved, "watchlist": sorted(set(saved.get("watchlist", [])) - set(watched_now)),
              "watched": sorted(set(saved.get("watched", [])) | set(watched_now))})
        st.rerun()
for tab, key, label in [(watch, "watchlist", "Watchlist"), (favorites, "favorites", "Favorites"),
                        (history, "watched", "Watched")]:
    with tab:
        selected = [film for film in catalogue if film["id"] in saved.get(key, [])]
        if selected:
            shelf(label, selected, saved, key, show_heading=False)
        else:
            st.caption(f"Your {label.lower()} is empty.")
