"""Stage 1: select the corpus and build its citation graph.

Reads the column-projected OpenAlex mirror in data/raw and writes, into
data/build/<name>/:

  papers.parquet   one row per paper, ordered by citation rank (row n == pid n)
  edges.parquet    (src, dst) pids: src cites dst, both inside the corpus
  hist.parquet     (pid, year, n): citations received per year from ALL works,
                   not just those inside the corpus

The corpus is:
  core     works whose primary OpenAlex topic lies in the chosen field (or the
           chosen subfields: `--subfield 2202` maps aerospace engineering;
           `--curated construction` takes the hand-picked topics, journals and
           title phrases in construction.py), plus
  adopted  works from other fields that the core leans on: cited by at least
           ADOPT_MIN core papers, which make up at least ADOPT_SHARE of all
           their citations (the EM algorithm, the lasso, information theory...).
           An adopted paper is filed under the topic that cites it most.

Before anything is ranked, three repairs are applied:
  * records re-verified against the live API (pipeline/repair.py) take the
    API's title, authors, date and venue, and ids the API reports as merged are
    folded into one paper, citations included;
  * citation counts are recounted from the reference lists, so a merged paper's
    count is the union of its duplicates and always equals its yearly histogram
    (references made by expansion-pack and paratext records are not counted);
  * a paper whose citations begin years before its listed date (a later
    edition) is moved back to when the citations begin.

    .venv/bin/python pipeline/corpus.py [--name cs]
"""
import argparse
import importlib
import json
import os
import re
import shutil
import time
from pathlib import Path

import duckdb

import areas
import overrides

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

# Work types that are real publications. Anything else (datasets, peer reviews,
# errata, ...) is only kept if people actually cite it.
PAPER_TYPES = ("article", "conference-paper", "preprint", "book-chapter", "book", "review",
               "dissertation", "report", "data-paper", "software-paper", "letter")
# Never papers, however often they are cited: the R manual is the most "cited"
# record in computer science, and a map of the field's ideas should not lead with it.
NOT_PAPERS = ("dataset", "software", "supplementary-materials", "peer-review", "erratum", "retraction",
              "libguides", "paratext", "grant", "standard")
MIN_YEAR, MAX_YEAR = 1900, 2026
ADOPT_MIN, ADOPT_SHARE = 20, 0.25
# A paper "published" in 2012 whose citations start in the 1980s is a later
# edition or a mis-merged record. If more than this share of its citations
# predate it, re-date it to when the citations begin.
REDATE_SHARE, REDATE_MIN_CITES = 0.25, 30
DEDUP_MIN_CITES = 5   # only records somebody cites are worth de-duplicating
# A book review with this many citations is carrying the book's citations, not its own.
REVIEW_MIN_CITES = 100
# Sources OpenAlex assigns to works it could not place: a review digest that
# stands in for thousands of books, and a journal that stands in for reports,
# standards and theses. Shown as the venue they would only mislead.
JUNK_VENUES = ("Choice Reviews Online", "Medical Entomology and Zoology")
# ...and repositories that merely hold a copy. (arXiv, HAL, Zenodo and report
# servers are left alone: for a preprint or a report that is where it appeared.)
JUNK_VENUE_RE = r"(?i)^(cern document server|pubmed$|kilthub|virtual defense library|memoria digital|redined)|repositor|bibliotec"


# Records that are a whole volume, a venue, or front matter rather than a paper.
JUNK_TITLE = (
    r"^(lecture notes in (computer science|artificial intelligence)|advances in neural information processing systems"
    r"|communications in computer and information science|studies in computational intelligence"
    r"|ifip advances in information and communication technology|advances in intelligent systems and computing"
    r"|lecture notes in networks and systems|lecture notes in electrical engineering)( *[0-9]+| *vol.*)?$"
    r"|^proceedings of (the )?"
    r"|(19|20)[0-9]{2}\b.*[ ,.:;]+(revised selected papers|proceedings)(,? part [ivx0-9]+)?$"     # "...: 18th International Conference, 2015, Proceedings, Part I"
    r"|^10\.[0-9]{4,}/"                                             # a record titled with its own DOI
    r"|^[0-9]{4} (ieee|acm|international|[0-9]+(st|nd|rd|th))\b.*(conference|symposium|workshop|congress)"
    r"|^(front matter|back matter|table of contents|author index|subject index|preface|foreword|editorial|title page"
    r"|copyright page|index|contents|cover|masthead|introduction|untitled|references|bibliography|acknowledg(e)?ments?)$"
)


