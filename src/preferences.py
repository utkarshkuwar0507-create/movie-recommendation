"""Strict filtering and evidence-based ranking for MovieLens and TMDb."""
from collections import Counter
from datetime import date
import re

MOODS = {
    "Exciting and Action-Packed": ("Action",),
    "Funny and Entertaining": ("Comedy",),
    "Romantic": ("Romance",),
    "Emotional": ("Drama",),
    "Suspenseful": ("Thriller",),
    "Mysterious": ("Mystery",),
    "Scary": ("Horror",),
    "Inspirational": ("inspirational", "inspiration"),
    "Relaxing": ("relaxing", "feel-good"),
    "Mind-Bending": ("mind-bending", "surrealism", "time travel"),
    "Family-Friendly": ("Family", "Children's"),
    "Adventure-Focused": ("Adventure",),
}
WEIGHTS = dict(genre=.25, language=.2, mood=.15, rating=.1, favorite=.2,
               collaborative=.15, cluster=.1, actor=.1, director=.1, theme=.15)


def overlap(left, right):
    return len(left & right) / len(left | right) if left or right else 0


def signatures(movie):
    return {
        "genre": set(movie["genres"]),
        "theme": set(movie.get("keywords", [])),
        "actor": set(movie.get("actors", [])),
        "director": set(movie.get("directors", [])),
        "language": {movie["language"]} if movie.get("language") else set(),
        "country": set(movie.get("countries", [])),
        "industry": set(movie["industries"]),
        "description": set(re.findall(r"[a-z]{5,}", (movie.get("overview") or "").lower())),
    }


def matching_moods(genres, keywords, selected):
    evidence = {tag.casefold() for tag in set(genres) | set(keywords)}
    return {mood for mood in selected if any(tag.casefold() in evidence for tag in MOODS[mood])}


def favorite_similarity(traits, favorite):
    comparable = [key for key in traits if traits[key] and favorite[key]]
    if favorite["description"] and not traits["description"]:
        comparable.append("description")
    return sum(overlap(traits[key], favorite[key]) for key in comparable) / max(len(comparable), 1)


