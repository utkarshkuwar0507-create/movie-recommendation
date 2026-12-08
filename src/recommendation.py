"""Score unseen films using peers, cluster ratings, and a shared prior."""
import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from threadpoolctl import threadpool_limits

METHODS = ("Popularity", "Collaborative", "Cluster", "Hybrid")


class Recommender:
    def __init__(self, matrix, features, labels, movies):
        self.movies = movies
        self.users = matrix.index
        self.membership = pd.Series(labels + 1, index=self.users, name="Cluster")
        self.rated = matrix.notna().to_numpy()
        self.values = matrix.fillna(0).to_numpy()
        self.means = matrix.mean(axis=1).to_numpy()
        self.centered = np.where(self.rated, self.values - self.means[:, None], 0)
        self.counts = self.rated.sum(axis=0)
        global_mean = self.values.sum() / self.counts.sum()
        self.prior = (self.values.sum(axis=0) + 15 * global_mean) / (self.counts + 15)

        self.cluster_scores, self.cluster_support = {}, {}
        for cluster in self.membership.unique():
            members = self.membership.to_numpy() == cluster
            count = self.rated[members].sum(axis=0)
            self.cluster_support[cluster] = count
            self.cluster_scores[cluster] = (
                self.values[members].sum(axis=0) + 10 * self.prior
            ) / (count + 10)

        with threadpool_limits(limits=1):
            similarity = cosine_similarity(features)
            observed = self.rated.astype(float)
            overlap = observed @ observed.T
        self.similarity = np.maximum(similarity, 0) * overlap / (overlap + 10)
        np.fill_diagonal(self.similarity, 0)

    def scores(self, user_id):
        idx = self.users.get_loc(user_id)
        neighbors = np.argsort(-self.similarity[idx], kind="stable")[:40]
        weights = self.similarity[idx, neighbors]
        support = np.einsum("i,ij->j", weights, self.rated[neighbors])
        deviations = np.einsum("i,ij->j", weights, self.centered[neighbors])
        # A small prior weight makes low-support predictions less volatile.
        peer = (support * self.means[idx] + deviations + 0.2 * self.prior) / (
            support + 0.2
        )
        peer = np.clip(peer, 1, 5)
        cluster = self.cluster_scores[self.membership.loc[user_id]]
        scores = dict(zip(METHODS, (self.prior, peer, cluster, 0.65 * peer + 0.35 * cluster)))
        neighbor_counts = self.rated[neighbors[weights > 0]].sum(axis=0)
        return scores, neighbor_counts

    def rank(self, user_id, scores, k):
        candidate = np.flatnonzero(~self.rated[self.users.get_loc(user_id)] & (self.counts > 0))
        ranked = np.lexsort((candidate, -self.counts[candidate], -scores[candidate]))
        return candidate[ranked[:k]]

    def recommend(self, user_id, k=10):
        scores, neighbor_counts = self.scores(user_id)
        selected = self.rank(user_id, scores["Hybrid"], k)
        cluster = self.membership.loc[user_id]
        result = self.movies.iloc[selected].copy()
        result["score"] = scores["Hybrid"][selected]
        result["explanation"] = [
            f"{neighbor_counts[i]} similar users and {self.cluster_support[cluster][i]} "
            f"members of cluster {cluster} rated this title. "
            f"Peer estimate {scores['Collaborative'][i]:.2f}, "
            f"cluster estimate {scores['Cluster'][i]:.2f}."
            if neighbor_counts[i] or self.cluster_support[cluster][i]
            else "The score uses the catalog estimate because peer and cluster ratings are unavailable."
            for i in selected
        ]
        return result
