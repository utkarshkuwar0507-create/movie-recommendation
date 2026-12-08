from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "ml-100k"
DATA_URL = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"
SEED = 42
CLUSTER_COUNTS = range(2, 9)
GENRES = ("Unknown", "Action", "Adventure", "Animation", "Children's", "Comedy",
          "Crime", "Documentary", "Drama", "Fantasy", "Film-Noir", "Horror",
          "Musical", "Mystery", "Romance", "Sci-Fi", "Thriller", "War", "Western")