def fold(con, table):
    """Apply a table of (id, canon) duplicates: follow chains, record them in
    merge_map, drop the folded records from the selection. Returns the count."""
    for _ in range(4):
        con.execute(f"update {table} set canon = t2.canon from {table} t2 where {table}.canon = t2.id")
    con.execute(f"delete from {table} where id = canon")
    con.execute(f"update merge_map set canon = t.canon from {table} t where merge_map.canon = t.id")
    con.execute(f"insert into merge_map select id, canon from {table} where id not in (select id from merge_map)")
    con.execute(f"delete from sel where id in (select id from {table})")
    return con.execute(f"select count(*) from {table}").fetchone()[0]


# Joins against the raw mirror are written probe-side first (the huge stream on
# the left, the small table on the right) and executed exactly as written.
# Left to itself the planner sometimes builds its hash table on the stream
# side instead, which spills tens of gigabytes to disk and takes an hour.
PIN = "set disabled_optimizers='join_order,build_side_probe_side'"
UNPIN = "set disabled_optimizers=''"


SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "of", "on", "or", "the",
               "to", "via", "with", "de", "la", "et", "und", "der", "des", "du"}


def calm_title(t):
    """A title shouted in capitals -> Title Case ('ADAPTIVE SWITCHING CIRCUITS' ->
    'Adaptive Switching Circuits'). Only called for titles with no lower case at all."""
    parts = re.split(r"([^A-Za-z0-9']+)", t.lower())
    out, first = [], True
    for w in parts:
        if not w or not w[0].isalnum():
            out.append(w)
            continue
        if re.fullmatch(r"[ivx]{2,4}", w):
            out.append(w.upper())            # roman numerals
        elif w in SMALL_WORDS and not first:
            out.append(w)
        else:
            out.append(w[0].upper() + w[1:])
        first = False
    return "".join(out)


def tidy_title(expr):
    """SQL: stray spaces before hyphens go ('L -diversity' -> 'L-diversity')."""
    return f"regexp_replace({expr}, '([A-Za-z]) +-([A-Za-z])', '\\1-\\2', 'g')"


def tidy_authors(expr):
    """SQL: 'Brown, Tom B.' -> 'Tom B. Brown' (only where there is exactly one comma)."""
    return f"""list_transform({expr}, lambda a: case when a like '%, %' and length(a) - length(replace(a, ',', '')) = 1
                                              then regexp_replace(a, '^([^,]+), +(.+)$', '\\2 \\1') else a end)"""


def short_name(name, limit=26):
    """'Cardiology and Cardiovascular Medicine' -> 'Cardiology': a label that fits on the map."""
    # openers that say nothing: "Advancements in Battery Materials" -> "Battery Materials"
    s = re.sub(r"^(Advancements?|Advances|Innovations?|Developments?|Applications?|Studies|Research|Recent Advances|Topics)"
               r" (in|of|on) ", "", name)
    s = re.sub(r"^(Advanced|Innovative|Novel|Modern|Emerging|Recent)\s+", "", s)
    head = re.split(r",| and | & |\(|:| in | for | of ", s)[0].strip()
    if len(head) < 9 and " " not in head:
        # one short word ("Indoor", "Analog") is too little: keep the phrase up to the first comma instead
        head = re.split(r",|\(|:", s)[0].strip()
    while len(head) > limit and " " in head:
        head = head.rsplit(" ", 1)[0]
    head = re.sub(r"\s+(and|&|in|for|of|the)$", "", head)
    return head or name[:limit]


def expansion_citers(con):
    """Ids of citing records that are not real works.

    OpenAlex's "expansion pack" holds ~190M records harvested from data
    repositories. They are left out of data/raw/works, but their reference lists
    are in data/raw/refs, and OpenAlex's own citation counts ignore them. Some
    are junk in bulk (one repository lists the same five fusion papers as
    references of 750,000 deposits), so they must not count as citations here
    either. They are exactly the citing ids with no row in works. Computed once
    and cached, since it is the same for every map.
    """
    import numpy as np
    import pyarrow.dataset as ds
    import pyarrow as pa
    import pyarrow.parquet as pq
    path = RAW / "derived" / "expansion_citers.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # On a first build, keep only one sorted array of work ids in memory.
        # Restrict both scans to finished files after an interrupted download.
        works = ds.dataset(sorted((RAW / "works").glob("*.parquet")), format="parquet")
        refs = ds.dataset(sorted((RAW / "refs").glob("*.parquet")), format="parquet")
        log("  identifying expansion-pack citations for all maps (one-time scan)")
        w = np.empty(works.count_rows(), dtype=np.int64)
        offset = 0
        for batch in works.to_batches(columns=["id"]):
            w[offset:offset + len(batch)] = batch.column(0).to_numpy()
            offset += len(batch)
        w.sort()
        tmp = path.with_suffix(".tmp")
        total = excluded = 0
        next_report = 25_000_000
        with pq.ParquetWriter(tmp, pa.schema([("id", pa.int64())]), compression="zstd") as writer:
            for batch in refs.to_batches(columns=["id"]):
                r = batch.column(0).to_numpy()
                pos = np.minimum(np.searchsorted(w, r), len(w) - 1)
                missing = r[w[pos] != r]
                if len(missing):
                    writer.write_table(pa.table({"id": missing}))
                total += len(r)
                excluded += len(missing)
                if total >= next_report:
                    log(f"  checked {total:,} citing records")
                    next_report += 25_000_000
        tmp.replace(path)
        log(f"  expansion-pack citing records: {excluded:,} of {total:,} (cached)")
    con.execute("create or replace table xpac as select id from read_parquet(?)", [str(path)])


