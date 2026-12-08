# CineScope project report

## Abstract

CineScope is a Streamlit app for discovering movies from a user's favorite
titles and genres. It explains individual matches and lets users save movies
to a watchlist. The project also benchmarks four MovieLens recommendation
methods on held-out ratings.

## 1. Application workflow

1. **Choose preferences.** Select favorite films or genres from the homepage.
   Advanced preferences add filters for language, industry, release period, and
   other fields where the catalog has the required metadata.
2. **Review the analysis.** The results page summarizes the selected
   preferences and explains why individual titles matched.
3. **Explore recommendations.** Browse suggestions, find similar movies, or
   save titles to a watchlist.

The homepage uses the TMDb weekly trending feed when available. Otherwise it
shows a dated worldwide box-office snapshot. Local profiles and watchlists are
stored in SQLite.

## 2. Data and recommendation methods

MovieLens 100K supplies 100,000 ratings from 943 users across 1,682 movie records
for the research benchmark. The app can enrich the movie catalog with optional
TMDb metadata. The preference form can rank content from favorites and filters
before a user has any rating history.

The benchmark compares a regularized popularity baseline, cosine-neighbor
collaborative filtering, K-Means cluster scoring, and a hybrid that combines
65% collaborative and 35% cluster scores. The official GroupLens u1 split uses
80,000 training ratings and 20,000 held-out ratings. Ranking metrics use a
top-10 cutoff and average across 456 users with at least one relevant
held-out movie. Ratings of 4 or 5 count as relevant.

## 3. Benchmark results

| Method | RMSE ↓ | MAE ↓ | Precision@10 ↑ | Recall@10 ↑ | F1@10 ↑ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Popularity | 1.0467 | 0.8403 | 0.1474 | 0.0575 | 0.0691 |
| Collaborative | **0.9696** | **0.7614** | 0.1425 | **0.0648** | 0.0713 |
| Cluster | 1.0366 | 0.8307 | 0.1399 | 0.0552 | 0.0671 |
| Hybrid | 0.9713 | 0.7697 | **0.1489** | 0.0599 | **0.0719** |

The hybrid led on Precision@10 and F1@10. Collaborative filtering led on
rating error and Recall@10. These results describe the historical MovieLens
benchmark. They do not measure the quality of the homepage preference flow
or rankings for titles imported from TMDb.

![Comparison charts for rating error and top-10 retrieval](../models/evaluation.png)

[Download the benchmark results as CSV](../models/evaluation.csv)

## 4. Reproduce the evaluation

Install the dependencies using the [project setup instructions](../README.md#install-and-run),
then run:

```sh
python report.py
python -m unittest tests.smoke tests.test_cinema
```

The first command regenerates the result table and chart. See the
[Docker Compose instructions](../README.md#run-with-docker-compose) to launch
the app in a container.
