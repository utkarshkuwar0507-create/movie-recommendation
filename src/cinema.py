"""SQLite catalog, local profiles, and resumable TMDb discovery."""
from collections import defaultdict
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import json
import os
import re
import sqlite3
import time

import requests
from dotenv import load_dotenv

from config import ROOT

load_dotenv(ROOT / ".env")
DB = ROOT / "data" / "cinema.sqlite3"
SAMPLE_CATALOG = ROOT / "data" / "movie_catalog_sample.csv"
LANGUAGES = dict(en="English", hi="Hindi", te="Telugu", ta="Tamil", kn="Kannada",
                 ml="Malayalam", bn="Bengali", mr="Marathi", pa="Punjabi",
                 ko="Korean", ja="Japanese", zh="Chinese", es="Spanish",
                 fr="French", de="German", it="Italian", tr="Turkish", fa="Persian")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def database(path=None):
    path = path or DB
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS movies (
                    id INTEGER PRIMARY KEY, title TEXT NOT NULL, year INTEGER,
                    language TEXT, payload TEXT NOT NULL, updated TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS movie_title ON movies(title);
                CREATE INDEX IF NOT EXISTS movie_year ON movies(year);
                CREATE INDEX IF NOT EXISTS movie_language ON movies(language);
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY, preferences TEXT NOT NULL, updated TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sync (
                    job TEXT PRIMARY KEY, next_page INTEGER NOT NULL, completed TEXT
                );
                CREATE TABLE IF NOT EXISTS links (
                    lens_id INTEGER PRIMARY KEY, tmdb_id INTEGER NOT NULL UNIQUE
                );
            """)
            yield connection
    finally:
        connection.close()


def load_profile(profile_id):
    with database() as db:
        row = db.execute("SELECT preferences FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if not row:
            return {}
        preferences = json.loads(row[0])
        movie_lists = ("favorites", "disliked", "watchlist", "watched")
        aliases = {f"tmdb:{tmdb}": f"lens:{lens}"
                   for lens, tmdb in db.execute("SELECT lens_id,tmdb_id FROM links")}
        if any(movie_id.startswith("imdb:") for key in movie_lists
               for movie_id in preferences.get(key, [])):
            for tmdb, imdb in db.execute("SELECT id,json_extract(payload, '$.imdb_id') FROM movies"):
                if imdb:
                    tmdb_id = f"tmdb:{tmdb}"
                    aliases[f"imdb:{imdb}"] = aliases.get(tmdb_id, tmdb_id)
    for key in movie_lists:
        if key in preferences:
            preferences[key] = sorted({aliases.get(movie_id, movie_id) for movie_id in preferences[key]})
    return preferences


def save_profile(profile_id, preferences):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO profiles VALUES (?, ?, ?)",
                   (profile_id, json.dumps(preferences), now()))


def year_of(date):
    match = re.match(r"^([0-9]{4})(?:-|$)", date or "")
    return int(match[1]) if match else None


def title_key(title):
    title = re.sub(r"\s*\([0-9]{4}\)\s*$", "", title or "")
    match = re.fullmatch(r"(.+), (The|A|An)", title, re.I)
    if match:
        title = f"{match[2]} {match[1]}"
    return " ".join(title.casefold().split())


def industry_labels(countries, language):
    rules = json.loads((ROOT / "industry_rules.json").read_text(encoding="utf-8"))
    return sorted({rules[country].get(language, rules[country].get("*"))
                   for country in countries if country in rules
                   and (language in rules[country] or "*" in rules[country])}) or ["Other / Unclassified"]


class TMDb:
    def __init__(self):
        self.key = os.getenv("TMDB_API_KEY")
        self.session = requests.Session()

    def get(self, endpoint, **params):
        if not self.key:
            raise RuntimeError("Set TMDB_API_KEY in .env to import global metadata.")
        for attempt in range(3):
            try:
                response = self.session.get(
                    f"https://api.themoviedb.org/3/{endpoint}",
                    params={**params, "api_key": self.key}, timeout=12,
                )
                if response.status_code == 200:
                    return response.json()
                if response.status_code != 429 and response.status_code < 500:
                    raise RuntimeError(f"TMDb returned HTTP {response.status_code}.")
                retry = response.headers.get("Retry-After", "")
                delay = min(int(retry), 10) if retry.isdigit() else 2 ** attempt
            except (requests.RequestException, ValueError):
                delay = 2 ** attempt
            if attempt < 2:
                time.sleep(delay)
        raise RuntimeError("TMDb is temporarily unavailable. Saved pages can be resumed.")


def movie_record(item):
    countries = sorted(set(item.get("origin_country") or []) | {
        row["iso_3166_1"] for row in (item.get("production_countries") or [])
        if row.get("iso_3166_1")
    })
    language = item.get("original_language") or None
    genres = [row["name"] for row in item.get("genres", [])]
    genres = ["Sci-Fi" if genre == "Science Fiction" else genre for genre in genres]
    crew = item.get("credits", {}).get("crew", [])
    releases = item.get("release_dates", {}).get("results", [])
    return dict(id=f"tmdb:{item['id']}", tmdb_id=item["id"], imdb_id=item.get("imdb_id"),
                title=item["title"], original_title=item.get("original_title"),
                date=item.get("release_date"), year=year_of(item.get("release_date")),
                language=language, countries=countries, genres=genres,
                industries=industry_labels(countries, language), overview=item.get("overview"),
                runtime=item.get("runtime") or None, votes=item.get("vote_count") or 0,
                rating=item.get("vote_average") if item.get("vote_count") else None,
                rating_source="TMDb", scale=10, popularity=item.get("popularity") or 0,
                poster=item.get("poster_path"), backdrop=item.get("backdrop_path"),
                directors=[person["name"] for person in crew if person["job"] == "Director"],
                actors=[person["name"] for person in item.get("credits", {}).get("cast", [])[:12]],
                keywords=[tag["name"] for tag in item.get("keywords", {}).get("keywords", [])],
                companies=[row["name"] for row in item.get("production_companies", [])],
                adult=item.get("adult"), certifications=sorted({
                    release["certification"] for row in releases if row["iso_3166_1"] == "US"
                    for release in row["release_dates"] if release.get("certification")
                }))


def ingest(endpoint, params, limit=1, refresh=False, progress=None, client=None):
    """Commit each complete page with its cursor so temporary failures can resume."""
    client = client or TMDb()
    job = json.dumps([endpoint, params], sort_keys=True)
    with database() as db:
        cursor = db.execute("SELECT next_page, completed FROM sync WHERE job=?", (job,)).fetchone()
    page = cursor[0] if cursor and not cursor[1] else 1
    if cursor and cursor[1] and not refresh:
        return 0, 0, True
    stored = skipped = 0
    done = False
    for _ in range(limit):
        response = client.get(endpoint, page=page, **params)
        records = []
        for item in response["results"]:
            movie_id = item.get("id")
            if not isinstance(movie_id, int) or movie_id <= 0 or not item.get("title"):
                continue
            with database() as db:
                existing = db.execute("SELECT updated FROM movies WHERE id=?", (movie_id,)).fetchone()
            if existing and (not refresh or
                             (datetime.now(timezone.utc) - datetime.fromisoformat(existing[0])).days < 7):
                skipped += 1
                continue
            details = client.get(f"movie/{movie_id}",
                                 append_to_response="credits,keywords,release_dates")
            if details.get("id") == movie_id and details.get("title"):
                records.append(movie_record(details))
        done = page >= min(response.get("total_pages", 1), 500)
        with database() as db:
            db.executemany("INSERT OR REPLACE INTO movies VALUES (?, ?, ?, ?, ?, ?)", [
                (movie["tmdb_id"], movie["title"], movie["year"], movie["language"],
                 json.dumps(movie), now()) for movie in records
            ])
            db.execute("INSERT OR REPLACE INTO sync VALUES (?, ?, ?)",
                       (job, page + 1, now() if done else None))
        stored += len(records)
        if progress:
            progress(stored, skipped, page)
        if done:
            break
        page += 1
    return stored, skipped, done


def enrich_lens(lens_id, title, year, client=None):
    if not year:
        return False
    client = client or TMDb()
    with database() as db:
        if db.execute("SELECT 1 FROM links WHERE lens_id=?", (lens_id,)).fetchone():
            return True
    canonical = title_key(title)
    result = client.get("search/movie", query=canonical, primary_release_year=year)
    matches = {item["id"] for item in result["results"]
               if year_of(item.get("release_date")) == year
               and canonical in {title_key(item.get("title", "")),
                                 title_key(item.get("original_title", ""))}}
    if len(matches) != 1 or result.get("total_pages", 1) > 1:
        return False
    movie_id = matches.pop()
    raw = client.get(f"movie/{movie_id}", append_to_response="credits,keywords,release_dates")
    if (raw.get("id") != movie_id or not raw.get("title")
            or year_of(raw.get("release_date")) != year
            or canonical not in {title_key(raw["title"]), title_key(raw.get("original_title", ""))}):
        return False
    film = movie_record(raw)
    with database() as db:
        if db.execute("SELECT 1 FROM links WHERE tmdb_id=?", (movie_id,)).fetchone():
            return False
        db.execute("INSERT OR REPLACE INTO movies VALUES (?, ?, ?, ?, ?, ?)",
                   (movie_id, film["title"], year, film["language"], json.dumps(film), now()))
        db.execute("INSERT INTO links VALUES (?, ?)", (lens_id, movie_id))
    return True


def add_sample_movies(films):
    """Attach sample metadata to existing films or add unrated catalog entries."""
    if not SAMPLE_CATALOG.is_file():
        return films
    by_imdb = {film["imdb_id"]: film for film in films if film.get("imdb_id")}
    by_title = defaultdict(list)
    for film in films:
        if film.get("lens_id") and not film.get("imdb_id"):
            by_title[title_key(film["title"]), film["year"]].append(film)
    with SAMPLE_CATALOG.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            imdb_id = row["imdb_id"]
            year = int(row["year"])
            sample_id = f"imdb:{imdb_id}"
            film = by_imdb.get(imdb_id)
            if film is None:
                matches = by_title[title_key(row["title"]), year]
                film = matches[0] if len(matches) == 1 else None
            genres = row["genres"].split("|")
            if film is None:
                film = dict(id=sample_id, title=row["title"], year=year, genres=genres,
                            votes=0, rating=None, scale=10, rating_source="Sample catalog",
                            popularity=0, industries=["Other / Unclassified"])
                films.append(film)
            film.update(imdb_id=imdb_id, poster_url=row["poster_url"],
                        overview=film.get("overview") or row["overview"],
                        genres=sorted(set(film["genres"]) | set(genres)),
                        selection=row["selection"], chart_date=row.get("chart_date"),
                        worldwide_rank=int(row["worldwide_rank"]) if row["worldwide_rank"] else None,
                        worldwide_gross_usd=int(row["worldwide_gross_usd"]) if row["worldwide_gross_usd"] else None)
    return films


def catalog(ratings, movies):
    stats = ratings.groupby("movie_id").rating.agg(["size", "mean"]).to_dict("index")
    with database() as db:
        imported = {key: json.loads(payload) for key, payload in db.execute("SELECT id,payload FROM movies")}
        links = dict(db.execute("SELECT lens_id,tmdb_id FROM links"))
    films = []
    for key, movie in movies.iterrows():
        linked = imported.pop(links.get(key), None)
        if movie.title == "Unknown title" or movie.title.casefold() == "unknown":
            if linked:
                films.append(linked)
            continue
        rating = stats.get(key, {})
        suffix = re.search(r"\(([0-9]{4})\)\s*$", movie.title)
        base = dict(title=movie.title, year=int(suffix[1]) if suffix else None,
                    genres=list(movie.genres.split(" | ")), votes=rating.get("size", 0),
                    rating=rating.get("mean"), scale=5, rating_source="MovieLens 100K",
                    popularity=rating.get("size", 0), industries=["Other / Unclassified"])
        if linked:
            base.update(linked, tmdb_rating=linked["rating"], tmdb_votes=linked["votes"])
        base.update(id=f"lens:{key}", lens_id=int(key))
        if rating:
            base.update(votes=rating["size"], rating=rating["mean"], scale=5,
                        rating_source="MovieLens 100K")
        films.append(base)
    return add_sample_movies(films + list(imported.values()))