def recommend(films, profile, history=(), model_scores=None, weights=None):
    weights = WEIGHTS if weights is None else weights
    p = profile
    favorites = set(p.get("favorites", []))
    excluded = set(history) | favorites | set(p.get("disliked", [])) | set(p.get("watched", []))
    reference = [(film["title"], signatures(film)) for film in films if film["id"] in favorites]
    limiting = Counter()
    results = []
    for film in films:
        if film["id"] in excluded:
            limiting["viewing history, favorites or disliked titles"] += 1
            continue
        traits = signatures(film)
        genres = traits["genre"]
        wanted = set(p.get("genres", []))
        genre_match = wanted & genres
        language = film.get("language")
        language_match = language in p.get("languages", [])
        moods = matching_moods(genres, traits["theme"], p.get("moods", []))
        rating = film.get("rating")
        year, runtime = film.get("year"), film.get("runtime")
        year_range, runtime_range = p.get("years"), p.get("runtime")
        scale = film["scale"]
        minimum = p.get("minimum", 0)
        if minimum and p.get("rating_scale") == 10 and film.get("tmdb_rating") is not None:
            scale, rating = 10, film["tmdb_rating"]
            film = dict(film, scale=scale, rating=rating, rating_source="TMDb",
                        votes=film["tmdb_votes"])
        failures = {
            "selected genres": wanted and (genre_match != wanted if p.get("all_genres") else not genre_match),
            "excluded genres": genres.intersection(p.get("exclude_genres", [])),
            "strict language": p.get("strict_language") and p.get("languages") and not language_match,
            "country": p.get("countries") and not traits["country"].intersection(p["countries"]),
            "industry": p.get("industries") and not traits["industry"].intersection(p["industries"]),
            "excluded industries": traits["industry"].intersection(p.get("exclude_industries", [])),
            "release year": year_range and (year is None or not year_range[0] <= year <= year_range[1]),
            "runtime": runtime_range and (runtime is None or not runtime_range[0] <= runtime <= runtime_range[1]),
            "rating threshold and source": minimum and (
                rating is None or scale != p.get("rating_scale", 5) or rating < minimum),
            "US family certification": p.get("family") and not (
                set(film.get("certifications", [])) & {"G", "PG"}),
            "verified adult indicator": p.get("no_adult") and film.get("adult") is not False,
        }
        failed = [name for name, applies in failures.items() if applies]
        if failed:
            limiting.update(failed)
            continue
        components, reasons, preference_values = {}, [], []

        def match(name, selected, available, actual, reason):
            if selected:
                preference_values.append(actual if available else 0)
                if available:
                    components[name] = actual
                if actual:
                    reasons.append(reason)

        match("genre", wanted, genres, len(genre_match) / max(len(wanted), 1),
              "Selected genres: " + ", ".join(sorted(genre_match)))
        match("language", p.get("languages"), language, float(language_match),
              "Verified original language matches")
        match("mood", p.get("moods"), genres or traits["theme"],
              len(moods) / max(len(p.get("moods", [])), 1),
              "Genre or keyword mood signals: " + ", ".join(sorted(moods)))
        for name, key in [("actor", "actors"), ("director", "directors"), ("theme", "themes")]:
            selected = set(p.get(key, []))
            common = selected & traits[name]
            match(name, selected, traits[name], len(common) / max(len(selected), 1),
                  "Matches " + ", ".join(sorted(common)))
        for field, trait, caption in [("countries", "country", "Origin country"),
                                      ("industries", "industry", "Industry")]:
            matched = traits[trait].intersection(p.get(field, []))
            if matched:
                reasons.append(f"{caption}: {', '.join(sorted(matched))}")
        if year_range:
            reasons.append(f"Released in your selected period ({year})")
        if runtime_range:
            reasons.append(f"Fits your runtime range ({runtime} min)")
        if rating is not None:
            prior = .65 if scale == 5 else .60
            votes = film["votes"]
            components["rating"] = (rating / scale * votes + prior * 20) / (votes + 20)
            if minimum:
                reasons.append(f"Meets your {film['rating_source']} rating threshold")
        if reference:
            similarity, favorite_title, favorite_traits = max(
                ((favorite_similarity(traits, sample), title, sample) for title, sample in reference),
                key=lambda match: match[0],
            )
            components["favorite"] = similarity
            if similarity:
                common_genres = sorted(genres & favorite_traits["genre"])
                if common_genres:
                    reasons.append(f"Like {favorite_title}: {', '.join(common_genres)}")
                else:
                    reasons.append(f"Shares film details with {favorite_title}")
        predictions = (model_scores or {}).get(film.get("lens_id"), {})
        components.update(predictions)
        if predictions:
            reasons.append("MovieLens ratings from similar users or your cluster informed the score")
        denominator = sum(weights[key] for key in components)
        score = sum(value * weights[key] for key, value in components.items()) / denominator if denominator else 0
        completeness = sum(preference_values) / len(preference_values) if preference_values else None
        match_type = ("Exact match" if completeness == 1 else "Strong match" if completeness >= .6
                      else "Partial match") if completeness is not None else "Eligible"
        results.append(dict(film, score=score, match=match_type, reasons=reasons or
                            ["Eligible in the catalog under the selected filters"]))
    order = p.get("order")
    if order == "Hidden gems":
        results = [film for film in results if 5 <= film["votes"] <= 100]
    if order == "Popular":
        key = lambda film: (film.get("worldwide_rank") is not None,
                            -(film.get("worldwide_rank") or 0),
                            film["rating_source"] == "TMDb", film["popularity"], film["score"])
    elif order == "Recent":
        key = lambda film: (film["year"] or 0, film.get("date") or "", film["score"])
        results = [film for film in results if not film.get("date") or film["date"] <= date.today().isoformat()]
    elif order == "Hidden gems":
        key = lambda film: (film["score"] if 5 <= film["votes"] <= 100 else -1, film["score"])
    elif order == "Highest rated":
        key = lambda film: (film["rating"] / film["scale"] if film["rating"] is not None else -1,
                            film["votes"])
    else:
        key = lambda film: (film["score"], film.get("selection") is not None, film["votes"],
                            -(film.get("worldwide_rank") or float("inf")))
    return sorted(results, key=key, reverse=True)[:p.get("limit", 10)], limiting




