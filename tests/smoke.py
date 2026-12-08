"""Run from the project directory with python -m tests.smoke."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from config import ROOT
from src.clustering import fit_candidates, project_users
from src.data_loader import ensure_dataset, load_dataset, load_split
from src.evaluation import evaluate
from src.preprocessing import clean_ratings, rating_features, rating_matrix
from src.recommendation import METHODS, Recommender


class SmokeTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ratings, cls.movies = load_dataset()

    def test_download_error(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            url = (folder / "missing.zip").as_uri()
            with self.assertRaisesRegex(RuntimeError, "Could not obtain MovieLens"):
                ensure_dataset(folder / "ml-100k", url)

    def test_preparation_and_clustering(self):
        self.assertEqual(len(self.ratings), 100_000)
        self.assertEqual(self.ratings["user_id"].nunique(), 943)
        self.assertEqual(len(self.movies), 1_682)
        dirty = pd.DataFrame([(1, 1, 4, 100), (1, 1, 5, 101), (2, 1, 6, 102),
                              (3, 9999, 4, 103), (1.5, 1, 4, 104), (None, 1, 1, 1)],
                             columns=self.ratings.columns)
        cleaned = clean_ratings(dirty, self.movies.index)
        self.assertEqual(cleaned["rating"].tolist(), [5])
        matrix = rating_matrix(self.ratings, self.movies.index)
        self.assertEqual(matrix.shape, (943, 1682))
        self.assertEqual(int(matrix.count().sum()), 100_000)
        features = rating_features(matrix)
        models, stats = fit_candidates(features, [2, 3])
        self.assertEqual(len(set(models[3].labels_)), 3)
        self.assertTrue(stats["Silhouette"].between(-1, 1).all())
        self.assertEqual(project_users(features, matrix.index).shape, (943, 2))
        engine = Recommender(matrix, features, models[3].labels_, self.movies)
        for user in (1, 42, 943):
            recommendations = engine.recommend(user)
            seen = self.ratings.loc[self.ratings["user_id"].eq(user), "movie_id"]
            self.assertEqual(len(recommendations), 10)
            self.assertFalse(recommendations.index.isin(seen).any())
            self.assertTrue(recommendations["score"].between(1, 5).all())
            self.assertTrue(recommendations["score"].is_monotonic_decreasing)
            self.assertTrue(recommendations["explanation"].str.len().gt(10).all())
        self.assertFalse(engine.recommend(1).index.equals(engine.recommend(42).index))

    def test_held_out_evaluation(self):
        train, test = load_split(self.movies)
        self.assertEqual((len(train), len(test)), (80_000, 20_000))
        metrics, count, users = evaluate(train, test, self.movies)
        self.assertEqual(tuple(metrics.index), METHODS)
        self.assertIn(count, range(2, 9))
        self.assertGreater(users, 0)
        self.assertTrue(np.isfinite(metrics.to_numpy()).all())
        self.assertTrue((metrics["RMSE"] >= metrics["MAE"]).all())
        self.assertTrue(metrics.iloc[:, 2:].apply(lambda col: col.between(0, 1)).all().all())
        with self.assertRaisesRegex(ValueError, "overlapping"):
            evaluate(train, train.iloc[:1], self.movies)

    def test_navigation_and_controls(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Find a movie")
        pages = [
            ("1_Dataset_Explorer", "Dataset Explorer"),
            ("2_User_Clustering", "User Clustering"),
            ("3_Movie_Recommendations", "Movie Recommendations"),
            ("4_Model_Evaluation", "Model Evaluation"),
            ("5_About_Project", "About Project"),
        ]
        for filename, title in pages:
            app.switch_page(f"pages/{filename}.py").run()
            self.assertFalse(app.exception, filename)
            self.assertFalse(app.error, filename)
            self.assertEqual(app.title[0].value, title)
            if filename.startswith("1_"):
                app.text_input[0].set_value("Toy Story")
                app.multiselect[0].set_value(["Animation"])
                app.run()
                self.assertEqual(len(app.dataframe[0].value), 1)
                self.assertEqual(len(app.get("plotly_chart")), 4)
            elif filename.startswith("2_"):
                app.selectbox[0].set_value(4).run()
                self.assertFalse(app.exception)
                self.assertEqual(len(app.get("plotly_chart")), 3)
            elif filename.startswith("3_"):
                app.selectbox[0].set_value(42).run()
                self.assertFalse(app.exception)
                self.assertIn("of 4", app.metric[0].value)
            elif filename.startswith("4_"):
                app.selectbox[0].set_value(5).run()
                self.assertFalse(app.exception)
                self.assertIn("Precision@5", [item.label for item in app.metric])


if __name__ == "__main__":
    main()

