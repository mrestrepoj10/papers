"""The civil engineering construction map: what goes on it, and in which stream.

OpenAlex has no single field for construction. Project delivery sits under
management science, site safety under safety research, BIM under building, and
tunnels and pavements under civil engineering. So this map is picked by hand
instead of by subfield. A work is on it if any of these holds:

  1. its primary topic is one of ours (TOPICS);
  2. its primary topic is broader than construction, such as occupational
     safety in every industry, and its title says it is about construction
     (BROAD);
  3. it appeared in a construction journal (JOURNALS), or its title uses a
     construction phrase (WORKS), whatever topic OpenAlex gave it. That is how
     work on AI, ontologies or contracts filed elsewhere is found.

corpus.py then adopts outside papers that these lean on, as for every map.

Topics were chosen by reading their most cited papers, because names mislead:
"Road Transport and Highway Systems" (T13527) is mostly intelligent traffic
systems, "Geotechnical Engineering and Underground Structures" (T12233) is
earthquake soil dynamics, and "Construction Engineering and Safety" (T13808)
is structural failures and defects. The first two are left out, and the third
is filed as what it is.

The title rules are in English. Work in other languages comes in through the
topics and journals.
"""

LABEL = "Civil engineering construction"

# key -> (display name, short name drawn on the map)
AREAS = {
    "pm": ("Project Delivery & Controls", "Project Delivery"),
    "ppp": ("Contracts & Public-Private Partnerships", "Contracts & PPP"),
    "cost": ("Whole-Life Cost", "Whole-Life Cost"),
    "bim": ("BIM, Digital Twins & Ontologies", "BIM & Digital Twins"),
    "ai": ("AI, Vision & Robotics on Site", "AI & Robotics"),
    "print": ("3D Concrete Printing", "3D Printing"),
    "safe": ("Site Safety & Health", "Site Safety"),
    "fail": ("Failures, Defects & Temporary Works", "Failures & Defects"),
    "ground": ("Ground Improvement, Slopes & Excavations", "Ground Works"),
    "tunnel": ("Tunnels & Underground Space", "Tunnels"),
    "durab": ("Concrete Durability & Repair", "Concrete Durability"),
    "waste": ("Recycled Concrete & Site Waste", "Recycling & Waste"),
    "road": ("Pavements", "Pavements"),
    "dam": ("Dams", "Dams"),
    "insp": ("Infrastructure Inspection & Maintenance", "Inspection"),
    "shm": ("Bridges & Structural Monitoring", "Bridges & Monitoring"),
}
AREA_KEYS = list(AREAS)

# Eight colour groups, as on the computer science map (see areas.py)
GROUPS = {
    "projects": ("Projects & Contracts", ["pm", "ppp", "cost"]),
    "digital": ("BIM & Digital", ["bim"]),
    "automation": ("AI & Automation", ["ai", "print"]),
    "safety": ("Safety & Failures", ["safe", "fail"]),
    "ground": ("Ground & Tunnels", ["ground", "tunnel"]),
    "concrete": ("Concrete & Reuse", ["durab", "waste"]),
    "works": ("Roads & Dams", ["road", "dam"]),
    "assets": ("Inspection & Monitoring", ["insp", "shm"]),
}

# OpenAlex topics taken whole
TOPICS = {
    "pm": [10395, 12239],
    "bim": [11006],
    "print": [12190],
    "fail": [13808],
    "ground": [11375, 11046, 13596],
    "tunnel": [12482, 13689],
    "durab": [11850],
    "waste": [11847],
    "road": [10264],
    "dam": [12293],
    "insp": [11606],
    "shm": [10534],
}

# Construction phrases that are safe to trust in any title
WORKS = (
    r"\bconstruction (sites?|projects?|industry|sector|workers?|workforce|labou?r|safety|equipment|machinery|robots?"
    r"|robotics|automation|management|managers?|compan(y|ies)|firms?|contracts?|contractors?|claims?|disputes?|delays?"
    r"|schedul(e|es|ing)|productivity|accidents?|logistics|supply chains?|informatics|digital twins?)\b"
    r"|\b(building information model(s|ing|ling)?|civil infrastructure|infrastructure projects?|megaprojects?"
    r"|capital projects?|earthmoving|earthworks?|tower cranes?|highway work zones?|advanced work packag(e|es|ing)"
    r"|modular construction|industry foundation classes)\b"
)
# Enough in a topic that is already close to construction
WIDE = (
    WORKS + r"|\b(construction|contractors?|infrastructures?|highways?|roads?|bridges?|tunnels?|railways?|pavements?"
    r"|scaffold(s|ing)?|excavations?|building sites?)\b"
)

