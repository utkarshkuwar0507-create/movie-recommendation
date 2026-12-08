"""Fit candidate K-Means models and project users into two dimensions."""
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from threadpoolctl import threadpool_limits

from config import SEED


def fit_candidates(features, counts):
    models, rows = {}, []
    # Small models run faster without oversubscribing BLAS/OpenMP threads.
    with threadpool_limits(limits=1):
        for count in counts:
            fitted = KMeans(n_clusters=count, n_init=10, random_state=SEED)
            fitted.fit(features)
            models[count] = fitted
            rows.append({"Clusters": count, "Inertia": fitted.inertia_,
                         "Silhouette": silhouette_score(features, fitted.labels_)})
    return models, pd.DataFrame(rows).set_index("Clusters")


def project_users(features, users):
    with threadpool_limits(limits=1):
        coords = PCA(n_components=2, svd_solver="randomized",
                     random_state=SEED).fit_transform(features)
    return pd.DataFrame(coords, index=users, columns=["PC 1", "PC 2"])


def cluster_profile(ratings, movies, membership, cluster):
    members = membership.index[membership.eq(cluster)]
    group = ratings.loc[ratings["user_id"].isin(members)]
    stats = group.groupby("movie_id")["rating"].agg(["size", "mean"]).join(movies)
    liked = group.loc[group["rating"].ge(4)].join(movies["genres"], on="movie_id")
    genres = liked["genres"].str.split(" | ", regex=False).explode().value_counts()
    return group, stats, genres
