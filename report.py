"""Generate a reproducible evaluation table and static chart for the project."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import seaborn as sns

from src.data_loader import load_dataset, load_split
from src.evaluation import evaluate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("models"))
    args = parser.parse_args()
    _, movies = load_dataset()
    train, test = load_split(movies)
    metrics, count, users = evaluate(train, test, movies)
    args.output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(args.output / "evaluation.csv", float_format="%.8f")
    sns.set_theme(style="whitegrid")
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    for ax, columns, title in zip(
        axes, [list(metrics.columns[:2]), list(metrics.columns[2:])],
        ["Rating error", "Top-10 retrieval"],
    ):
        long = metrics[columns].reset_index().melt(id_vars="Method", var_name="Metric",
                                                   value_name="Value")
        sns.barplot(data=long, x="Metric", y="Value", hue="Method", ax=ax)
        ax.set_title(title)
        ax.set_xlabel("")
        ax.set_ylabel("")
    handles, labels = axes[0].get_legend_handles_labels()
    for ax in axes:
        ax.get_legend().remove()
    fig.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False)
    fig.suptitle("MovieLens 100K · GroupLens u1 holdout")
    fig.savefig(args.output / "evaluation.png", dpi=180)
    plt.close(fig)
    print(f"Train: {len(train):,} · Test: {len(test):,} · Clusters: {count} · Ranking users: {users}")
    print(metrics.round(4).to_string())


if __name__ == "__main__":
    main()
