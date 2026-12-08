"""Evaluate rating accuracy and full-catalog retrieval on held-out data."""
import numpy as np
import pandas as pd

from config import CLUSTER_COUNTS
from src.clustering import fit_candidates
from src.preprocessing import rating_features, rating_matrix
from src.recommendation import METHODS, Recommender


def evaluate(train, test, movies, k=10):
    if len(train.merge(test, on=["user_id", "movie_id"])):
        raise ValueError("Train and test contain overlapping user–movie pairs.")
    if not set(test["user_id"]).issubset(train["user_id"]):
        raise ValueError("The evaluation split requires a training history for every test user.")
    matrix = rating_matrix(train, movies.index)
    features = rating_features(matrix)
    models, diagnostics = fit_candidates(features, CLUSTER_COUNTS)
    count = int(diagnostics["Silhouette"].idxmax())
    engine = Recommender(matrix, features, models[count].labels_, movies)
    errors = {method: [] for method in METHODS}
    retrieval = {method: [] for method in METHODS}
    for user_id, held_out in test.groupby("user_id"):
        scores, _ = engine.scores(user_id)
        indices = movies.index.get_indexer(held_out["movie_id"])
        truth = held_out["rating"].to_numpy()
        relevant = indices[truth >= 4]
        for method, estimates in scores.items():
            errors[method].extend(estimates[indices] - truth)
            if relevant.size:
                selected = engine.rank(user_id, estimates, k)
                hits = np.intersect1d(selected, relevant, assume_unique=True).size
                precision = hits / k
                recall = hits / relevant.size
                f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
                retrieval[method].append((precision, recall, f1))

    rows = []
    for method in METHODS:
        error = np.asarray(errors[method])
        precision, recall, f1 = np.mean(retrieval[method], axis=0)
        rows.append({"Method": method, "RMSE": np.sqrt(np.mean(error ** 2)),
                     "MAE": np.mean(np.abs(error)), f"Precision@{k}": precision,
                     f"Recall@{k}": recall, f"F1@{k}": f1})
    return pd.DataFrame(rows).set_index("Method"), count, len(retrieval["Hybrid"])
