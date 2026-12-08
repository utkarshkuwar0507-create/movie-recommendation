"""Load the original GroupLens data, fetching it when required."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile
import shutil
import ssl

import certifi
import pandas as pd

from config import DATA, DATA_URL, GENRES
from src.preprocessing import clean_ratings, clean_movies

RATING_COLUMNS = ["user_id", "movie_id", "rating", "timestamp"]
FILES = ("u.data", "u.item", "u1.base", "u1.test", "README")


def ensure_dataset(directory: Path = DATA, url: str = DATA_URL) -> Path:
    if all((directory / name).is_file() for name in FILES[:-1]):
        return directory

    try:
        directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory.parent) as temporary:
            staging = Path(temporary)
            archive = staging / "dataset.zip"
            context = ssl.create_default_context()
            context.load_verify_locations(certifi.where())
            with (
                urlopen(url, timeout=40, context=context) as response,
                archive.open("wb") as target,
            ):
                shutil.copyfileobj(response, target)
            with ZipFile(archive) as source:
                # Extract only the named MovieLens members.
                for name in FILES:
                    with source.open(f"ml-100k/{name}") as member:
                        with (staging / name).open("wb") as target:
                            shutil.copyfileobj(member, target)
            directory.mkdir(exist_ok=True)
            for name in FILES:
                (staging / name).replace(directory / name)
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        raise RuntimeError(
            f"Could not obtain MovieLens 100K. Check your connection or unzip "
            f"{url} into {directory.parent} and reload. Details: {exc}"
        ) from exc
    return directory


def read_ratings(path, movie_ids):
    raw = pd.read_csv(path, sep="\t", header=None, names=RATING_COLUMNS)
    return clean_ratings(raw, movie_ids)


def load_dataset():
    directory = ensure_dataset()
    columns = ["movie_id", "title", "release", "video_release", "url", *GENRES]
    raw = pd.read_csv(directory / "u.item", sep="|", encoding="latin-1",
                      header=None, names=columns, keep_default_na=False)
    movies = clean_movies(raw)
    return read_ratings(directory / "u.data", movies.index), movies


def load_split(movies):
    directory = ensure_dataset()
    return tuple(read_ratings(directory / name, movies.index)
                 for name in ("u1.base", "u1.test"))
