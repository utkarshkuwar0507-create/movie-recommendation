"""Offline tests for global discovery, strict ranking and Streamlit navigation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import requests
from streamlit.testing.v1 import AppTest

from config import ROOT
from src import cinema
from src.data_loader import load_dataset
from src.preferences import recommend


class CinemaTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patcher = patch.object(cinema, "DB", Path(temp.name) / "test.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_filter_actual_catalog(self):
        catalogue = cinema.catalog(*load_dataset())
        selected = []
        for genres in (["Action", "Sci-Fi"], ["Romance", "Drama"], ["Comedy", "Animation"]):
            results, _ = recommend(catalogue, {"genres": genres, "all_genres": True, "limit": 5})
            self.assertTrue(results)
            self.assertTrue(all(set(genres) <= set(row["genres"]) for row in results))
            selected.append({row["id"] for row in results})
        self.assertEqual(len({frozenset(group) for group in selected}), 3)
        target = next(iter(selected[0]))
        rows, _ = recommend(catalogue, {"disliked": [target], "limit": len(catalogue)})
        self.assertNotIn(target, {row["id"] for row in rows})
        rows, rules = recommend(catalogue, {"languages": ["hi"], "strict_language": True,
                                          "years": [2001, 2020], "runtime": [90, 150]})
        self.assertFalse(rows)
        self.assertGreater(rules["strict language"], 0)
        self.assertGreater(rules["runtime"], 0)
        rows, _ = recommend(catalogue, {"moods": ["Funny and Entertaining"]}, history=selected[0])
        self.assertTrue(selected[0].isdisjoint(row["id"] for row in rows))
        self.assertTrue(all(0 <= row["score"] <= 1 for row in rows))

    def test_deduplication_resume_and_classification(self):
        client = Mock()
        first = {"results": [{"id": 550, "title": "Fight Club"}], "total_pages": 2}
        second = {"results": [{"id": 550, "title": "Fight Club"}], "total_pages": 2}
        details = {"id": 550, "title": "Fight Club", "release_date": "1999-10-15",
                   "original_language": "en", "origin_country": ["US"],
                   "genres": [{"name": "Drama"}]}
        client.get.side_effect = [first, details, RuntimeError("network"), second]
        self.assertEqual(cinema.ingest("discover/movie", {}, client=client), (1, 0, False))
        with self.assertRaisesRegex(RuntimeError, "network"):
            cinema.ingest("discover/movie", {}, client=client)
        self.assertEqual(cinema.ingest("discover/movie", {}, client=client), (0, 1, True))
        with cinema.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM movies").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT next_page FROM sync").fetchone()[0], 3)
        self.assertEqual(cinema.industry_labels(["IN", "FR"], "ta"), ["French Cinema", "Tamil Cinema"])
        self.assertEqual(cinema.industry_labels(["JP"], "hi"), ["Japanese Cinema"])
        self.assertEqual(cinema.industry_labels([], "hi"), ["Other / Unclassified"])

    def test_retry_and_persistence(self):
        api = cinema.TMDb()
        api.key = "test-key"
        api.session = Mock()
        api.session.get.side_effect = [
            requests.Timeout(),
            Mock(status_code=429, headers={"Retry-After": "0"}),
            Mock(status_code=200, json=Mock(return_value={"results": []})),
        ]
        with patch.object(cinema.time, "sleep") as sleep:
            self.assertEqual(api.get("search/movie"), {"results": []})
            self.assertEqual(sleep.call_count, 2)
        cinema.save_profile("test", {"genres": ["Drama"]})
        self.assertEqual(cinema.load_profile("test")["genres"], ["Drama"])
        cinema.save_profile("test", {"watched": ["lens:1"]})
        self.assertEqual(cinema.load_profile("test"), {"watched": ["lens:1"]})

    def test_trending_feed_and_dated_fallback(self):
        from src.trending import weekly_trending

        weekly_trending.clear()
        self.addCleanup(weekly_trending.clear)
        with patch("src.trending.TMDb") as client:
            client.return_value.key = "test"
            client.return_value.get.return_value = {"results": [
                {"id": 42, "title": "Test title", "release_date": "2026-04-08", "poster_path": "/test.jpg"},
            ]}
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
            self.assertFalse(app.exception)
            client.return_value.get.assert_called_once_with("trending/movie/week")
            self.assertIn("Trending this week", [item.value for item in app.subheader])
            self.assertTrue(any("themoviedb.org/movie/42" in block.value for block in app.markdown))
            weekly_trending.clear()
            client.return_value.get.side_effect = RuntimeError("Feed unavailable")
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Popular at the box office", [item.value for item in app.subheader])
            self.assertTrue(any("saved 2026-12-03" in item.value for item in app.caption))

    def test_home_form_uses_favorites_and_genres(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Find a movie")
        self.assertEqual([choice.label for choice in app.checkbox][:2], ["Toy Story", "Star Wars"])
        self.assertEqual(sum("class=\"favorite-poster\"" in block.value for block in app.markdown), 6)
        submit = next(button for button in app.button if button.label == "Show my recommendations")
        submit.click().run()
        self.assertTrue(app.error)
        next(choice for choice in app.checkbox if choice.label == "Star Wars").set_value(True)
        app.get("pills")[0].set_value(["Sci-Fi"])
        next(button for button in app.button if button.label == "Show my recommendations").click().run()
        self.assertFalse(app.exception)
        saved = cinema.load_profile(app.session_state["cinema_profile"])
        self.assertEqual(saved["favorites"], ["lens:50"])
        self.assertEqual(saved["genres"], ["Sci-Fi"])
        app.switch_page("pages/8_Personalized_Results.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Movies for you")
        cards = [block.value for block in app.markdown if '<article class="film-card">' in block.value]
        self.assertTrue(cards)
        self.assertTrue(all("Sci-Fi" in card and "Star Wars (1977)" not in card for card in cards))


    def test_navigation_and_generation(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        for filename in (
            "7_Movie_Library", "9_Global_Movie_Database", "10_Profile_and_Watchlist",
            "6_Find_Your_Movies",
        ):
            app.switch_page(f"pages/{filename}.py").run()
            self.assertFalse(app.exception, filename)
        app.get("pills")[0].set_value(["Action"]).run()
        next(button for button in app.button if button.label == "Get My Personalized Movies").click().run()
        self.assertFalse(app.exception)
        app.switch_page("pages/8_Personalized_Results.py").run()
        self.assertFalse(app.exception)
        button = next(button for button in app.button if button.label == "+ Watchlist")
        button.click().run()
        app.switch_page("pages/10_Profile_and_Watchlist.py").run()
        self.assertEqual(len(app.multiselect[0].options), 1)
        saved = cinema.load_profile(app.session_state["cinema_profile"])
        app.multiselect[0].set_value(saved["watchlist"]).run()
        next(button for button in app.button if button.label == "Mark selected as watched").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.multiselect[0].options)


