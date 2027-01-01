"""What the construction map takes in, and where it files it. Run .venv/bin/python pipeline/test_construction.py."""
import unittest

import duckdb

import construction as c

OFF_MAP = 11111      # a topic the map does not have
JCEM, AUTOMATION = 2764777209, 172073041


def file_under(title, topic=OFF_MAP, topics=(), venue=None):
    with duckdb.connect() as db:
        db.execute("create table w (title varchar, topic int, topics int[], venue_id bigint)")
        db.execute("insert into w values (?, ?, ?, ?)", [title, topic, list(topics) or [topic], venue])
        t = db.execute(f"select {c.topic_sql('w')} from w").fetchone()[0]
    return None if t is None else c.AREA_KEYS[dict(c.topic_area())[t]]


class Construction(unittest.TestCase):
    def test_whole_topics_need_no_title_rule(self):
        self.assertEqual(file_under("Megaprojects and Risk", 10395), "pm")
        self.assertEqual(file_under("Face stability with pressure-balanced shields", 12482), "tunnel")

    def test_broad_topics_need_a_construction_title(self):
        self.assertEqual(file_under("Factors affecting safety performance on construction sites", 10809), "safe")
        self.assertIsNone(file_under("Safety climate in industrial organizations", 10809))
        self.assertEqual(file_under("EXPRESS to OWL for construction industry", 10215), "bim")
        self.assertIsNone(file_under("A translation approach to portable ontologies", 10215))
        # "construction of" something else is not construction work
        self.assertIsNone(file_under("Construction of deep networks for image recognition", 10036))
        self.assertEqual(file_under("Detection of workers on construction sites", 10036), "ai")

    def test_phrases_find_work_filed_elsewhere(self):
        self.assertEqual(file_under("Large language models for construction projects"), "ai")
        self.assertEqual(file_under("Blockchain: hype or real in the construction industry?"), "bim")
        self.assertEqual(file_under("Wage growth in the construction sector"), "pm")
        self.assertIsNone(file_under("The social construction of technology"))
        self.assertIsNone(file_under("Test construction and validation"))

    def test_journals(self):
        self.assertIsNone(file_under("Detecting rebar with deep learning"))
        self.assertEqual(file_under("Detecting rebar with deep learning", venue=AUTOMATION), "ai")
        self.assertEqual(file_under("Detecting rebar", venue=AUTOMATION), "bim")
        self.assertEqual(file_under("Detecting rebar", venue=JCEM), "pm")
        # one of the paper's other topics is a better guide than the journal
        self.assertEqual(file_under("Detecting rebar", topics=[OFF_MAP, 11606], venue=JCEM), "insp")

    def test_short_names_fit(self):
        for _, short in c.AREAS.values():
            self.assertLessEqual(len(short), 26)     # as corpus.short_name
        for name, _ in c.GROUPS.values():
            self.assertLessEqual(len(name.replace("&", "").split()), 4)


if __name__ == "__main__":
    unittest.main()
