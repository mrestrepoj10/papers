"""A small construction map from the OpenAlex API, to look at without the full build.

Takes the most cited works of each stream, all time and since 2022, by the same
rules as the full map (construction.py). That is some fifteen thousand real papers
and a few minutes. No account is needed, but OpenAlex gives each network address a
small free allowance a day, and one preview uses most of it. If it runs out, rerun
the next day: searches that finished are kept. A free key (openalex.org/settings/api)
in OPENALEX_API_KEY raises the allowance.

Citations are counted only between the papers in the preview, so the counts are
far below the real ones. The full build counts citations from all of OpenAlex.
Everything stays in data/preview, apart from data/raw and data/build.

    .venv/bin/python pipeline/preview.py              # fetch what is missing, then build
    .venv/bin/python pipeline/preview.py --offline    # build from what is already fetched
    .venv/bin/python pipeline/preview.py --fresh      # fetch everything again
    PAPERS_BUILD=data/preview/data/build PORT=4600 bun server/index.ts
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

import bake
import check
import construction
import corpus
import layout
import lenses
import links

HOME = Path(__file__).resolve().parent.parent / "data" / "preview"
LABEL = construction.LABEL + " (preview)"
SELECT = ("id,doi,title,publication_date,publication_year,language,type,authorships,primary_topic,topics,"
          "primary_location,best_oa_location,is_retracted,is_paratext,referenced_works,cited_by_count,fwci")
RECENT = "from_publication_date:2022-01-01"
# Title searches that cover THEMES. They fetch too much; the rules there choose.
# Keep each under 80 characters: OpenAlex ignores a longer one and returns everything.
# A search costs ten times as much of the daily allowance as a plain list.
THEME_SEARCHES = [
    '"prefabricated construction"|"offsite construction"|"modular construction"',
    '"prefabricated buildings"|"modular buildings"|"industrialized construction"',
    '"lean construction"|"last planner"|"takt planning"',
    '"line of balance"|"lookahead planning"|"location-based scheduling"',
    '"compliance checking"|"rule checking"|"code checking"',
    '"building codes"|"building regulations"|"building permit"',
    '"scan-to-BIM"|"construction progress"|"progress monitoring"',
    '"as-built"|"point cloud"|"laser scanning",primary_topic.id:T11006',
    '"megaprojects"|"capital projects"',
    '"cost overruns"|"reference class forecasting"|"cost contingency"',
    '"front-end planning"|"front-end loading"|"earned value"',
    '"oil and gas projects"|"mining projects"|"petrochemical projects"',
    '"real estate projects"|"real estate development"',
]
SHARED = {10395, 11006}      # the topics that most of the THEMES are drawn from, so read further down


class AllowanceUsed(Exception):
    """OpenAlex's free daily allowance for this network address (or key) is spent"""


def get(path, **query):
    if os.environ.get("OPENALEX_API_KEY"):
        query["api_key"] = os.environ["OPENALEX_API_KEY"]
    url = f"https://api.openalex.org/{path}?" + urllib.parse.urlencode(query, safe=":|,")
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "papers-map/0.1"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            said = e.read(600).decode(errors="replace")
            if e.code == 429 and "budget" in said.lower():
                raise AllowanceUsed(said)
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise SystemExit(f"OpenAlex answered {e.code} for {path}: {said}")
        except OSError as e:
            if attempt == 5:
                raise SystemExit(f"Could not reach OpenAlex: {e}")
        time.sleep(3 * (attempt + 1))


def requests():
    """(filter, pages of 100), most cited first"""
    for topics in construction.TOPICS.values():
        for t in topics:
            yield f"primary_topic.id:T{t}", 10 if t in SHARED else 4
            yield f"primary_topic.id:T{t},{RECENT}", 4 if t in SHARED else 2
    for topics in construction.BROAD.values():
        for t in topics:
            yield f"primary_topic.id:T{t},title.search:construction", 2
            yield f"primary_topic.id:T{t},title.search:construction,{RECENT}", 1
    for words in THEME_SEARCHES:
        yield f"title.search:{words}", 3
        yield f"title.search:{words},{RECENT}", 2
    for j in construction.JOURNALS:
        yield f"primary_location.source.id:S{j}", 2
    for j in construction.BROAD_JOURNALS:
        yield f"primary_location.source.id:S{j}", 8


def tail(url, n=22):
    return int(url[n:]) if url and url[n:].isdigit() else None


def row(w):
    place = w.get("primary_location") or {}
    source = place.get("source") or {}
    best = w.get("best_oa_location") or {}
    topic = w.get("primary_topic") or {}
    authors = [a["author"]["display_name"] for a in w.get("authorships") or [] if (a.get("author") or {}).get("display_name")]
    refs = [r for r in map(tail, w.get("referenced_works") or []) if r]
    return {
        "id": tail(w["id"]), "doi": (w.get("doi") or "").removeprefix("https://doi.org/") or None, "title": w.get("title"),
        "date": datetime.date.fromisoformat(w["publication_date"]) if w.get("publication_date") else None,
        "year": w.get("publication_year"), "lang": w.get("language"), "type": w.get("type"),
        "authors": authors[:12], "n_authors": len(authors), "topic": tail(topic.get("id")), "topic_score": topic.get("score"),
        "topics": [t for t in (tail(t.get("id")) for t in w.get("topics") or []) if t],
        "venue": source.get("display_name"), "venue_id": tail(source.get("id")), "retracted": bool(w.get("is_retracted")),
        "n_refs": len(refs), "cites": w.get("cited_by_count") or 0, "fwci": w.get("fwci"), "refs": refs,
        "pdf_url": best.get("pdf_url"), "oa_url": best.get("landing_page_url"),
        "primary_pdf": place.get("pdf_url"), "landing_url": place.get("landing_page_url"),
    }


