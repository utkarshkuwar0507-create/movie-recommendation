"""Validate input records and represent missing ratings explicitly."""
import numpy as np
import pandas as pd
from sklearn.preprocessing import normalize

from config import GENRES


def valid_id(values):
    return values.notna() & np.isfinite(values) & values.gt(0) & values.mod(1).eq(0)


def clean_movies(raw):
    movies = raw.copy()
    movies["movie_id"] = pd.to_numeric(movies["movie_id"], errors="coerce")
    movies = movies.loc[valid_id(movies["movie_id"])].copy()
    movies["movie_id"] = movies["movie_id"].astype(int)
    movies["title"] = movies["title"].fillna("").str.strip().replace("", "Unknown title")
    flags = movies[list(GENRES)].apply(pd.to_numeric, errors="coerce").eq(1)
    movies["genres"] = flags.apply(
        lambda row: " | ".join(row.index[row]) or "Unknown", axis=1
    )
    return movies.drop_duplicates("movie_id").set_index("movie_id").sort_index()[
        ["title", "genres"]
    ]


def clean_ratings(raw, movie_ids):
    ratings = raw.apply(pd.to_numeric, errors="coerce")
    ratings = ratings.loc[
        valid_id(ratings["user_id"]) & valid_id(ratings["movie_id"])
        & ratings["rating"].isin(range(1, 6)) & ratings["movie_id"].isin(movie_ids)
    ].copy()
    ratings["timestamp"] = ratings["timestamp"].where(
        np.isfinite(ratings["timestamp"]), 0
    ).fillna(0).clip(0, 253402300799)
    ratings = ratings.astype("int64")
    return (ratings.sort_values("timestamp", kind="stable")
            .drop_duplicates(["user_id", "movie_id"], keep="last")
            .reset_index(drop=True))


def rating_matrix(ratings, movie_ids):
    return ratings.pivot(index="user_id", columns="movie_id", values="rating").reindex(
        columns=movie_ids
    )


def rating_features(matrix):
    # Zero represents a missing deviation, not a zero-star movie rating.
    centered = matrix.sub(matrix.mean(axis=1), axis=0).fillna(0).to_numpy()
    return normalize(centered)


def dataset_stats(ratings, movies):
    users = ratings["user_id"].nunique()
    return {
        "Users": f"{users:,}",
        "Movies": f"{len(movies):,}",
        "Ratings": f"{len(ratings):,}",
        "Mean rating": f"{ratings['rating'].mean():.2f} / 5",
        "Sparsity": f"{1 - len(ratings) / (users * len(movies)):.1%}",
    }
