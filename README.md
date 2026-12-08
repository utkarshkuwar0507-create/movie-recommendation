# CineScope Movie Recommendation System

CineScope is a Streamlit movie discovery platform with preference-based recommendations,
a personal watchlist, and optional global metadata from TMDb. The MovieLens research
pages include user clustering, collaborative recommendations, and held-out model evaluation.

[Read the project report](docs/REPORT.md)

## Problem and objectives

The typical MovieLens user has rated only a fraction of the catalog. The project
uses shared rating patterns to suggest unseen movies, shows the rating evidence
behind each suggestion, and measures whether personalization improves retrieval
of known favorites over a catalog-wide baseline.

## Dataset

[GroupLens MovieLens 100K](https://grouplens.org/datasets/movielens/100k/)
contains 100,000 ratings on a 1–5 scale, 943 users, and 1,682 movie records. The
application reads `u.data` and `u.item`, plus the official `u1.base` and `u1.test`
files for evaluation. The original dataset README describes the collection and
terms. For academic citation, see Harper and Konstan,
[The MovieLens Datasets: History and Context](https://doi.org/10.1145/2827872).

The loader downloads the official archive and extracts the necessary files
into `data/ml-100k/` on first use. For an offline setup, download and extract the
[official archive](https://files.grouplens.org/datasets/movielens/ml-100k.zip)
so that `data/ml-100k/u.data` exists. If loading fails, the dashboard shows the
underlying error and offers a retry.

## Install and run

Open a terminal in the project directory. Use Python 3.10 or later. A virtual
environment is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

On macOS or Linux, activate with `source .venv/bin/activate` and run the same
install and launch commands. Open the local URL printed by Streamlit.

Generate the reproducible CSV and static comparison chart from the same split
using Matplotlib and Seaborn. Run the smoke tests after installing dependencies.

```console
python report.py
python -m tests.smoke
```

## Architecture and implementation

```text
GroupLens archive → loader → validated ratings and movie catalog
                             ├─ Full dataset → exploration and live recommendations
                             │   └─ User–movie matrix → normalized vectors → K-Means/PCA
                             │                       └─ cosine peers + cluster scores
                             └─ Official u1 split → train-only models → held-out metrics
                                                                    └─ dashboard and report
```

- **Preprocessing.** Reject missing or invalid IDs and ratings, deduplicate pairs
  by retaining the latest rating, and join movie titles and genres. Missing
  ratings remain NaN in the matrix. Sparsity is the share of user–movie pairs
  without a recorded rating.
- **Clustering.** Center each user's observed ratings around their own average,
  fill missing deviations with zero, and L2-normalize user vectors. Fit seeded
  K-Means for K=2 through K=8 and default to the highest silhouette score.
  Inertia supports an elbow comparison. PCA projects onto two display axes.
  Cluster genres count 4–5-star ratings. K-Means labels are arbitrary.
- **Popularity.** Use the catalog-wide movie average shrunk toward the global
  mean with a weight equivalent to 15 ratings.
- **Collaborative filtering.** Use up to 40 positive cosine neighbors. Shrink
  similarities for low co-rating overlap, then predict using weighted,
  mean-centered neighbor ratings blended with the movie's popularity estimate.
- **Cluster scoring.** Average ratings from the user's cluster and shrink the
  estimate toward the popularity score with a weight of 10.
- **Hybrid scoring.** Blend 65% collaborative and 35% cluster scores. Exclude
  movies already rated by the user and movies with no observed rating evidence.
  Resolve ties by rating count and then movie ID.

`src/` contains the data, modeling, evaluation, and chart modules. `pages/`
contains the dashboard views. The application caches fitted models in memory.
`models/` holds the generated evaluation report.

## Evaluation

The official first split has 80,000 training ratings and 20,000 held-out
ratings. The evaluation uses training data for user means, clusters, neighbors,
movie averages, and candidate eligibility. The full-data model powers dashboard
recommendations. It is evaluated through a separate training-only fit.

RMSE and MAE measure rating prediction error in stars. For ranking, a held-out
rating of 4 or 5 makes a movie relevant. Precision@K divides hits by K, recall@K
divides hits by the number of relevant test movies, and F1@K is their harmonic
mean. The three ranking metrics are macro-averaged across users with at least
one relevant test title. Ranked candidates include items rated in training that
the target user has yet to rate in training. Unlabeled titles cannot count as
hits. The metrics measure recovery of observed test favorites from a sparse
catalog. This is a fixed historical split and supports comparison under the
stated protocol. See `models/evaluation.csv` for the measured results.

In the recorded run, training selected seven clusters. The hybrid achieved the
highest Precision@10 (0.1489) and F1@10 (0.0719). Collaborative filtering
achieved the lowest RMSE (0.9696 stars), lowest MAE (0.7614 stars), and
highest Recall@10 (0.0648). Ranking metrics were averaged over 456 users.

## Demonstration

1. Open **MovieLens dataset snapshot** on the dashboard to view dataset counts, mean stars, and sparsity.
2. In **Dataset Explorer**, search for “Toy Story” and filter by Animation.
   Inspect the rating distribution, genre popularity, and two top-ten charts.
3. In **User Clustering**, change K, examine the PCA plot and diagnostics, and
   inspect a cluster's most popular genres and preferred titles.
4. In **Movie Recommendations**, choose a user, expand their rating history, and
   compare their top ten with another user's results.
5. In **Model Evaluation**, compare the four methods at several cutoffs. **About
   Project** summarizes the methods and future work.

## Future scope

Measure cold-start ranking quality, diversify results within the top ten, measure
catalog coverage, and use a more recent dataset with a chronological split.

## CineScope movie discovery

The app was tested with Python 3.12:

```powershell
pip install -r requirements.txt
streamlit run app.py
```

- **Dashboard and Movie Library** offer catalog search, filterable movie cards, genre shelves and industry shelves where metadata is available.
- **Find Your Movies** ranks matches by genre, language, mood, themes, favorites, and other selected preferences. Selecting an existing MovieLens user adds supported peer and cluster estimates and excludes their rated titles.
- **Personalized Results** shows score explanations, limiting filters, similar movies, and taste charts. MovieLens ratings and TMDb ratings retain their original scales.
- **Profile & Watchlist** saves preferences, favorites, watchlist entries and watched titles locally. Bookmark the profile page after it displays the profile token to return in a new session. Treat the token as private when sharing app access.
- **Global Movie Database** shows catalog coverage, runs resumable imports and exports local metadata as CSV.

### Enable global imports

Copy `.env.example` to `.env` and set `TMDB_API_KEY` to your TMDb v3 API key. Restart Streamlit and choose an import in **Global Movie Database**. Global and regional imports split by language and release year. Each pass commits completed pages and can be repeated to continue unfinished filters. **Update Movie Catalog** supports recent, popular, top-rated and upcoming feeds. Use **Enrich MovieLens titles** for an exact title/year match before linking a MovieLens title to a TMDb record. Review `industry_rules.json` to change country and language mappings.

The bundled MovieLens 100K data supplies the existing collaborative filtering, K-Means, and benchmark. TMDb imports are optional and add film metadata and imagery. Unverified languages and runtimes remain unavailable. SQLite stores global metadata and profiles at `data/cinema.sqlite3`. Keep that file to retain your catalog and profiles.

### Regression tests

```powershell
python -m unittest tests.smoke tests.test_cinema
```

Tests use the bundled dataset and mock TMDb import, retry and resume behavior. Live global coverage depends on the filters imported with a valid TMDb API key.



### Homepage picks and poster sources

The app opens with a favorites and genres form. Search the full local catalog
from that form, or use Advanced preferences for additional filters. The
research pages and catalog administration are available under About. The home
movie row shows TMDb weekly trends when the API is configured and reachable.
Otherwise it shows the dated worldwide box-office snapshot.

The bundled poster index matches MovieLens 100K titles and years to official
[MovieLens links](https://grouplens.org/datasets/movielens/latest/) and uses
TMDb image paths from the [published metadata snapshot](https://huggingface.co/datasets/ada-datadruids/full_tmdb_movies_dataset).
TMDb supplies the poster images. Films without a matched poster use a compact
text card.

## Run with Docker Compose

With Docker running, launch from the project directory:

```sh
docker compose up --build
```

Open http://127.0.0.1:8520. Set `CINESCOPE_PORT` in `.env` if that host
port is already in use. Compose passes through the optional `TMDB_API_KEY`
from your environment or `.env`.

The container uses the project's `data/` directory, so your existing
catalog, profiles, and watchlists stay available after a rebuild. If MovieLens
100K is missing, the app downloads the official archive on the first visit.