def log(msg, t0=[time.time()]):
    print(f"[{time.time() - t0[0]:7.1f}s] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="cs")
    ap.add_argument("--field", type=int, default=17, help="OpenAlex field id (17 = Computer Science)")
    ap.add_argument("--subfield", default="", help="map these OpenAlex subfield ids instead of a whole field, e.g. 2202")
    ap.add_argument("--curated", default="", choices=["", "construction"], help="map a hand-picked set of works, defined in the module of that name")
    ap.add_argument("--label", default="", help="display name of the map")
    ap.add_argument("--memory", default="9GB")
    ap.add_argument("--no-adopt", action="store_true")
    args = ap.parse_args()
    out = ROOT / "data" / "build" / args.name
    out.mkdir(parents=True, exist_ok=True)
    # scratch space for DuckDB spills: private to this run, removed at the end
    tmp = out / f"tmp-{os.getpid()}"
    tmp.mkdir(parents=True, exist_ok=True)
    works = str(RAW / "works/*.parquet")
    refs = str(RAW / "refs/*.parquet")

    con = duckdb.connect(str(out / "work.duckdb"))
    con.execute("set memory_limit = ?", [args.memory])
    con.execute("set temp_directory = ?", [str(tmp)])
    con.execute("set threads=8; set preserve_insertion_order=false")

    # ---- taxonomy ---------------------------------------------------------
    con.execute("""
      create or replace table topics as
      select cast(substr(id, 23) as int) as topic, display_name as name,
             cast(regexp_extract(subfield.id, '(\\d+)$', 1) as int) as subfield,
             subfield.display_name as subfield_name,
             cast(regexp_extract(field.id, '(\\d+)$', 1) as int) as field,
             field.display_name as field_name
      from read_parquet(?)
      qualify row_number() over (partition by id order by updated_date desc) = 1""",
                [str(RAW / "taxonomy/topics/*.parquet")])
    # ---- which topics are on this map, and how they group into areas --------
    # Computer science has a hand-made grouping (areas.py). Any other OpenAlex
    # field is mapped with its subfields as the areas; a map of one or more
    # subfields (say, aerospace engineering) uses their topics as the areas.
    # Colour groups for those are worked out from the citations in layout.py.
    curated = importlib.import_module(args.curated) if args.curated else None
    if curated:
        topic_area = curated.topic_area()
        con.executemany("insert into topics (topic, name) values (?, ?)", list(curated.THEME_TOPICS.values()))
        known = {t for (t,) in con.execute("select topic from topics").fetchall()}
        lost = sorted({t for t, _ in topic_area} - known)
        if lost:
            raise SystemExit(f"{args.curated}.py uses topics that this OpenAlex snapshot does not have: {lost}")
        area_defs = [{"id": i, "key": k, "name": name, "short": short} for i, (k, (name, short)) in enumerate(curated.AREAS.items())]
        label = args.label or curated.LABEL
        groups = curated.groups()
    elif args.subfield:
        sfs = [int(x) for x in args.subfield.split(",")]
        rows = con.execute(f"select topic, name, subfield_name from topics where subfield in ({','.join(map(str, sfs))}) order by topic").fetchall()
        area_defs = [{"id": i, "key": f"t{t}", "name": n, "short": short_name(n)} for i, (t, n, _) in enumerate(rows)]
        topic_area = [(t, i) for i, (t, _, _) in enumerate(rows)]
        label = args.label or " & ".join(sorted({r[2] for r in rows}))
        groups = None
    elif args.field == 17:
        rows = con.execute("select topic, subfield from topics where field = 17").fetchall()
        area_defs = [{"id": i, "key": k, "name": areas.AREAS[k], "short": areas.SHORT[k]} for i, k in enumerate(areas.AREA_KEYS)]
        topic_area = [(t, areas.area_of(t, sf)) for t, sf in rows]
        label = args.label or "Computer science"
        groups = [{"key": k, "name": name, "areas": [areas.AREA_KEYS.index(a) for a in members]}
                  for k, (name, members) in areas.GROUPS.items()]
    else:
        rows = con.execute(f"select topic, subfield, subfield_name, field_name from topics where field = {args.field} order by subfield, topic").fetchall()
        sub = {}
        for _, sf, sfn, _ in rows:
            sub.setdefault(sf, sfn)
        ids = {sf: i for i, sf in enumerate(sorted(sub))}
        area_defs = [{"id": i, "key": f"s{sf}", "name": sub[sf], "short": short_name(sub[sf])} for sf, i in ids.items()]
        topic_area = [(t, ids[sf]) for t, sf, _, _ in rows]
        label = args.label or (rows[0][3] if rows else f"Field {args.field}")
        groups = None
    if not topic_area:
        raise SystemExit("no topics match --field / --subfield")
    # two streams must not carry the same label: where a short name repeats, spell it out
    seen = {}
    for a in area_defs:
        seen.setdefault(a["short"], []).append(a)
    for short, group in seen.items():
        if len(group) > 1:
            for a in group:
                a["short"] = a["name"]
    con.execute("create or replace table topic_area (topic int, area utinyint)")
    con.executemany("insert into topic_area values (?, ?)", topic_area)
    (out / "areas.json").write_text(json.dumps({"label": label, "areas": area_defs, "groups": groups}, indent=1))
    log(f"taxonomy: {len(topic_area)} topics in {len(area_defs)} areas ({label})")

    # ---- core -------------------------------------------------------------
    types = ",".join(f"'{t}'" for t in PAPER_TYPES)
    cols = """w.id, w.doi, trim(w.title) as title, w.date, w.year, w.type::varchar as type,
              w.authors, w.n_authors, w.venue, w.n_refs, w.cites, w.fwci, w.retracted"""
    quality = f"""w.title is not null and length(trim(w.title)) >= 4
                  and w.year between {MIN_YEAR} and {MAX_YEAR}
                  and (w.type::varchar in ({types})
                       or (w.cites >= 10 and w.type::varchar not in ({",".join(repr(t) for t in NOT_PAPERS)})))"""
    # a curated map can file a work under another topic than its own (construction.py)
    filed = curated.topic_sql("w") if curated else "w.topic"
    con.execute(f"""
      create or replace table sel as
      select {cols}, ta.topic, w.topic as own_topic, false as adopted, 0 as cs_in
      from read_parquet(?) w join topic_area ta on ta.topic = {filed}
      where {quality}""", [works])
    n_core = con.execute("select count(*) from sel").fetchone()[0]
    log(f"core: {n_core:,} papers")

    # ---- adopted ----------------------------------------------------------
    if not args.no_adopt:
        # (split into small explicit steps so each one streams or joins against
        # something small; as one statement this spilled 60+ GB to disk)
        con.execute("create or replace table sel_t as select id, topic from sel")
        con.execute(PIN)
        con.execute("""
          create or replace table core_out as
          select r.id as src, unnest(r.refs) as dst
          from read_parquet(?) r semi join sel_t s on s.id = r.id""", [refs])
        con.execute(UNPIN)
        log(f"  references made by the core: {con.execute('select count(*) from core_out').fetchone()[0]:,}")
        con.execute(f"""
          create or replace table agg as
          select dst, count(*) as cs_in from core_out group by dst having count(*) >= {ADOPT_MIN}""")
        con.execute("delete from agg where dst in (select id from sel_t)")
        con.execute("""
          create or replace table votes as
          select o.dst, s.topic, count(*) as n
          from core_out o semi join agg a on a.dst = o.dst join sel_t s on s.id = o.src
          group by all""")
        con.execute("""
          create or replace table cand as
          select a.dst as id, a.cs_in, arg_max(v.topic, v.n) as topic
          from agg a join votes v on v.dst = a.dst group by all""")
        log(f"  candidates: {con.execute('select count(*) from cand').fetchone()[0]:,}")
        # Pin the join as written (probe the 320M works, build on the few
        # candidates). Left to itself the planner has built the hash table on
        # the works side, titles and author lists included.
        con.execute(PIN)
        con.execute(f"""
          insert into sel
          select {cols}, c.topic, w.topic as own_topic, true as adopted, c.cs_in
          from read_parquet(?) w join cand c on c.id = w.id
          where {quality} and c.cs_in >= {ADOPT_SHARE} * greatest(w.cites, 1)""", [works])
        con.execute(UNPIN)
        con.execute("drop table core_out; drop table cand; drop table agg; drop table votes; drop table sel_t")
        n_all = con.execute("select count(*) from sel").fetchone()[0]
        log(f"adopted: {n_all - n_core:,} papers from other fields")

    # ---- repairs from the live API (see repair.py) --------------------------
    cache = RAW / "repair" / "api.jsonl"
    schema = ("{id:'BIGINT', canon:'BIGINT', title:'VARCHAR', year:'INT', date:'VARCHAR', doi:'VARCHAR', "
              "type:'VARCHAR', cites:'INT', venue:'VARCHAR', authors:'VARCHAR[]', n_authors:'INT', gone:'BOOLEAN'}")
    if cache.exists():
        con.execute(f"""create or replace table fix_raw as
                        select * from read_json(?, format='newline_delimited', columns={schema})""", [str(cache)])
    else:
        con.execute("""create or replace table fix_raw (id bigint, canon bigint, title varchar, year int,
                         date varchar, doi varchar, type varchar, cites int, venue varchar, authors varchar[],
                         n_authors int, gone boolean)""")
    con.execute("""create or replace table merge_map as
                   select id, any_value(canon) as canon from fix_raw where canon <> id group by id""")
    con.execute("""create or replace table fix as
                   select canon as id, any_value(title) as title, any_value(year) as year, any_value(date) as date,
                          any_value(doi) as doi, any_value(type) as type, any_value(venue) as venue,
                          any_value(authors) as authors, any_value(n_authors) as n_authors
                   from fix_raw where gone is not true and title is not null group by canon""")
    # ids the API no longer knows at all (deleted upstream, usually as junk)
    con.execute("""create or replace table gone as
                   select id from fix_raw group by id
                   having bool_and(coalesce(gone, false)) and bool_and(canon = id)""")
    con.execute("delete from sel where id in (select id from gone)")
    n_fix, n_merge = con.execute("select (select count(*) from fix), (select count(*) from merge_map)").fetchone()
    log(f"repairs: {n_fix:,} records verified against the API, {n_merge:,} duplicate ids to merge")
    norm = lambda c: f"regexp_replace(lower({c}), '[^a-z0-9]+', '', 'g')"
    con.execute(f"""
      create or replace table sel2 as
      with m as (select s.*, coalesce(mm.canon, s.id) as cid from sel s left join merge_map mm on mm.id = s.id),
           one as (select * from m qualify row_number() over (partition by cid order by (id = cid) desc, cites desc) = 1)
      select o.cid as id, coalesce(f.doi, o.doi) as doi, {tidy_title("coalesce(trim(f.title), o.title)")} as title,
             coalesce(try_cast(f.date as date), o.date) as date, coalesce(f.year, o.year)::smallint as year,
             coalesce(f.type, o.type) as type,
             {tidy_authors("case when len(f.authors) > 0 then f.authors else o.authors end")} as authors,
             case when f.n_authors > 0 then f.n_authors else o.n_authors end as n_authors,
             coalesce(f.venue, o.venue) as venue, o.n_refs, o.cites as cites_oa, o.fwci, o.retracted,
             o.topic, o.own_topic, o.adopted, o.cs_in,
             (f.id is not null and {norm('f.title')} <> {norm('o.title')}) as retitled,
             f.id is not null as verified
      from one o left join fix f on f.id = o.cid
      where not regexp_matches(lower(coalesce(trim(f.title), o.title)), '{JUNK_TITLE}')
        and coalesce(f.year, o.year) between {MIN_YEAR} and {MAX_YEAR}""")
    con.execute("drop table sel; alter table sel2 rename to sel")
    # titles shouted in capitals (old journals, mostly) are set in Title Case
    loud = con.execute("""select id, title from sel
                          where length(title) >= 12 and title = upper(title) and regexp_matches(title, '[A-Z]{5}')""").fetchall()
    if loud:
        import pyarrow as pa
        con.register("calm_titles", pa.table({"id": [r[0] for r in loud], "title": [calm_title(r[1]) for r in loud]}))
        con.execute("update sel set title = c.title from calm_titles c where c.id = sel.id")
        con.unregister("calm_titles")
    log(f"  {len(loud):,} all-capitals titles set in title case")
    n_sel, n_ret = con.execute("select count(*), count(*) filter (where retitled) from sel").fetchone()
    log(f"after merges and junk-title filter: {n_sel:,} papers ({n_ret:,} had the wrong title in the snapshot)")

    # ---- reviews and anonymous copies of a book --------------------------------
    # A textbook's citations are often split between the book and records that
    # only carry its title: reviews of it (filed under the reviewer's name) and
    # catalogue entries with no author at all. Fold those into the most cited
    # record of the same title published around the same time. Runs before the
    # venue clean-up below because the review digest is one of the tell-tales.
    edition = r"\s*[\(\[,:]?\s*(\d+(st|nd|rd|th)|second|third|fourth|fifth|revised|new)\s+ed(ition|n)?\.?\s*[\)\]]?\.?\s*$"
    con.execute(f"""
      create or replace table rdup as
      with k as (
        select id, cites_oa, year, type, coalesce(venue, '') as venue, coalesce(len(authors), 0) as na,
               regexp_replace(regexp_replace(lower(title), '{edition}', ''), '[^a-z0-9]+', '', 'g') as nt
        from sel where cites_oa >= {DEDUP_MIN_CITES}),
      r as (
        select * from k
        where cites_oa >= {REVIEW_MIN_CITES}
          and (((type = 'book-review' or venue = 'Choice Reviews Online') and length(nt) >= 15)
               or (na = 0 and length(nt) >= 28))),
      j as (
        select r.id, t.id as canon, row_number() over (partition by r.id order by t.cites_oa desc, t.id) as rn
        from r join k t on t.nt = r.nt and t.id <> r.id
        where t.na > 0 and t.venue <> 'Choice Reviews Online'
          and t.year between r.year - 4 and r.year + 3
          -- into a more cited record, or into the book itself if the review has
          -- not run too far ahead of it (a far bigger "review" is the book, mistyped)
          and (t.cites_oa > r.cites_oa or (t.cites_oa = r.cites_oa and t.id < r.id)
               or (t.type in ('book', 'monograph') and t.cites_oa * 3 >= r.cites_oa)))
      select id, canon from j where rn = 1""")
    hand = ",".join(map(str, set(overrides.FIX) | set(overrides.MERGE) | set(overrides.MERGE.values()))) or "null"
    con.execute(f"delete from rdup where id in ({hand})")    # hand-checked records keep what the hand decided
    n_rev = fold(con, "rdup")

    # A review is also often filed as "reviewer, author": the reviewer first, the
    # book's own authors after. (The same shape appears when the conference and
    # journal versions of a paper list the authors in a different order.) If a
    # record of the same title exists whose first author is one of this record's
    # later authors, they are one work.
    who = lambda a: f"(regexp_extract(lower({a}), '([^ ]+)$', 1) || ' ' || left(regexp_replace(lower({a}), '[^a-z]', '', 'g'), 1))"
    con.execute(f"""
      create or replace table c0 as
      with k as (
        select id, cites_oa, year, type, authors, {who("coalesce(authors[1], '')")} as a1,
               regexp_replace(regexp_replace(lower(title), '{edition}', ''), '[^a-z0-9]+', '', 'g') as nt
        from sel where cites_oa >= {DEDUP_MIN_CITES}),
      r as (
        select id, cites_oa, year, type, nt, a1, unnest(authors[2:]) as co from k
        where cites_oa >= {REVIEW_MIN_CITES} and len(authors) between 2 and 8 and length(nt) >= 15),
      rr as (select distinct id, cites_oa, year, type, nt, a1, {who('co')} as a2 from r),
      j as (
        select rr.id, t.id as canon,
               (t.cites_oa > rr.cites_oa or (t.cites_oa = rr.cites_oa and t.id < rr.id)) as bigger,
               row_number() over (partition by rr.id order by t.cites_oa desc, t.id) as rn
        from rr join k t on t.nt = rr.nt and t.a1 = rr.a2 and t.id <> rr.id
        where rr.a2 <> rr.a1 and length(rr.a2) >= 5
          -- a book is not folded into an article that shares its title and one author
          and (rr.type not in ('book', 'monograph') or t.type in ('book', 'monograph'))
          and (t.cites_oa > rr.cites_oa or (t.cites_oa = rr.cites_oa and t.id < rr.id)
               or (t.type in ('book', 'monograph') and t.cites_oa * 3 >= rr.cites_oa and t.year <= rr.year + 1)))
      select id, canon, bigger from j where rn = 1""")
    # towards the more cited record, or towards a book that is not itself being folded: no cycles
    con.execute(f"""create or replace table cdup as
                    select id, canon from c0 where (bigger or canon not in (select id from c0)) and id not in ({hand})""")
    n_rev += fold(con, "cdup")
    con.execute("drop table c0; drop table cdup")
    log(f"folded {n_rev:,} reviews and anonymous copies into the work they describe")
    venues = ",".join("'" + v + "'" for v in JUNK_VENUES)
    con.execute(f"update sel set venue = null where venue in ({venues}) or (regexp_matches(venue, '{JUNK_VENUE_RE}') and venue not like 'NASA STI%')")

    # ---- hand corrections (overrides.py) --------------------------------------
    con.execute("create or replace table ovr (id bigint, title varchar, authors varchar[], year int, venue varchar)")
    con.executemany("insert into ovr values (?, ?, ?, ?, ?)",
                    [(i, f.get("title"), f.get("authors"), f.get("year"), f.get("venue")) for i, f in overrides.FIX.items()])
    con.execute("""
      update sel set title = coalesce(o.title, sel.title),
                     authors = coalesce(o.authors, sel.authors),
                     n_authors = case when o.authors is null then sel.n_authors else len(o.authors) end,
                     year = coalesce(o.year, sel.year)::smallint,
                     date = case when o.year is null then sel.date else make_date(o.year, 1, 1) end,
                     venue = coalesce(o.venue, sel.venue),
                     verified = true
      from ovr o where o.id = sel.id""")
    con.execute("create or replace table hand_merge (id bigint, canon bigint)")
    con.executemany("insert into hand_merge values (?, ?)", list(overrides.MERGE.items()))
    con.execute("delete from hand_merge where canon not in (select id from sel)")   # only where the target is on this map
    con.execute("delete from merge_map where id in (select id from hand_merge)")
    con.execute("insert into merge_map select id, canon from hand_merge")
    con.execute("update merge_map set canon = h.canon from hand_merge h where merge_map.canon = h.id")
    drops = ",".join(map(str, overrides.DROP)) or "null"
    n0 = con.execute("select count(*) from sel").fetchone()[0]
    con.execute(f"delete from sel where id in ({drops}) or id in (select id from hand_merge)")
    n1 = con.execute("select count(*) from sel").fetchone()[0]
    n_fix = con.execute("select count(*) from ovr o join sel s on s.id = o.id").fetchone()[0]
    log(f"hand corrections: {n_fix} records fixed, {n0 - n1} merged away or dropped")

    # ---- duplicates the API did not know about ------------------------------
    # The same work often has several records (preprint, proceedings, journal,
    # later editions). Same title and same first-author surname: fold them into
    # the most cited record.
    con.execute(f"""
      create or replace table tdup as
      with k as (
        select id, cites_oa, year, type, {norm('title')} as nt,
               regexp_extract(lower(coalesce(authors[1], '')), '([^ ]+)$', 1) as surname,
               left(regexp_replace(lower(coalesce(authors[1], '')), '[^a-z]', '', 'g'), 1) as initial
        from sel where cites_oa >= {DEDUP_MIN_CITES}),
      g as (
        select nt, surname, initial, arg_max(id, cites_oa) as canon, arg_max(year, cites_oa) as canon_year
        from k where length(nt) >= 15 and surname <> ''
        group by nt, surname, initial having count(*) > 1)
      select k.id, g.canon from k join g using (nt, surname, initial)
      where k.id <> g.canon
        -- two papers a generation apart that happen to share a title are not one work,
        -- unless it is a book and its later editions
        and (abs(k.year - g.canon_year) <= 12 or k.type in ('book', 'book-chapter', 'reference-entry'))""")
    con.execute("update merge_map set canon = t.canon from tdup t where merge_map.canon = t.id")
    con.execute("insert into merge_map select id, canon from tdup where id not in (select id from merge_map)")
    con.execute("delete from sel where id in (select id from tdup)")
    n_dup = con.execute("select count(*) from tdup").fetchone()[0]
    log(f"merged {n_dup:,} duplicate records by title and first author")

    # ---- citations into the corpus, from every work in OpenAlex ------------
    # ~3 billion reference rows stream through here; only the rows touched by a
    # merge can have become duplicates, so only those are de-duplicated.
    con.execute("create or replace table hot as select distinct canon as id from merge_map")
    con.execute("""create or replace table targets as
                   select id from sel union select id from merge_map where canon in (select id from sel)""")
    expansion_citers(con)
    con.execute(PIN)
    con.execute("""
      create or replace table inbound0 as
      select r.ref as dst, r.id as src, r.year as src_year
      from (select id, year, unnest(refs) as ref from read_parquet(?)) r
      semi join targets t on t.id = r.ref
      anti join xpac x on x.id = r.id""", [refs])
    con.execute(UNPIN)
    con.execute("drop table xpac")
    con.execute("""
      create or replace table inbound_raw as
      select coalesce(md.canon, i.dst) as dst, coalesce(ms.canon, i.src) as src, i.src_year
      from inbound0 i
      left join merge_map md on md.id = i.dst
      left join merge_map ms on ms.id = i.src
      where coalesce(md.canon, i.dst) <> coalesce(ms.canon, i.src)""")
    con.execute("drop table inbound0; drop table targets")
    log("  references into the corpus collected")
    con.execute("""
      create or replace table inbound as
      select dst, src, src_year from inbound_raw
      where dst not in (select id from hot) and src not in (select id from hot)
      union all
      select dst, src, min(src_year) as src_year from inbound_raw
      where dst in (select id from hot) or src in (select id from hot)
      group by dst, src""")
    con.execute("drop table inbound_raw")
    m, m_oa = con.execute("select (select count(*) from inbound), (select sum(cites_oa) from sel)").fetchone()
    log(f"inbound citations: {m:,} (the snapshot's own counts sum to {m_oa:,})")

    # citations per paper per year; everything below is derived from this
    con.execute(f"""
      create or replace table h as
      select dst as id, coalesce(src_year, 0)::smallint as year, count(*)::int as n
      from inbound group by all""")
    # (a citation from a record with no usable year has no bar in the history,
    # so it is not counted either: a paper's count is always the sum of its bars)
    con.execute(f"""create or replace table counts as
                    select id, sum(n)::int as cites from h where year between {MIN_YEAR} and {MAX_YEAR} group by id""")
    log("  citations per paper per year counted")

    # A record that had the wrong title was also classified by the wrong text:
    # file it under the topic of the papers that cite it instead.
    con.execute("""
      create or replace table retopic as
      with votes as (
        select i.dst as id, c.topic, count(*) as n
        from inbound i join sel c on c.id = i.src
        where i.dst in (select id from sel where retitled) group by all)
      select id, arg_max(topic, n) as topic from votes group by id""")

    # ---- re-date later editions ---------------------------------------------
    con.execute(f"""
      create or replace table redate as
      with cand as (
        select h.id from h join sel s on s.id = h.id
        where h.year between {MIN_YEAR} and {MAX_YEAR}
        group by h.id, s.year
        having sum(h.n) >= {REDATE_MIN_CITES}
           and sum(h.n) filter (where h.year < s.year - 1) > {REDATE_SHARE} * sum(h.n)
           and h.id not in (select id from ovr where year is not null)),   -- a year set by hand stays
      cum as (
        select h.id, h.year, sum(h.n) over (partition by h.id order by h.year) as upto,
               sum(h.n) over (partition by h.id) as total
        from h join cand using (id) where h.year between {MIN_YEAR} and {MAX_YEAR})
      select id, greatest(min(year) - 1, {MIN_YEAR})::smallint as year
      from cum where upto >= 0.02 * total group by id""")
    n_re = con.execute("select count(*) from redate").fetchone()[0]
    log(f"re-dated: {n_re:,} papers whose citations begin before their listed year")

    # ---- records we cannot trust ---------------------------------------------
    # Every record found carrying another paper's title had a Dagstuhl (DROPS)
    # DOI grafted onto it. Where the API has not confirmed such a record, and it
    # is well cited and either filed under some other venue or cited from before
    # it existed, leave it off the map rather than show a known paper under a
    # wrong name. (Thousands of barely-cited Dagstuhl papers match the venue test
    # for dull reasons; those are left alone.)
    con.execute("""
      create or replace table suspect as
      select s.id from sel s left join redate r on r.id = s.id
      where not s.verified and s.doi like '10.4230/%' and s.cites_oa >= 50
        and (r.id is not null or not regexp_matches(lower(coalesce(s.venue, '')), 'drops|dagstuhl|lipics|oasics'))""")
    con.execute("delete from sel where id in (select id from suspect)")
    log(f"left out {con.execute('select count(*) from suspect').fetchone()[0]:,} unverified records with a grafted DOI")

    # Rank by citations: pid 0 is the most cited paper. Everything downstream
    # leans on this (level of detail, search ordering, top-N lists).
    con.execute("""
      create or replace table idmap as
      select s.id, (row_number() over (order by coalesce(c.cites, 0) desc, s.id) - 1)::int as pid
      from (select id from sel) s left join counts c on c.id = s.id""")
    con.execute("""
      create or replace table papers as
      select m.pid, s.id, s.doi, s.title,
             case when r.id is null then s.date else make_date(r.year, 1, 1) end as date,
             coalesce(r.year, s.year)::smallint as year,
             case when r.id is null then null else s.year end as year_listed,
             s.type, s.authors, s.n_authors, coalesce(rt.topic, s.topic) as topic, ta.area, s.own_topic,
             s.adopted, s.cs_in, s.venue, s.n_refs, coalesce(c.cites, 0) as cites, s.cites_oa, s.fwci,
             s.retracted, s.retitled
      from sel s
      join idmap m on m.id = s.id
      left join counts c on c.id = s.id
      left join retopic rt on rt.id = s.id
      join topic_area ta on ta.topic = coalesce(rt.topic, s.topic)
      left join redate r on r.id = s.id""")
    con.execute("copy (select * from papers order by pid) to ? "
                "(format parquet, compression zstd, row_group_size 200000)", [str(out / "papers.parquet")])
    n = con.execute("select count(*) from papers").fetchone()[0]
    log(f"papers.parquet: {n:,} papers")

    con.execute("""
      copy (select s.pid as src, d.pid as dst
            from inbound e join idmap d on d.id = e.dst join idmap s on s.id = e.src
            where s.pid <> d.pid)
      to ? (format parquet, compression zstd)""", [str(out / "edges.parquet")])
    e = con.execute("select count(*) from read_parquet(?)", [str(out / "edges.parquet")]).fetchone()[0]
    log(f"edges.parquet: {e:,} in-corpus citations")

    con.execute(f"""
      copy (select d.pid, h.year, h.n from h join idmap d on d.id = h.id
            where h.year between {MIN_YEAR} and {MAX_YEAR} order by pid, year)
      to ? (format parquet, compression zstd)""", [str(out / "hist.parquet")])
    log("hist.parquet written")
    con.execute("drop table inbound; drop table sel; drop table redate; drop table counts; drop table retopic; drop table tdup; drop table rdup; drop table h; drop table hot; drop table suspect; drop table ovr; drop table hand_merge; drop table gone")
    con.close()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
