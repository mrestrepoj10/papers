"""What the construction map takes in, and where it files it. Run .venv/bin/python pipeline/test_construction.py."""
import unittest

import duckdb

import construction as c

OFF_MAP = 11111      # a topic the map does not have
BIM = 11006          # "BIM and Construction Integration", where OpenAlex puts most of the THEMES
JCEM, AUTOMATION, INFORMATICS = 2764777209, 172073041, 112141509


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

    def test_themes_come_before_topics(self):
        # real titles, with the topic OpenAlex gives them
        for area, titles in {
            "offsite": ["Critical review of the research on the management of prefabricated construction",
                        "Design in Modular Construction", "Life cycle performance of modular buildings: A critical review",
                        "Leading UK housebuilders' utilization of offsite construction methods",
                        "Application of Modular Construction in High-Rise Buildings"],
            "lean": ["What Is Lean Construction", "Work-flow planning with location-based scheduling and 4D CAD",
                     "Building information modelling based Last Planner System tool"],
            "code": ["Automatic rule-based checking of building designs", "Classification of rules for automated BIM rule checking development",
                     "Automated code compliance checking based on BIM and knowledge graph"],
            "scan": ["The value of integrating Scan-to-BIM and Scan-vs-BIM techniques", "Methods for automatically modeling and representing as-built BIMs",
                     "Computer vision-based construction progress monitoring"],
            "bim": ["Building Information Modeling (BIM): Trends, Benefits, Risks, and Challenges for the AEC Industry"],
        }.items():
            for title in titles:
                self.assertEqual(file_under(title, BIM), area, title)
        self.assertEqual(file_under("Lookahead Planning: The Missing Link in Production Control", 10395), "lean")
        self.assertEqual(file_under("Causes of delay in large construction projects", 10395), "pm")

    def test_themes_find_work_filed_elsewhere(self):
        self.assertEqual(file_under("Challenges in Line-of-Balance Scheduling"), "lean")
        self.assertEqual(file_under("Semantic Text Classification for Supporting Automated Compliance Checking in Construction"), "code")
        self.assertEqual(file_under("Automated Construction Progress Measurement Using a 4D Building Information Model and 3D Data"), "scan")
        self.assertEqual(file_under("Inter-module connections in multi-story modular buildings"), "offsite")

    def test_themes_leave_other_fields_out(self):
        for title in ["Modular Construction of Time-Delay Neural Networks for Speech Recognition",
                      "Porphyrin building blocks for modular construction of bioorganic model systems",
                      "Modular construction of unramified p-extensions", "Modular Construction of Early Ediacaran Complex Life Forms",
                      "Camel single-domain antibodies as modular building units in bispecific constructs",
                      "Efficient Compliance Checking Using BPMN-Q and Temporal Logic",
                      "NLP-Based Automated Compliance Checking of Data Processing Agreements against GDPR",
                      "Progress Monitoring Measures in Mathematics: A Review of the Literature",
                      "Lookahead Planning and Latent Learning in a Classifier System", "Lean mass and bone density in older adults",
                      "As-built microstructure of laser powder bed fusion Ti-6Al-4V",
                      "A Scan-to-BIM Methodology Applied to Heritage Buildings"]:
            self.assertIsNone(file_under(title), title)

    def test_broad_journal_needs_a_construction_title(self):
        self.assertEqual(file_under("Big Data in the construction industry: A review", venue=INFORMATICS), "bim")
        self.assertEqual(file_under("Deep learning for excavator activity recognition", venue=INFORMATICS), "ai")
        self.assertIsNone(file_under("Construction of a knowledge graph for machine tool maintenance", venue=INFORMATICS))

    def test_short_names_fit(self):
        for _, short in c.AREAS.values():
            self.assertLessEqual(len(short), 26)     # as corpus.short_name
        for name, _ in c.GROUPS.values():
            self.assertLessEqual(len(name.replace("&", "").split()), 4)


if __name__ == "__main__":
    unittest.main()
