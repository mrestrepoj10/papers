"""The civil engineering construction map: what goes on it, and in which stream.

OpenAlex has no single field for construction. Project delivery sits under
management science, site safety under safety research, BIM under building, and
tunnels and pavements under civil engineering. So this map is picked by hand
instead of by subfield. A work is on it if any of these holds, tried in order:

  1. its title is about one of five subjects that OpenAlex has no topic for,
     such as capital projects or offsite construction (THEMES);
  2. its primary topic is one of ours (TOPICS);
  3. its primary topic is broader than construction, such as occupational
     safety in every industry, and its title says it is about construction
     (BROAD);
  4. it appeared in a construction journal (JOURNALS, and BROAD_JOURNALS for
     one that needs a construction title too), or its title uses a construction
     phrase (WORKS), whatever topic OpenAlex gave it. That is how work on AI,
     ontologies or contracts filed elsewhere is found.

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
    "pm": ("Project Delivery & Performance", "Project Delivery"),
    "capital": ("Capital Projects & Controls", "Capital Projects"),
    "lean": ("Lean & Production Planning", "Lean & Planning"),
    "ppp": ("Contracts & Public-Private Partnerships", "Contracts & PPP"),
    "cost": ("Whole-Life Cost", "Whole-Life Cost"),
    "bim": ("BIM, Digital Twins & Ontologies", "BIM & Digital Twins"),
    "code": ("Automated Code Checking", "Code Checking"),
    "scan": ("Reality Capture & Progress Monitoring", "Reality Capture"),
    "ai": ("AI, Vision & Robotics on Site", "AI & Robotics"),
    "print": ("3D Concrete Printing", "3D Printing"),
    "offsite": ("Offsite & Modular Construction", "Offsite & Modular"),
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

# The five main streams: what the legend shows and what the map is labelled by from
# afar. The 21 streams above are named inside them once you zoom in. The choice
# follows the citations: about half of the links that leave a stream stay inside its
# main stream, against 30% for the eight groups used before. Each is a run of
# neighbours on the built map, so regroup.py can apply it without moving a paper.
GROUPS = {
    "projects": ("Projects & Safety", ["pm", "capital", "lean", "ppp", "cost", "safe", "fail"]),
    "digital": ("BIM, AI & Offsite", ["bim", "code", "scan", "ai", "offsite"]),
    "concrete": ("Concrete & Materials", ["print", "waste", "durab"]),
    "roads": ("Roads & Bridges", ["road", "shm", "insp"]),
    "ground": ("Ground, Tunnels & Dams", ["ground", "tunnel", "dam"]),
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

# A topic taken whole, except for titles that match. "Construction Project Management
# and Performance" also holds the study of projects in general, which construction
# leans on, and of IT projects, which it does not. Software for building work stays:
# a title that names some (BUILT) is never excluded.
EXCEPT = {
    10395: r"\b(software|agile|scrum|erp|enterprise resource planning|information (technology|systems?)|(it|ict) projects?|new product development)\b",
}

# Construction phrases that are safe to trust in any title
WORKS = (
    r"\bconstruction (sites?|projects?|industry|sector|workers?|workforce|labou?r|safety|equipment|machinery|robots?"
    r"|robotics|automation|management|managers?|compan(y|ies)|firms?|contracts?|contractors?|claims?|disputes?|delays?"
    r"|schedul(e|es|ing)|productivity|accidents?|logistics|supply chains?|informatics|digital twins?)\b"
    r"|\b(building information model(s|ing|ling)?|civil infrastructure|infrastructure projects?|megaprojects|megaproject (management|delivery|performance)"
    r"|(for|in|of|on|public|major|large|construction|infrastructure|industrial|transportation) capital projects?|earthmoving|earthworks?|tower cranes?|highway work zones?|advanced work packag(e|es|ing)"
    r"|industry foundation classes)\b"
)
# Enough in a topic that is already close to construction
WIDE = (
    WORKS + r"|\b(construction|contractors?|infrastructures?|highways?|roads?|bridges?|tunnels?|railways?|pavements?"
    r"|scaffold(s|ing)?|excavations?|building sites?)\b"
)

BUILT = WIDE + r"|\b(buildings?|civil engineering|engineering projects?|(power|nuclear|thermal) (power )?plants?|hydropower|dams?|oil|gas)\b"

# Topics broader than construction -> the title rule a paper must also pass
BROAD = {
    "ppp": {11939: WIDE},                 # public-private partnerships
    "cost": {14138: WIDE},                # life cycle costing
    "safe": {10809: WIDE},                # occupational health and safety
    "bim": {10215: WORKS, 10763: WORKS},  # ontologies; digital transformation in industry
    "ai": {10036: WORKS, 10191: WORKS},   # neural networks for vision; robots and localization
}

# Subjects with no OpenAlex topic of their own. Most of this work sits in "BIM and
# Construction Integration" (T11006) or "Construction Project Management and
# Performance" (T10395), so these title rules come before the topics.
# Each rule is (phrase, company, at home): the phrase alone is enough where company
# is None. Otherwise the title must also match company or, if "at home" is true, the
# paper must be in a project or BIM topic, or in such a journal and no other stream. Without that, "modular
# construction" finds neural networks and "progress monitoring" finds classrooms.
# The first subject that matches wins.
_SITE = (r"\b(construction (sites?|projects?|industry|sector|progress|management|engineering|quality|work|works|process(es)?)"
         r"|buildings|housing|residential|high-rise|bim|building information|contractors?|infrastructure|civil engineering)\b")
# Capital projects: how large physical investments are decided, funded, forecast and
# controlled, in any sector that builds. "Project Delivery" keeps how the work is
# run: delays, productivity, contractors, teams and success factors. Oil and gas,
# mining, power and real estate papers belong only when they are about a project,
# so those need a word about delivering one (_DELIVERY).
_SECTOR = (r"\b(construction|infrastructures?|civil engineering|building projects?|housing|real estate|property development|public works"
           r"|highways?|roads?|rail|railways?|railroads?|metro|transport|transportation|tunnels?|bridges?|dams?|hydropower|hydroelectric"
           r"|power (plants?|stations?)|nuclear|wind farms?|airports?|ports?|hospitals?|water|energy|oil|gas|lng|petroleum|petrochemicals?"
           r"|refiner(y|ies)|pipelines?|offshore|process (plants?|industr(y|ies))|industrial (plants?|projects?)|mining|mines?|epcm?"
           r"|megaprojects?|mega[- ]projects?|capital projects?|(large|major)([- ]scale)? (engineering )?projects?|olympics?)\b")
_PROJECT = (r"\b(construction|infrastructures?|projects?|megaprojects?|civil engineering|public works|highways?|railways?|rail|bridges?|tunnels?|dams?"
            r"|(power|nuclear) (power )?(plants?|stations?)|oil sands)\b")
_SECTOR_PROJECT = (r"\b(construction|infrastructure|building|housing|highway|road|rail|railway|metro|transport|transportation|water|energy|power|nuclear|oil|gas"
                   r"|petroleum|mining|industrial|engineering|major|large|public|civil|real estate) (\w+ )?(projects?|program(me)?s?)\b")
_DELIVERY = (r"\b(delays?|overruns?|costs?|budgeting|budget (control|overruns?)|schedul\w*|productivity|procurement|contract(s|ors?|ing|ual)?|(project|investment|financial|contract|cost|schedule) risks?"
             r"|risk (management|allocation)|feasibility|(economic|investment) (evaluation|assessment|apprais\w*|decisions?)|investments?|valuation|real options?"
             r"|financ\w*|funding|project (management|control|controls|planning|success|delivery|execution|performance)|front[- ]end|governance"
             r"|construction management|engineering,? procurement)\b")
THEMES = {
    "code": [
        (r"\b(compliance|rules?|codes?|regulations?)([- ]based)?[- ](code[- ]|compliance[- ])?check(ing|er|ers)?\b",
         r"\b(bim|ifc|building|buildings|in construction|construction (projects?|industry|sector|sites?|safety|quality|regulat\w*|documents?|permits?|codes?|standards?|schedul\w*)"
         r"|housing|aec|bridges?|fire|seismic|design codes?)\b", True),
        (r"\b(building (codes?|regulations?|permits?|permitting)|(construction|building) (regulatory|safety) (documents?|texts?|requirements?))\b",
         r"\b(automat\w*|digital\w*|bim|ifc|language models?|llms?|nlp|natural language|knowledge graphs?|ontolog\w*|semantic\w*"
         r"|machine-readable|computable|information extraction|deep learning|transformers?)\b", False),
        (r"\bbim[- ](based )?(model|code|rule)[- ]checking\b", None, False),
    ],
    "scan": [
        (r"\b(scan[- ](to|vs)[- ]bim|scan2bim)\b", None, False),
        (r"\b(construction progress|progress (monitoring|tracking|measurement|assessment|estimation|recognition))\b",
         r"\b(construction (sites?|projects?|works?|activit\w*|industry|management|schedul\w*|elements?|progress (monitoring|tracking|measurement|assessment"
         r"|estimation|recognition))|(building|infrastructure|bridge|highway|road|tunnel|under|in) construction|bim|4d|building information|precast|earthworks?)\b", True),
        (r"\b(as-built|as-is)\b",
         r"\b(bims?|building information|construction (sites?|projects?|progress)|civil infrastructure|bridges?|tunnels?|facilit(y|ies)|point clouds?"
         r"|(terrestrial|3d|mobile) laser scan\w*)\b", True),
        (r"\b(point clouds?|laser scan\w*|lidar|photogrammetr\w*|videogrammetr\w*|reality capture|gaussian splatting|radiance fields?"
         r"|structure[- ]from[- ]motion|3d reconstruction|(site|daily|construction) (photos?|photographs?|photologs?))\b",
         r"\b(construction (sites?|projects?|progress|monitoring|industry|engineering|management|quality)|bims?|building information)\b", True),
    ],
    "offsite": [
        (r"\b(off-?site (construction|prefabricat\w*)|prefabricated (construction|buildings?|housing|houses?|homes?)"
         r"|industriali[sz]ed (construction|buildings?|housing|house-?building)|modular (integrated construction|buildings|housing|homes?|home ?building)"
         r"|volumetric (modular|construction)|prefabricated prefinished)\b", None, False),
        (r"\b(off-?site (production|manufactur\w*)|modular construction|modular building|prefabricat\w*|preassembl\w*|modulari[sz]ation|design for manufactur\w* and assembly|dfma"
         r"|precast (concrete )?(components? |elements? )?(production|manufactur\w*|plants?|supply|logistics|scheduling))\b", _SITE, True),
    ],
    "lean": [
        (r"\b(lean (construction|project delivery|design and construction|homebuilding)|last planner|takt[- ](time )?(planning|production|control)"
         r"|line[- ]of[- ]balance|location[- ]based management system)\b", None, False),
        (r"\b(lean|takt|look-?ahead (planning|plans?|schedul\w*|process)|just-in-time|kanban|value stream|pull planning|flowline|linear scheduling|location[- ]based (scheduling|planning|management|control)"
         r"|production (planning|control|system design)|work ?flow (reliability|variability)|weekly work plan\w*|repetitive (construction|projects?))\b",
         r"\b(construction (sites?|projects?|industry|sector|management|planning|compan(y|ies)|firms?|workflow|production)|homebuild\w*|housebuild\w*"
         r"|housing (projects?|construction|production|industry)|(house|residential) construction|building projects?|contractors?|infrastructure projects?)\b", True),
    ],
    "capital": [
        (r"\b(megaprojects?|mega[- ]projects?|capital (construction |works |investment |improvement )?(projects?|program(me)?s?)|earned (value|schedule)"
         r"|project definition rating)\b", None, False),
        (r"\b((cost|budget|schedule|time|project)( and (cost|budget|schedule|time))? (overruns?|escalation)|cost growth|underestimat\w* costs?|reference class"
         r"|optimism bias|strategic misrepresentation|planning fallacy|(cost|project|schedule|time|owner) contingenc(y|ies)"
         r"|contingency (management|estimat\w*|allocation|siz\w*|reserves?|funds?|costs?|budgets?)|(cost|schedule)( and (cost|schedule))? risks?"
         r"|risk[- ]based (cost )?estimat\w*)\b", _PROJECT, True),
        (r"\b(front[- ]end (planning|loading|engineering|definition)|stage[- ]gates?|gate(way)? reviews?|pre-?project planning"
         r"|project (sanction|definition|appraisal))\b", _SECTOR, True),
        (r"\b((project|program(me)?|megaproject) (governance|assurance)|governance of (\w+ ){0,3}projects|project owners?|owner (organi[sz]ations?|capabilit\w+|teams?)"
         r"|project portfolios?|program(me)? management|business cases?|capital (investments?|expenditures?|budgeting|allocation|planning)|final investment decisions?)\b",
         _SECTOR_PROJECT, False),
        (r"\b(oil (and|&) gas|oil sands|upstream|offshore|lng|petroleum|petrochemical|refinery|pipeline|process plants?|power plants?|nuclear( power)?|new nuclear"
         r"|hydropower|hydroelectric|dam|mining|mine|epcm?|process industry|industrial plants?|real estate|property development)"
         r" ((new )?(construction|development|investment|capital|engineering|epc|build) )?(projects?|megaprojects?)\b", _DELIVERY, True),
        (r"\breal estate development\b",
         r"\b(risks?|uncertaint\w*|real options?|investment decisions?|decision[- ]making|feasibility|project (management|finance|success)|costs?|procurement)\b", False),
        (r"\b(infrastructure|public works|major|large engineering) (\w+ )?projects?\b",
         r"\b(financ\w*|funding|investments?|apprais\w*|cost[- ]benefit|governance|prioriti[sz]ation|project selection|decision[- ]making|forecast\w*|assurance"
         r"|complexity|front[- ]end|cost (performance|estimat\w*|risk|control)|owners?)\b", False),
    ],
}
# Surveys of old buildings use the same words but are conservation, not construction
HERITAGE = r"\b(heritage|historic|historical (buildings?|cent(er|re)s?|structures?|monuments?)|prehistor\w*|neolithic|(bronze|iron) age|roman|hbim|h-bim|archaeolog\w*|monuments?|ancient|medieval|castles?|church(es)?|cathedrals?|temples?|palaces?)\b"
# What a theme's own words must not come with. Partnerships, BIM, safety and life
# cycle costing have their own streams.
THEME_NOT = {
    "capital": r"\b(software|information (technology|systems?)|it projects?|erp|enterprise resource planning|(data|web|web usage|process|text|landfill|bitcoin|crypto\w*) mining|(human|social|venture|intellectual) capital"
               r"|audit report|financial statements|safeguards data sheet|project information document|sales tax|new products?|product development|r&d|patients?|aging|ageing|defen[cs]e|weapons?|military|aircraft|spacecraft|nasa|genom\w*"
               r"|public.{1,3}private|ppps?|pfi|concession\w*|bim|building information|digital twins?|safety|accidents?|life[- ]cycle|whole[- ]life"
               r"|environmental impacts?|ecolog\w*|biodiversity|wildlife|indigenous)\b",
    "offsite": r"\b(vertical drains?|nano\w*|microfluidic\w*|electrodes?|solar cells?|perovskites?)\b",
}
# ... and when the paper's own topic is not on the map: how these buildings stand up
# or keep warm is structural and building energy work, which the map leaves out.
THEME_NOT_OFF_MAP = {
    "offsite": r"\b(seismic|earthquakes?|aftershocks?|hysteretic|lateral|sway|diaphragms?|shear|buckling|bearing capacity|dynamic analysis|structural (behaviou?r|performance|response|optimi\w*)"
               r"|member behaviou?r|connections?|joints?|weld\w*|retrofit\w*|refurbish\w*|renovat\w*|thermal\w*|energy (efficien\w*|performance|consumption|saving|plus))\b",
}
# The map needs a topic number and name for each. OpenAlex's numbers end near 14,500.
THEME_TOPICS = {
    "code": (900001, "Compliance and Rule Checking"),
    "scan": (900002, "Scan-to-BIM and Progress Tracking"),
    "offsite": (900003, "Prefabrication and Industrialized Building"),
    "lean": (900004, "Last Planner, Takt and Flow"),
    "capital": (900005, "Cost Risk, Front-End Planning and Governance"),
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

# Journals that are partly about construction -> (stream, title rule).
# Advanced Engineering Informatics also covers factories and machines, where
# "construction" usually means building a knowledge graph.
# The two project management journals cover every industry, so a paper there needs
# a sector that builds in its title.
BROAD_JOURNALS = {
    69872077: ("capital", _SECTOR),    # International Journal of Project Management
    196205230: ("capital", _SECTOR),   # Project Management Journal
    112141509: ("bim", WORKS + (
        r"|\b(bims?|ifc|aec|civil engineering|built environment|buildings|building (design|energy|models?|performance|structures?|envelopes?|projects?)"
        r"|(civil|urban|transport\w*|rail\w*|road|bridge|building) (and \w+ )?infrastructures?|infrastructure (projects?|inspection|maintenance|management|assets?)|bridges?|tunnel(s|l?ing)?|shield (machines?|tunnel\w*)|highways?|pavements?|railways?|concrete|excavat\w*|(tower|mobile|crawler|construction) cranes?|crane (operat\w*|simulat\w*|lift\w*|safety)"
        r"|scaffold\w*|dams?|sewers?|construction (activit(y|ies)|work|works|process(es)?|operations?|progress|engineering|materials?|waste|cost"
        r"|documents?|specifications?|planning|quality|plans?|tasks?|vehicles?|scenes?|monitoring|resources?|phase|stage)|in construction)\b")),
}

# Where a paper found by journal or phrase goes when none of its own topics is
# on the map. The first rule its title matches wins.
TITLE_AREAS = [
    ("safe", r"\b(safety|accidents?|injur(y|ies)|hazards?|fatalit(y|ies)|occupational|ergonomic\w*|musculoskeletal|suicid\w*|diseases?|silica|asbestos"
             r"|heat stress|worker fatigue|(mental|physical) (health|pain)|health (effects?|problems?|risks?|status|and))\b"),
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
    return {k: [THEME_TOPICS[k][0]] if k in THEMES else TOPICS.get(k, []) + list(BROAD.get(k, {})) for k in AREAS}


def topic_area():
    """[(topic id, area id)] for every topic on the map"""
    return [(t, AREA_KEYS.index(k)) for k, ts in area_topics().items() for t in ts]


def groups():
    return [{"key": k, "name": name, "areas": [AREA_KEYS.index(a) for a in members]}
            for k, (name, members) in GROUPS.items()]


def theme_sql(w="w"):
    """SQL `when ... then` for the works that THEMES claims"""
    title = f"lower({w}.title)"
    ids = lambda xs: ",".join(map(str, xs))
    home = (f"{w}.topic in ({ids(TOPICS['pm'] + TOPICS['bim'])})"
            f" or ({w}.venue_id in ({ids(j for j, a in JOURNALS.items() if a in ('pm', 'bim'))})"
            f" and {w}.topic not in ({ids(t for ts in TOPICS.values() for t in ts)}))")
    every = ids(t for t, _ in topic_area())
    out = []
    for k, rules in THEMES.items():
        tests = []
        for phrase, company, at_home in rules:
            test = f"regexp_matches({title}, '{phrase}')"
            if company:
                test += f" and (regexp_matches({title}, '{company}')" + (f" or coalesce({home}, false))" if at_home else ")")
            tests.append(f"({test})")
        never = "|".join(filter(None, (HERITAGE, THEME_NOT.get(k))))
        stray = THEME_NOT_OFF_MAP.get(k)
        stray = f" and ({w}.topic in ({every}) or not regexp_matches({title}, '{stray}'))" if stray else ""
        out.append(f"when ({' or '.join(tests)}) and not regexp_matches({title}, '{never}'){stray} then {THEME_TOPICS[k][0]}")
    return "\n        ".join(out)


def topic_sql(w="w"):
    """SQL for the topic a work is filed under on this map, or null if it is not on it.
    `w` is a row of data/raw/works."""
    own = {k: ts[0] for k, ts in area_topics().items()}
    title = f"lower({w}.title)"
    ids = lambda xs: ",".join(map(str, xs))
    whole = ids(t for ts in TOPICS.values() for t in ts)
    every = ids(t for t, _ in topic_area())
    unless = "".join(f" and not ({w}.topic = {t} and regexp_matches({title}, '{rule}')"
                     f" and not regexp_matches({title}, '{BUILT}'))" for t, rule in EXCEPT.items())
    broad = {}
    for rules in BROAD.values():
        for t, rule in rules.items():
            broad.setdefault(rule, []).append(t)
    broad_sql = " ".join(f"when {w}.topic in ({ids(ts)}) and regexp_matches({title}, '{rule}') then {w}.topic"
                         for rule, ts in broad.items())
    title_sql = " ".join(f"when regexp_matches({title}, '{rule}') then {own[a]}" for a, rule in TITLE_AREAS)
    partly = {j: a for j, (a, _) in BROAD_JOURNALS.items()}
    journal_sql = " ".join(f"when {w}.venue_id = {j} then {own[a]}" for j, a in {**JOURNALS, **partly}.items())
    partly_sql = "".join(f" or ({w}.venue_id = {j} and regexp_matches({title}, '{rule}'))" for j, (_, rule) in BROAD_JOURNALS.items())
    # one quick test first: 320 million works go through this, and few pass it
    phrases = "|".join([WORKS] + [phrase for rules in THEMES.values() for phrase, _, _ in rules])
    return f"""case
        when not ({w}.topic in ({every}) or {w}.venue_id in ({ids({**JOURNALS, **BROAD_JOURNALS})})
                  or regexp_matches({title}, '{phrases}')) then null
        {theme_sql(w)}
        when {w}.topic in ({whole}){unless} then {w}.topic
        {broad_sql}
        when {w}.venue_id in ({ids(JOURNALS)}) or (regexp_matches({title}, '{WORKS}') and not regexp_matches({title}, '{HERITAGE}')){partly_sql} then coalesce(
          list_filter({w}.topics, lambda t: list_contains([{every}], t))[1],
          case {title_sql} {journal_sql} else {own[DEFAULT_AREA]} end)
      end"""


_all = [t for t, _ in topic_area()]
assert len(_all) == len(set(_all)), "topic mapped to two areas"
assert sorted(a for _, members in GROUPS.values() for a in members) == sorted(AREAS), "every area needs exactly one group"
assert all(area_topics().values()), "every area needs a topic"
assert set(THEMES) == set(THEME_TOPICS)
assert not set(THEMES) & (set(TOPICS) | set(BROAD)), "a stream is found by title or by topic, not both"
assert set(JOURNALS.values()) | {a for a, _ in BROAD_JOURNALS.values()} | {a for a, _ in TITLE_AREAS} | {DEFAULT_AREA} <= set(AREAS)
