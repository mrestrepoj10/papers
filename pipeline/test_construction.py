"""What the construction map takes in, and where it files it. Run .venv/bin/python pipeline/test_construction.py."""
import unittest

import duckdb

import construction as c
from regroup import regroup

OFF_MAP = 11111      # a topic the map does not have
BIM = 11006          # "BIM and Construction Integration", where OpenAlex puts most of the THEMES
PROJECTS = 10395     # "Construction Project Management and Performance"
JCEM, AUTOMATION, INFORMATICS = 2764777209, 172073041, 112141509
IJPM = 69872077      # International Journal of Project Management


def file_under(title, topic=OFF_MAP, topics=(), venue=None):
    with duckdb.connect() as db:
        db.execute("create table w (title varchar, topic int, topics int[], venue_id bigint)")
        db.execute("insert into w values (?, ?, ?, ?)", [title, topic, list(topics) or [topic], venue])
        t = db.execute(f"select {c.topic_sql('w')} from w").fetchone()[0]
    return None if t is None else c.AREA_KEYS[dict(c.topic_area())[t]]


class Construction(unittest.TestCase):
    def test_whole_topics_need_no_title_rule(self):
        self.assertEqual(file_under("Causes of delay in large construction projects", 10395), "pm")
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

    def test_project_topic_without_it_projects(self):
        self.assertEqual(file_under("Project Success: A Multidimensional Strategic Concept", PROJECTS), "pm")
        self.assertIsNone(file_under("Behavioral Competencies of Information Technology Project Managers", PROJECTS))
        self.assertIsNone(file_under("Agile, Traditional, and Hybrid Approaches to Project Success", PROJECTS))
        self.assertIsNone(file_under("Risk management in software engineering teams", PROJECTS))
        for title in ["Agile management of construction projects", "Critical Success Factors for Project Management Information System in Construction",
                      "Knowledge-Based Scheduling Analysis Software for Highway Rehabilitation and Reconstruction Projects",
                      "On application of P3 software in management of construction program of thermal power plants"]:
            self.assertEqual(file_under(title, PROJECTS), "pm", title)

    def test_phrases_and_their_traps(self):
        self.assertEqual(file_under("Control effect of occupational hazards in construction project of a smelter"), "safe")
        self.assertIsNone(file_under("Medieval earthworks: understanding the castle ruins of England"))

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

    def test_journal_does_not_pull_work_out_of_its_own_stream(self):
        title = "Automated semantic segmentation of bridge point cloud based on local descriptor and machine learning"
        self.assertEqual(file_under(title, 11606, venue=AUTOMATION), "insp")
        self.assertEqual(file_under(title, venue=AUTOMATION), "scan")

    def test_themes_find_work_filed_elsewhere(self):
        self.assertEqual(file_under("Challenges in Line-of-Balance Scheduling"), "lean")
        self.assertEqual(file_under("Semantic Text Classification for Supporting Automated Compliance Checking in Construction"), "code")
        self.assertEqual(file_under("Automated Construction Progress Measurement Using a 4D Building Information Model and 3D Data"), "scan")
        self.assertEqual(file_under("Blockchain-Enabled Cash Flow Management System in Modular Construction Projects"), "offsite")
        self.assertEqual(file_under("Inter-module connections in multi-story modular buildings", BIM), "offsite")

    def test_themes_leave_other_fields_out(self):
        for title in ["Modular Construction of Time-Delay Neural Networks for Speech Recognition",
                      "Porphyrin building blocks for modular construction of bioorganic model systems",
                      "Modular construction of unramified p-extensions", "Modular Construction of Early Ediacaran Complex Life Forms",
                      "Camel single-domain antibodies as modular building units in bispecific constructs",
                      "Efficient Compliance Checking Using BPMN-Q and Temporal Logic",
                      "NLP-Based Automated Compliance Checking of Data Processing Agreements against GDPR",
                      "Progress Monitoring Measures in Mathematics: A Review of the Literature",
                      "Lookahead Planning and Latent Learning in a Classifier System", "Lean mass and bone density in older adults",
                      "Short-term thermoneutral housing alters glucose metabolism in lean and obese mice",
                      "An anomalous event detection method for a tunnel look-ahead ground prediction system",
                      "Construction of a Network Security Compliance Check and Situational Correlation Model",
                      "Real-Time Cooked Food Image Synthesis and Visual Cooking Progress Monitoring on Edge Devices",
                      "Stereolithography-Printed Porous Wicks: As-Built Versus As-Designed Performance",
                      "Off-site Production and On-site Labeling: Market and Welfare Implications of Geographic Indication Washing",
                      "Seismic risk assessment of steel volumetric modular buildings", "Sustainable retrofitting of large panel prefabricated buildings",
                      "As-built microstructure of laser powder bed fusion Ti-6Al-4V",
                      "A Scan-to-BIM Methodology Applied to Heritage Buildings"]:
            self.assertIsNone(file_under(title), title)

    def test_capital_projects(self):
        # real titles, with the topic OpenAlex gives them
        for topic, titles in {
            PROJECTS: ["Megaprojects and Risk: An Anatomy of Ambition", "Industrial Megaprojects: Concepts, Strategies, and Practices for Success",
                       "How common and how large are cost overruns in transport infrastructure projects?",
                       "Curbing Optimism Bias and Strategic Misrepresentation in Planning: Reference Class Forecasting in Practice",
                       "Critical Activities in the Front-End Planning Process", "Analysis of the Front-End Loading of Alberta Mega Oil Sands Projects",
                       "Earned Value Project Management Method and Extensions", "Quantifying schedule risk in construction projects using Bayesian belief networks",
                       "Development of project cost contingency estimation model using risk analysis and fuzzy expert system",
                       "Causes of delay in Iranian oil and gas projects: a root cause analysis",
                       "Investigation into the performance of oil and gas projects", "Underestimating Costs in Public Works Projects: Error or Lie?",
                       "Risks, Classification of Estimates, and Contingency Management",
                       "Project success and project team management: Evidence from capital projects in the process industries"],
            OFF_MAP: ["A Conceptual Approach to Cost Forecasting and Financial Planning in Complex Oil and Gas Projects",
                      "Developing a novel artificial intelligence model to estimate the capital cost of mining projects using deep neural network",
                      "Real options in metal mining project valuation: Review of literature", "Real options in real estate development",
                      "An analytic network process for risks assessment in commercial real estate development",
                      "Cost Overruns and Demand Shortfalls in Urban Rail and Other Infrastructure"],
        }.items():
            for title in titles:
                self.assertEqual(file_under(title, topic), "capital", title)

    def test_running_the_work_is_not_capital_projects(self):
        for title in ["Causes of delay in large construction projects", "Critical success factors for construction projects",
                      "Factors affecting construction labour productivity", "Project portfolio management in practice and in context",
                      "The relationship between project governance and project success"]:
            self.assertEqual(file_under(title, PROJECTS), "pm", title)
        self.assertEqual(file_under("Managing public-private megaprojects: Paradoxes, complexity, and project design", 11939), "ppp")
        self.assertEqual(file_under("Project schedule risk management through building information modelling", BIM), "bim")
        self.assertEqual(file_under("Life-Cycle-Cost Comparison of Trenchless and Conventional Open-Cut Pipeline Construction Projects", 14138), "cost")
        self.assertEqual(file_under("Performance of tunnel lining at a hydropower project", 12482), "tunnel")
        self.assertEqual(file_under("Management Thinking in the Earned Value Method System and the Last Planner System", PROJECTS), "lean")

    def test_capital_projects_leave_other_fields_out(self):
        for title in ["The Human Capital Project", "Banks versus Venture Capital: Project Evaluation, Screening, and Expropriation",
                      "How large are software cost overruns? A review of the 1994 CHAOS report", "Stage-gate systems: A new tool for managing new products",
                      "A biochemical approach to the problem of aging: Megaproject on membrane-penetrating ions",
                      "Low-cost contingency management for treating cocaine- and opioid-abusing methadone patients",
                      "DELIVER! - An educational software game for teaching Earned Value Management",
                      "Oil and Gas Projects in the Western Amazon: Threats to Wilderness, Biodiversity, and Indigenous Peoples",
                      "Why do some communities resist mining projects while others do not?", "The Role of Domain Knowledge in a Large Scale Data Mining Project",
                      "PM2: A Process Mining Project Methodology", "Effects of Mine Development on Woodland Caribou Distribution",
                      "Employment Subcenters and Subsequent Real Estate Development in Suburban Chicago",
                      "Policing L.A.'s Skid Row: Crime and Real Estate Development in Downtown Los Angeles",
                      "The impact of project portfolio management on information technology projects", "House prices and credit constraints",
                      "Enhanced oil recovery by surfactant flooding in offshore reservoirs", "A review of drilling fluids for deep oil wells",
                      "A fuzzy approach to R&D project portfolio selection", "Applying the earned value management to evaluate the efficiency of an enterprise resource planning system",
                      "Sediment Budget and Sediment Trap efficiency of Baglihar Hydroelectric project Reservoir", "Health care cost growth and the economic burden on families",
                      "Hospital cost growth after mergers", "Analog front-end design for energy harvesting", "Real estate portfolio optimization with REITs",
                      "Contingency reserves in power systems with high wind energy", "Infrastructure investment and economic growth in China"]:
            self.assertIsNone(file_under(title), title)
        # in every industry's project management journal, the title must name one that builds
        self.assertEqual(file_under("Governance frameworks for public project development and estimation in Norwegian roads", venue=IJPM), "capital")
        self.assertIsNone(file_under("Leadership styles of project managers", venue=IJPM))
        self.assertIsNone(file_under("Agile teams and trust in software projects", venue=IJPM))

    def test_broad_journal_needs_a_construction_title(self):
        self.assertEqual(file_under("Big Data in the construction industry: A review", venue=INFORMATICS), "bim")
        self.assertEqual(file_under("Deep learning for excavator activity recognition", venue=INFORMATICS), "ai")
        self.assertIsNone(file_under("Twin yard crane scheduling in automated container terminals", venue=INFORMATICS))
        self.assertIsNone(file_under("Resource prediction for software-defined radio infrastructures", venue=INFORMATICS))
        self.assertIsNone(file_under("Construction of a knowledge graph for machine tool maintenance", venue=INFORMATICS))

    def test_short_names_fit(self):
        for _, short in c.AREAS.values():
            self.assertLessEqual(len(short), 26)     # as corpus.short_name
        for name, _ in c.GROUPS.values():
            self.assertLessEqual(len(name.replace("&", "").split()), 4)

    def test_regroup_needs_neighbours(self):
        # left to right on the map built on 2027-01-01
        built = "fail safe ppp capital pm lean cost code bim scan offsite ai print waste durab insp shm road dam ground tunnel".split()
        ids = {k: i for i, k in enumerate(c.AREA_KEYS)}
        bands = {"areas": [{"id": ids[k], "key": k, "rank": r, "group": 0, "slot": 0, "papers": 1} for r, k in enumerate(built)]}
        meta = {"areas": [{"id": i, "key": k, "name": k, "group": 0} for k, i in ids.items()]}
        new_meta, new_bands = regroup(meta, bands, c.groups())
        self.assertEqual([g["slot"] for g in new_meta["groups"]], list(range(len(c.GROUPS))))
        slot = {g["id"]: g["slot"] for g in new_bands["groups"]}
        name = {g["id"]: g["name"] for g in new_bands["groups"]}
        for a in new_bands["areas"]:
            self.assertEqual(a["slot"], slot[a["group"]])
            self.assertIn(a["key"], dict(c.GROUPS.values())[name[a["group"]]])
        with self.assertRaises(ValueError):
            regroup(meta, bands, [{"key": "x", "name": "X", "areas": [ids["fail"], ids["tunnel"]]},
                                  {"key": "y", "name": "Y", "areas": [i for k, i in ids.items() if k not in ("fail", "tunnel")]}])


if __name__ == "__main__":
    unittest.main()