S, I16, I32, I64 = pa.string(), pa.int16(), pa.int32(), pa.int64()
WORKS = pa.schema([("id", I64), ("doi", S), ("title", S), ("date", pa.date32()), ("year", I16), ("lang", S), ("type", S),
                   ("authors", pa.list_(S)), ("n_authors", I32), ("topic", I32), ("topic_score", pa.float64()),
                   ("topics", pa.list_(I32)), ("venue", S), ("venue_id", I64), ("retracted", pa.bool_()),
                   ("n_refs", I32), ("cites", I32), ("fwci", pa.float32())])
REFS = pa.schema([("id", I64), ("year", I16), ("refs", pa.list_(I64))])
LINKS = pa.schema([("id", I64), ("doi", S), ("pdf_url", S), ("oa_url", S), ("primary_pdf", S), ("landing_url", S)])


def write(rows, schema, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist([{k: r[k] for k in schema.names} for r in rows], schema), path)


def read(raw):
    """What an earlier run fetched: {id: row}, and how many pages of each search"""
    if not (raw / "searches.json").exists():
        return {}, {}
    rows = {r["id"]: {**r, "refs": []} for r in pq.read_table(raw / "works/0000.parquet").to_pylist()}
    for name in ("links", "refs"):
        for r in pq.read_table(raw / name / "0000.parquet").to_pylist():
            rows[r["id"]].update(r)
    return rows, json.loads((raw / "searches.json").read_text())


def mirror(raw):
    """The same files as the full mirror has, with only these papers in them."""
    found, done = read(raw)
    asks = [(what, pages) for what, pages in requests() if done.get(what, 0) < pages]
    stopped = None
    try:
        made_up = {t for t, _ in construction.THEME_TOPICS.values()}     # corpus.py adds these
        ids = "|".join(f"T{t}" for t, _ in construction.topic_area() if t not in made_up)
        topics = get("topics", filter=f"openalex:{ids}", **{"per-page": "100"})["results"]
        keep = ("id", "display_name", "subfield", "field", "updated_date")
        (raw / "taxonomy" / "topics").mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist([{k: t.get(k) for k in keep} for t in topics]), raw / "taxonomy/topics/topics.parquet")
        for n, (what, pages) in enumerate(asks, 1):
            for page in range(done.get(what, 0) + 1, pages + 1):
                answer = get("works", filter=what, sort="cited_by_count:desc", select=SELECT, page=str(page), **{"per-page": "100"})
                if answer["meta"]["count"] > 10_000_000:
                    raise SystemExit(f"OpenAlex ignored this filter and returned everything: {what}")
                got = answer["results"]
                for w in got:
                    if not w.get("is_paratext") and tail(w["id"]):
                        found[tail(w["id"])] = row(w)
                time.sleep(0.15)
                if len(got) < 100:
                    break
            done[what] = pages
            if n % 10 == 0 or n == len(asks):
                print(f"  {n} of {len(asks)} searches, {len(found):,} papers", flush=True)
    except AllowanceUsed as e:
        stopped = e
    if found:
        rows = list(found.values())
        write(rows, WORKS, raw / "works/0000.parquet")
        write([r for r in rows if r["refs"]], REFS, raw / "refs/0000.parquet")
        write(rows, LINKS, raw / "links/0000.parquet")
        (raw / "manifest.json").write_text(json.dumps({"entity": "works", "files": [{}]}))
        (raw / "searches.json").write_text(json.dumps(done, indent=1))
    if stopped:
        left = sum(done.get(what, 0) < pages for what, pages in asks)
        raise SystemExit(f"{stopped}\n\nOpenAlex's free allowance is used up with {left} of {len(asks)} searches to go. "
                         f"{len(found):,} papers are kept. Rerun after the reset to go on, or with --offline to build from these.")


def build():
    """Run the stages of build.sh with data/preview in place of the repository's data folder."""
    for module in (corpus, layout, bake, lenses, links, check):
        module.ROOT = HOME
    corpus.RAW = links.RAW = HOME / "data" / "raw"
    for module, extra in ((corpus, ["--curated", "construction", "--label", LABEL, "--memory", "2GB"]),
                          (layout, []), (bake, []), (lenses, []), (check, [])):
        sys.argv = [module.__name__, "--name", "construction", *extra]
        module.main()


def main():
    ap = argparse.ArgumentParser(description="A small construction map from the OpenAlex API")
    ap.add_argument("--fresh", action="store_true", help="fetch everything again")
    ap.add_argument("--offline", action="store_true", help="build from what is already fetched")
    args = ap.parse_args()
    raw = HOME / "data" / "raw"
    if args.fresh:
        shutil.rmtree(raw, ignore_errors=True)
    if not args.offline:
        print("Reading the most cited construction papers from OpenAlex", flush=True)
        mirror(raw)
    build()
    print(f"\nPreview ready. Start it with\n  PAPERS_BUILD=data/preview/data/build bun server/index.ts")


if __name__ == "__main__":
    main()