# Topics broader than construction -> the title rule a paper must also pass
BROAD = {
    "ppp": {11939: WIDE},                 # public-private partnerships
    "cost": {14138: WIDE},                # life cycle costing
    "safe": {10809: WIDE},                # occupational health and safety
    "bim": {10215: WORKS, 10763: WORKS},  # ontologies; digital transformation in industry
    "ai": {10036: WORKS, 10191: WORKS},   # neural networks for vision; robots and localization
}

# OpenAlex source id -> stream for a paper that no topic or title rule places
JOURNALS = {
    # ASCE
    2764777209: "pm",      # Journal of Construction Engineering and Management
    2764385258: "pm",      # Journal of the Construction Division (its predecessor)
    144495243: "pm",       # Journal of Management in Engineering
    25972796: "ppp",       # Journal of Legal Affairs and Dispute Resolution in Engineering and Construction
    176637136: "bim",      # Journal of Computing in Civil Engineering
    46775058: "fail",      # Journal of Performance of Constructed Facilities
    91925770: "fail",      # Practice Periodical on Structural Design and Construction
    54853311: "insp",      # Journal of Infrastructure Systems
    183861542: "insp",     # Journal of Surveying Engineering
    156658909: "shm",      # Journal of Bridge Engineering
    # other publishers
    172073041: "bim",      # Automation in Construction
    2764534584: "bim",     # Journal of Information Technology in Construction
    170139714: "bim",      # Construction Innovation
    128059648: "pm",       # Construction Management and Economics
    120049674: "pm",       # Engineering, Construction and Architectural Management
    139192911: "tunnel",   # Tunnelling and Underground Space Technology
}

# Where a paper found by journal or phrase goes when none of its own topics is
# on the map. The first rule its title matches wins.
TITLE_AREAS = [
    ("safe", r"\b(safety|accidents?|injur(y|ies)|hazards?|fatalit(y|ies))\b"),
    ("ai", r"\b(neural|deep learning|machine learning|artificial intelligence|computer vision|language models?"
           r"|robots?|robotics?|drones?|uavs?|unmanned aerial)\b"),
    ("bim", r"\b(bim|ifc|building information|digital twins?|ontolog(y|ies)|point clouds?|virtual reality"
            r"|augmented reality|blockchain|internet of things|iot)\b"),
    ("ppp", r"\b(claims?|disputes?|contracts?|arbitration|litigation|procurement|public-private)\b"),
    ("waste", r"\b(waste|recycl(ed|ing)|circular)\b"),
    ("tunnel", r"\btunnel(s|ing|ling)?\b"),
]
DEFAULT_AREA = "pm"


def area_topics():
    """area key -> its topics, whole ones first. The first one is the area's own:
    it takes the papers that no topic of theirs places."""
    return {k: TOPICS.get(k, []) + list(BROAD.get(k, {})) for k in AREAS}


def topic_area():
    """[(topic id, area id)] for every topic on the map"""
    return [(t, AREA_KEYS.index(k)) for k, ts in area_topics().items() for t in ts]


def groups():
    return [{"key": k, "name": name, "areas": [AREA_KEYS.index(a) for a in members]}
            for k, (name, members) in GROUPS.items()]


def topic_sql(w="w"):
    """SQL for the topic a work is filed under on this map, or null if it is not on it.
    `w` is a row of data/raw/works."""
    own = {k: ts[0] for k, ts in area_topics().items()}
    title = f"lower({w}.title)"
    ids = lambda xs: ",".join(map(str, xs))
    whole = ids(t for ts in TOPICS.values() for t in ts)
    every = ids(t for t, _ in topic_area())
    broad = {}
    for rules in BROAD.values():
        for t, rule in rules.items():
            broad.setdefault(rule, []).append(t)
    broad_sql = " ".join(f"when {w}.topic in ({ids(ts)}) and regexp_matches({title}, '{rule}') then {w}.topic"
                         for rule, ts in broad.items())
    title_sql = " ".join(f"when regexp_matches({title}, '{rule}') then {own[a]}" for a, rule in TITLE_AREAS)
    journal_sql = " ".join(f"when {w}.venue_id = {j} then {own[a]}" for j, a in JOURNALS.items())
    return f"""case
        when {w}.topic in ({whole}) then {w}.topic
        {broad_sql}
        when {w}.venue_id in ({ids(JOURNALS)}) or regexp_matches({title}, '{WORKS}') then coalesce(
          list_filter({w}.topics, lambda t: list_contains([{every}], t))[1],
          case {title_sql} {journal_sql} else {own[DEFAULT_AREA]} end)
      end"""


_all = [t for t, _ in topic_area()]
assert len(_all) == len(set(_all)), "topic mapped to two areas"
assert sorted(a for _, members in GROUPS.values() for a in members) == sorted(AREAS), "every area needs exactly one group"
assert all(area_topics().values()), "every area needs a topic"
assert set(JOURNALS.values()) | {a for a, _ in TITLE_AREAS} | {DEFAULT_AREA} <= set(AREAS)
