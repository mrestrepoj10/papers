# Papers guide

[Overview](../README.md) · [Download the maps](#install-the-finished-maps) · [Run locally](#run-it) · [Build a map](#rebuild-the-data) · [Checks](#checks) · [Data limitations](#known-limitations)

Every paper of a field placed on one zoomable map: time runs vertically,
research areas flow as streams from left to right, dot size is citations, and
lines are citations between papers. Zoom out and only the landmarks show; zoom
in and the rest of the field fills in.

The main map is computer science: 13.6 million papers from
[OpenAlex](https://openalex.org) with 115 million citations between them. The
same pipeline maps any other field or subfield (aerospace, civil, biomedical
and electrical engineering are built as examples); the menu at the top left
switches between maps in place: the bar stays, the new map fades in over the
old one and the area tabs change (`switchMap` in `web/src/actions.ts`). In
that menu a map goes by one word, all about the same length, so the menu keeps
one width (`MAP_SHORT` in `pipeline/names.py`).

- **Map styles.** Open the style menu near the top right or use `[` and `]` to
  switch between Atlas and Tide.
  Hover or arrow through the menu for a preview. Click or press Enter to keep
  a style, or Escape to go back. A shared view includes the chosen style.
  New visits open in Tide. Choosing Tide again restores the streams from
  any arrangement. Each research area keeps its colour in both styles.
- **Tide.** Open [the live map](http://localhost:4600/?map=cs#style=tide).
  Reflections follow each research channel from recent work to older work.
  Adjacent colours blend at their shared edge, including when a filter
  brings two fields together. Hover a paper to send a ripple downstream.
  The water darkens gently toward earlier years. Dots stay light in the dark
  theme and dark in the light theme across the whole timeline. The width at
  each year encodes the field's share of research. The pause button stops the current,
  and a system preference for reduced motion starts the water still.
- **Reading the marks.** A paper's size shows its citation count. Fill compares
  its citation rate over the last three years with its lifetime pace. The
  slower its recent pace, the more hollow the dot. The smallest papers also
  fade into view as you zoom.
  Tide’s currents appear in the field arrangement with research
  area colour selected. The other arrangements and numeric colour scales
  keep their own axes and legends. Each style uses the same paper positions,
  annual boundaries, filters and citations. Choose the light or dark interface
  independently of the map style.
- **Sizes follow the years in view.** The most cited paper of the years on
  screen is always drawn at about the same large size, and everything else
  scales down from it. Look at the last five years and the dots grow, because
  nothing there has had time to gather what the classics have; the size key
  in the bar always shows the true numbers. The map knows the most cited
  paper of each slice of the time axis from `timeTop` in `meta.json`
  (`pipeline/timetop.py`); see `sizeGain` in `web/src/map/map.ts`.
- **Few enough dots to read.** The map draws the most cited papers of whatever
  is on screen, a few thousand at a time, and more as you zoom in. Where
  enlarged dots would flood the page, the least cited of them are thinned out
  (`thin` in `map.ts`). Where a view would come out sparse, because the most
  cited papers of a tile are its older ones and the view is of recent years,
  finer levels are added until it holds about as many dots as any other view
  (`refill`). A note in the top right corner says how many papers of
  the view have no dot; it reaches zero when you are zoomed all the way in.
  The count comes from the tile index, which says how many papers lie under
  each tile (`pipeline/tileindex.py`).
- **Four arrangements**, switched with the icons beside the search box. Time
  is the vertical axis in all of them; what changes is what left-to-right
  means, and the papers slide sideways from one arrangement to the next:
  - *by field* (the main map): where a paper sits among the research areas;
  - *by citations*: the most cited papers of every era, furthest right;
  - *by citations in the last three years*: what is being read now, whatever
    its age, so a 1997 paper can sit beside this year's;
  - *by lifespan*: how far into its life a paper was when half of its
    citations had arrived. Early bursts are on the left, papers still rising
    on the right.
- **Click a paper** to see what it cites, what cites it, and how its citations
  accumulated year by year (a fast burn, a slow burn, still rising...), charted
  in the detail pane.
- **Read paper** opens a known open-access copy, sometimes a preprint or a
  page linking to the full text. **Paper page** uses the DOI. **Source page**
  opens a publisher or repository record. Access on those pages varies.
  **Scholar** searches for other copies and **OpenAlex** opens the metadata.
  If no direct link is available, the first action is **Find on Scholar**.
- **Its lineage** traces the most cited work it builds on back four
  generations, and the most cited work that builds on it.
- **Hover a paper** to sketch its strongest links without selecting it.
  A small bounce leaves the click target in place. In Tide, the surrounding
  water ripples briefly. In Atlas two rings travel outward. Links
  leave from under the paper and are drawn like pen strokes: every link along
  its own length at the same speed, so one twice as long takes twice as long
  (`u_along` in the link shader, `PEEK_SPEED` in `map.ts`); a chosen paper's
  links are drawn the same way. Every link ends at a dot: the papers at the
  far ends are drawn with the sketch even if the map does not have them on
  screen at that zoom.
- **Switch an area off** and the remaining streams expand to fill the width
  year by year. The papers, links and labels move with their streams. The
  level of detail changes continuously with the width of each channel.
  This is a warp of x built from the stream edges (`web/src/map/warp.ts`),
  read by the two vertex shaders from a small float texture and by everything
  else through `fx()` in `map.ts`. Field arrangement only.
- **Changing arrangements.** On a change of arrangement two sets
  of papers make the whole journey together: what the old arrangement was
  showing, and what the new one will show for the view the camera is heading
  to. The first fades out and the second in on the way, so a paper in both is
  simply seen to move, and what arrives is exactly what stays. The tiles of
  the other arrangements do not carry field positions, so those are fetched
  for the papers involved (`POST /api/fieldx`) before the move starts.
  Flipping time turns the map over about its middle.
- **Discover** lists the landmarks of each area by a few notions of importance
  (most cited, hot right now, classics still in use, slow burns, fast burns),
  pins them on the map, and shows each one's citation curve.
- **Colour and position.** The four buttons on the left of the lower row
  change colour and slide papers into a related arrangement. Research area
  restores the streams. Burst or long life arranges papers by lifespan.
  Recent share places them by the number of citations in the last three
  years. Citations per year places them by total citations. The top row can
  then change the horizontal axis. Choosing Field also restores area colours.
  After the four buttons stands a tab per research area, its name in the
  area's colour while the area is shown and plain once it is switched off,
  on two lines when it has more than one word (press a tab to hide or show
  the area, double-click to show it alone),
  or the scale when colour is a number. Citation links, paper titles and the
  names of the fields written on the map are each switched in the upper row. A category is named in two or three words so its tab is
  not cut short (`pipeline/names.py`).
  At most ten papers are named at once, the most cited ones in view; the rest
  give their titles on hover.
- **Zooming and panning.** Drag from an empty part of the map to zoom to a
  rectangle. The years at its edges appear as you drag. Escape cancels the
  box and `0` returns to the whole map. Shift-drag, drag from a paper, or
  drag with one finger to pan. A side panel or
  bottom sheet can uncover a paper at the edge without changing the zoom limit.
- **The years down the left side are a control.** Point at a year to read it
  across the map: how many papers it has and what share of them each stream
  holds (a stream's width is that share, with well-cited papers counting for
  more). Drag along the years to zoom into a period, scroll over them to
  stretch time, double-click them to come back. The buttons in the bar jump to
  all of time or the last 20, 10 or 5 years.
- The outline behind the years is papers published per year: the streams fill
  the full width in every year, so this is where the field's growth shows.
- Citation lines take the colour of the paper they belong to and are drawn
  heavier for much-cited papers, so the strong links stand out.
- The time axis is logarithmic (`log(2040 - year)`), so the crowded recent
  decades get room and the 1950s are still on the page.
- **Every control is in the bar across the top:**
  which map, search, Discover, the arrangements, what is drawn, the year
  presets and the view in the upper row, the key in the lower one. Nothing
  in the bar changes width or place when the view, the arrangement or the map
  changes. A paper and Discover open as a panel floating over the right of
  the map. The map keeps its size and place under it; only a paper that would
  be hidden by the panel is slid clear of it, and a paper flown to from the
  search lands in the middle of what the panel leaves free (`paneCover` in
  `actions.ts`, `View.cover`). Hover over the info button for a preview of
  the guide. Click once to pin it and again to close it. On a phone the panel is a
  sheet over the foot of the map.
- The toolbar, sidebar and menus use neutral grays. Colour identifies
  research areas and data on the map. A highlight slides between choices
  for arrangement, colour and time. An underline marks each enabled layer.
  Paper titles float above the streams.
  See `web/src/styles.css`, `web/src/map/styles.ts` and `web/src/map/theme.ts`.
- Views are shareable: the address carries the camera, the selected paper and
  the display settings.

## Install the finished maps

The [data release](https://github.com/bddicken/papers/releases/tag/maps-2026-10-14-v1)
contains the five maps built from the October 14, 2026 OpenAlex snapshot,
including the corrected records and additional reading links. Use this version
to keep shared paper ids, rankings and links consistent across machines.

Install [Bun](https://bun.sh/) and `tar` on macOS or Linux. Downloads come
directly from GitHub without a login. Choose one command to run from the
repository root.

| Map | Setup command | Download |
|---|---|---:|
| All five | `./setup.sh --prebuilt` | 18.15 GB |
| Computer science | `./setup.sh --prebuilt cs` | 8.52 GB |
| Aerospace | `./setup.sh --prebuilt aero` | 1.47 GB |
| Civil and structural | `./setup.sh --prebuilt civil` | 1.69 GB |
| Biomedical | `./setup.sh --prebuilt biomed` | 2.16 GB |
| Electrical and electronic | `./setup.sh --prebuilt ee` | 4.31 GB |

Allow about 40 GB free for all five, or 25 GB for computer science alone.
The installer needs no Python environment. For each map, it uses the tag
and SHA-256 checksums in [maps.json](../tools/maps.json) to download and
verify the parts. It unpacks the map into a temporary folder, moves the
finished `serve/` directory into `data/build/<name>/` and removes the parts.
If interrupted, rerun the same command to reuse verified parts and installed
maps. Existing maps are kept. To switch a map to the release version, move
its existing `data/build/<name>/` folder aside first.

The download includes all four views, search, citations and reading links.
For the source data or a different research field, use the
[public OpenAlex build](#rebuild-the-data) instead.

## Run it

Run commands from the repository root. Install [Bun](https://bun.sh/) and
[download](#install-the-finished-maps) or [build](#rebuild-the-data) a map
first. If you already have a built map, put its `serve/` folder in
`data/build/<name>/` or set
`PAPERS_BUILD` to the directory containing the map folders when starting
the server.

```sh
./start.sh        # builds the web app if needed, then serves every built map on http://localhost:4600
```

For UI work, start Vite in a second terminal. It proxies data requests to the
Bun server on port 4600.

```sh
cd web && bun run dev          # http://localhost:4610
```

## Add reading links to existing maps

New builds include reading links. Older maps work with DOI, Scholar and
OpenAlex links alone. To add open copies and source pages, keep the original
`data/raw/manifest.json` if you have it so the links come from the same
OpenAlex snapshot. If you only copied the maps, prepare the Python tools first.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
```

Then download just the reading links and update all built maps.

```sh
.venv/bin/python pipeline/fetch_openalex.py --links-only
.venv/bin/python pipeline/links.py --all       # or --name cs for one map
```

The first command reads just the link metadata from S3. It resumes interrupted
downloads in `data/raw/links/` (about 14 GB for the October 2026 snapshot).
The second matches the works in each `serve/papers.sqlite` and atomically
replaces `serve/links.sqlite`. It reports
how many entries have open copies, other source pages, only a DOI or only
search and metadata links. It respects `PAPERS_BUILD`. A running server picks
up the new index on the next paper request. The graph, tiles, search index
and shared paper ids stay intact.

For additional open copies, run `.venv/bin/python pipeline/refresh_copies.py`
between those two commands. It uses the built maps' `papers.parquet` files,
downloads public article identifiers from PubMed Central and reads selected
arXiv metadata with DuckDB's `httpfs` extension. With the full OpenAlex mirror
present it also looks for copies in other fields. It saves the matches in
`data/raw/repair/copies.parquet`. Subsequent bakes and link updates reuse
that file offline.

Add `--refresh-missing` to the second command to check the live OpenAlex API
for alternate locations where neither a DOI nor a usable link was found.
It checks alternate copies and recognized repository identifiers in batches
of up to 100 work ids per request. It respects the API rate limit and caches
successful matches in `data/raw/repair/links.jsonl`. Keep that cache with the
snapshot to reuse matches offline, including records later removed from the API.

The project includes replacements for retired conference and repository
links in `pipeline/archived_links.jsonl`. Each row holds an OpenAlex work id,
a URL and a flag for open access. These are used only when a work has no
DOI or other usable location. For example, old IAEE conference links were
matched by title, author and year to the item numbers in the
[proceedings catalog](https://iaee.org/events/energy-expectations-and-uncertainty/proceedings?query=C16BER-151RIC).

Both caches and the link indexes are generated data. To deploy the same
links elsewhere, copy each map's `serve/links.sqlite` with the rest of
`serve/`. To reproduce them locally, keep the two caches with the mirror.

## Rebuild the data

On macOS or Linux, install Python 3.9+ with `venv`, pip and SQLite FTS5,
plus [Bun](https://bun.sh/) for the web app. From the root of a fresh clone,
choose **one** setup command. No OpenAlex account, API key or AWS credentials
are needed.

```sh
./setup.sh                  # civil engineering construction (default)
./setup.sh --all            # computer science and the four engineering maps
./setup.sh aero             # one map by name: construction, cs, aero, civil, biomed or ee
./setup.sh --download-only  # just the shared data for custom builds
```

Once you have built a map, run `./start.sh` and open
[localhost:4600](http://localhost:4600). On subsequent starts you can skip setup.

### What setup downloads

The public build creates a local `.venv`, installs the
[pipeline dependencies](../pipeline/requirements.txt), and reads the public
OpenAlex [works manifest](https://openalex.s3.amazonaws.com/data/parquet/works/manifest.json)
and [topics manifest](https://openalex.s3.amazonaws.com/data/parquet/topics/manifest.json).
It downloads the topic taxonomy and reads selected columns of each works
file, including references and reading links. All five maps share the same
mirror in `data/raw/`. Setup builds the requested maps in `data/build/`
and checks their graphs, search indexes, paper links and a sample of map tiles.

- Allow several hours on the first run. The October 2026 snapshot needs about
  60 GB for the mirror. Allow about 100 GB free for the computer science build
  or 130 GB for all five, including temporary files. The network transfer is
  larger than the compressed files saved locally.
- To resume a download, rerun the same command. It skips completed files and
  built maps. Keep `data/raw/manifest.json` with the numbered files and
  `data/raw/taxonomy/topics.json` with the topic files. To change snapshots,
  start with an empty `data/raw/` so the files stay together.
- Set `WORKERS=4` to reduce parallel downloads or `MEMORY=6GB` to lower
  DuckDB's memory budget, for example `WORKERS=4 MEMORY=6GB ./setup.sh`.
  Other stages also need memory. Set `PYTHON=python3.12` on the first run
  to choose the Python executable.
- Public snapshots change. Paper counts, ranks and reading links can vary
  by snapshot and by the optional metadata corrections and
  [archive lookups](#add-reading-links-to-existing-maps). Setup only
  downloads data from OpenAlex.

To rebuild a map from an existing mirror, run `pipeline/build.sh cs`
(or another map name). To repeat just the download in an existing environment,
use `.venv/bin/python pipeline/fetch_openalex.py`.

### Individual stages

To check titles against the live API before building the map, run these
steps after `./setup.sh --download-only` in place of `pipeline/build.sh cs`.

```sh
.venv/bin/python pipeline/corpus.py --name cs   # select the papers, build the citation graph
.venv/bin/python pipeline/repair.py --name cs   # optional: re-verify the top papers against the live API
.venv/bin/python pipeline/corpus.py --name cs   #   ...and apply what it found
.venv/bin/python pipeline/layout.py --name cs   # place every paper on the map
.venv/bin/python pipeline/bake.py   --name cs   # tiles, search, reading links and graph -> data/build/cs/serve
.venv/bin/python pipeline/lenses.py --name cs   # tiles of the other arrangements
```

`pipeline/build.sh cs` runs the corpus, layout, bake and lenses stages in
sequence. The optional repair step can be skipped.

### Other fields

The raw mirror covers all of OpenAlex, so another map is only a rebuild:

```sh
# a whole OpenAlex field (its subfields become the streams) ...
.venv/bin/python pipeline/corpus.py --name math --field 26
# ... or one or more subfields (their topics become the streams)
.venv/bin/python pipeline/corpus.py --name aero --subfield 2202 --label "Aerospace engineering"
.venv/bin/python pipeline/layout.py --name aero && .venv/bin/python pipeline/bake.py --name aero
.venv/bin/python pipeline/lenses.py --name aero
```

A map can also be picked by hand. `--curated construction` reads its topics,
journals and title phrases from `pipeline/construction.py`, and
`pipeline/test_construction.py` checks where they file a paper.

```sh
pipeline/build.sh construction
```

`pipeline/build_more.sh` builds the example engineering maps. The server picks
up every `data/build/<name>/serve` it finds; open one with `/?map=<name>`.
Computer science has hand-made areas and colour groups (`pipeline/areas.py`);
for any other map the areas come from OpenAlex's taxonomy and the eight colour
groups are cut from the citation structure automatically. Field and subfield
ids are in the topics under `data/raw/taxonomy/topics/`.

| stage | what it does |
|---|---|
| `fetch_openalex.py` | The OpenAlex snapshot is 744 GB of Parquet on S3, mostly abstracts and affiliations. This range-reads only the columns the map needs (titles, dates, topics, authors, venues, reading links, reference lists), so other fields can be mapped later without downloading again. Resumable. |
| `corpus.py` | Picks the papers: everything whose primary topic is in the field, plus papers from other fields that it leans on heavily (for CS: convex optimization, the EM algorithm, information theory). Merges duplicate records (preprint and published version, editions of a book, and reviews of a book that carry the book's citations), recounts citations from the reference lists (ignoring OpenAlex's 22M "expansion pack" repository records, which its own counts ignore too), re-dates later editions, drops records that are really a proceedings volume. |
| `repair.py` | The snapshot has some famous papers filed under the wrong title. The live API has them right and knows which records were merged, so this checks the most cited papers against it. Free API budget is ~100k papers per day; the script is resumable. |
| `layout.py` | y = date. x = position in "idea space": areas are ordered so that areas citing each other are neighbours, papers slide toward what they cite and are cited by, and each year is stretched to fill the width so a stream's width is that area's share of the year. |
| `bake.py` | Writes a quadtree of map tiles (each paper in exactly one tile; a tile holds the most cited papers of its square that no coarser tile holds), the citation graph as flat CSR files, per-paper citation histories, and a SQLite database with full-text search. |
| `links.py` | Called by `bake.py` when the link mirror is complete. Uses OpenAlex work ids and checks the DOI against any corrections. Prefers open PDFs, arXiv copies and open landing pages. For other works it keeps a source link when available and uses the existing DOI. Only paper details fetch a location. |
| `refresh_copies.py` | Optional bulk cross-check against public archives and the rest of the OpenAlex mirror. Run after selecting the papers and before baking or updating links. |
| `lenses.py` | The other arrangements. A paper's place in each is a formula over numbers the app already has (citations, recent share, half-life, year), so only a tile pyramid per arrangement is written (~1 GB each for the CS map). In the two sorted by citations a tile takes the rightmost papers of its square first, and the app draws each row only as far left as its tiles are complete, so the edge of the cloud is always "everything at least this cited" and moves left as you zoom in. |

`pipeline/areas.py` holds the hand-made mapping from OpenAlex's ~300 CS topics
to the 18 areas (and 8 colour groups) drawn on the map. Three small modules
are used by the stages above and can also be run alone to bring an older build
up to date without baking it again: `names.py` (the legend names of the
automatically cut groups, two or three words each), `timetop.py` (the most
cited paper of each slice of the time axis, for sizing dots to the years in
view) and `tileindex.py` (the tile index, with the number of papers under
every tile).

## How it stays fast

- **Level of detail is baked in.** Paper ids are citation ranks, so "the most
  cited papers here" is always a prefix: of a tile, of a neighbour list, of a
  search result. The client draws tile levels 0..L for the current zoom: about
  2,500 dots on the opening view and up to some 12,000 at the deepest zoom,
  however many million papers are underneath (`TILE_PX` in
  `web/src/map/view.ts` sets the density).
- **Tiles are static files** (gzip, ~20 KB each) with positions, citation counts
  and titles inside, so hovering needs no server round trip.
- **WebGL2 instancing** for dots and curved links; tiles carry 32-bit world
  positions, which the client turns into small offsets from the tile's corner,
  and the corner itself is placed in doubles on the CPU, so deep zoom does
  not jitter.
- **Tide streams** use a separate WebGL2 layer. The mesh in
  `web/src/map/streams.ts` follows the annual research areas. Shaders in
  `web/src/map/streams.glsl` paint within those boundaries. Tide measures
  distance along each channel's centreline so the current follows its bends.
  At rest the water redraws at up to 30 frames per second independently of the
  papers and labels. Hover ripples share the paper bounce's animation clock.
- **Search** is SQLite FTS5 where rowid = citation rank, so results come back
  already ordered by citations without sorting.

Measured on the full map (M3 laptop, 1600x1000 at 2x): 60 fps while zooming and
panning with 2.5k-12k dots and 6k-31k links on screen, about 1 ms of script per
frame; search answers in 2-30 ms, paper details in ~5 ms. `bun tools/perf.mjs`
repeats the frame measurement.

## Hosting it

Everything a browser needs is static or cheap to serve:

- `web/dist` (about 65 KB of script, gzipped) and each map's `serve/tiles` directory
  and `tileindex.bin` (and the same under `serve/lens/<name>/`) are plain files; tiles are stored gzip-compressed and
  must be sent with `Content-Encoding: gzip`. They can sit on any CDN.
- The API (`/api/...`) needs the Bun server with the rest of `serve/`, including
  `links.sqlite` for reading links. The computer science map takes about 14 GB
  of disk and 0.5 GB of memory. All five `serve/` folders take about 31 GB
  together. Maps load on first use.

Only the build machine needs the raw mirror and intermediate files. On the
host, put each `serve/` folder in `data/build/<name>/` and run `./start.sh`
behind a TLS proxy. The server reads the maps without modifying them.

## Checks

For browser tests, run `(cd tools && bun install && bunx playwright install chromium webkit)`
once and leave the app running in another terminal.

```sh
.venv/bin/python pipeline/check.py --name cs   # a build's files agree with each other (counts, graph, tiles, search)
.venv/bin/python pipeline/test_setup.py         # offline setup, interrupted downloads and map selection
.venv/bin/python pipeline/test_links.py         # offline import, matching, URL checks and backfill
bun test tools/paperLinks.test.ts              # link order, fallbacks and DOI encoding
bun test tools/installMaps.test.ts             # offline download integrity and retry checks
bun tools/smoke.mjs                            # every map: draw, search, select, lineage, Discover, colour modes, time ranges, arrangements
BROWSER=webkit bun tools/smoke.mjs             # the same in Safari's engine
bun tools/styles.mjs                           # style menu, motion, hover, shared views, filters and phone layout
bun tools/navigation.mjs                       # Tide, colour and position, toolbar slides, box zoom and pan
bun test tools/view.test.ts                    # camera limits, region fitting, shared colours and filters
bun tools/perf.mjs                             # frame times while zooming and panning
bun tools/shot.mjs out.png --wheel 800,400,-900 --snap zoomed.png   # screenshots, scripted
FFMPEG=/path/to/ffmpeg bun tools/record.mjs tools/clips.mjs out/   # screen recordings (MP4), one per clip in clips.mjs
```

## Layout of the repo

```
setup.sh    install finished maps or build and check them from OpenAlex
pipeline/   Python: download, corpus, layout, bake, lenses
server/     Bun: static tiles + JSON API (search, paper details, neighbours)
web/        Vite + Preact + WebGL2 front end
tools/      headless-browser helpers: smoke.mjs (end-to-end test), perf.mjs (frame times), shot.mjs (screenshots), record.mjs + clips.mjs (screen recordings)
data/raw    column-projected OpenAlex mirror (generated)
data/build  built maps, one directory per corpus (generated)
```

## Data

The finished maps use the OpenAlex snapshot of 2026-10-14 (CC0). Public builds
use the snapshot in the OpenAlex manifest at first download. No paper full
texts or abstracts are stored.

The [finished release](https://github.com/bddicken/papers/releases/tag/maps-2026-10-14-v1)
has 28,271,071 map entries. Of those, 9,284,471 have a known open copy,
18,986,100 more have a DOI or source page, and 500 have only search and
metadata links. A paper can appear on more than one map. These counts
describe the links in the index. External sites can change or restrict access.

To package a future version after checking all five maps, run
`python3 pipeline/package_maps.py <new-tag> data/releases/<new-tag>` with
`zstd` installed. This only writes files locally. Each archive includes the
files the server reads under `serve/`. Copy the generated `maps.json` into
`tools/` for the corresponding checkout. The release with that tag
needs the matching `maps.json` and all the `.tar.zst.part-*` files.

Reading links use [OpenAlex locations](https://help.openalex.org/data/locations/).
The importer looks for PDFs marked open, including copies outside the preferred
location. It also recognizes arXiv identifiers, ACM article DOIs
([ACM's open-access policy](https://libraries.acm.org/binaries/content/assets/libraries/acmo/tbi-an-acm-digital-library-flyer-a4-mar25.pdf)),
[ACL Anthology identifiers](https://aclanthology.org/faq/), RFC numbers and
open proceedings PDFs such as [CEUR-WS](https://ceur-ws.org/). It translates
old CNKI, [CQVIP](https://www.wikidata.org/wiki/Property:P8925) and NASA report
addresses using their article identifiers. A few landmark papers have checked
copies in `overrides.py`. A PDF without evidence of free access gets a
**Source page** label.

The optional archive lookup uses the [PubMed Central identifier list](https://pmc.ncbi.nlm.nih.gov/tools/ftp/)
and an [arXiv metadata snapshot](https://huggingface.co/datasets/librarian-bots/arxiv-metadata-snapshot).
It accepts only an unambiguous DOI or PubMed ID match to a live PMC article,
or a DOI match to an arXiv record with a matching title. Embargoed articles
are excluded.

With the build files present, the index can also use arXiv records merged in
`work.duckdb` and open copies of the same work indexed separately in
`papers.parquet`. Separate records must have the same title and complete
author list. An arXiv match needs a title of at least 20 characters and years
within two years of each other. Other matches need at least 30 characters,
the same year and at least one record without a DOI. Ambiguous matches are
skipped. A map with only `serve/` can still be upgraded from the snapshot.

External links can change or lead to a catalog entry. Some publishers require
a subscription. The app makes no requests to those sites until someone
follows a link.

## Known limitations

- **The snapshot has errors, and only the top of the map has been checked.**
  About 5% of the 190,000 most cited CS papers had a truncated or plainly wrong
  title in the snapshot (a few dozen famous ones carried another paper's
  title). Those are corrected from the live API by `repair.py`; papers further
  down the ranking are as OpenAlex published them. Re-running `repair.py` on
  later days extends the verified range by ~100,000 papers a day (or 1M a day
  with a free API key in `OPENALEX_API_KEY`). On the other maps only the 900 most
  cited papers of each have been through `repair.py`.
- **Textbooks are the messiest records.** OpenAlex often files a book's
  citations under a review of the book (with the reviewer as author) or under
  an entry with no author. `corpus.py` folds those into the book when it can
  find it, and `overrides.py` names the authors of about two hundred famous
  ones by hand; further down the ranking you will still meet a classic
  textbook under a reviewer's name or with no author.
- **Citation counts are OpenAlex's**, recounted from its reference lists. They
  run lower than Google Scholar's, and the last year (2026) is partial.
- **Dates inside a year are approximate.** Many records only carry a year, and
  others pile up on a few days, so a paper's height within its year is its
  order of publication, not its date. Later editions are moved back to when
  their citations begin, which is a heuristic.
- **Areas follow OpenAlex's topic classifier**, which files some papers oddly.
  For computer science the topics are regrouped by hand (`areas.py`); the
  other maps use OpenAlex's own subfields, whose boundaries can be surprising
  (particle accelerators sit under aerospace engineering).
- **"Fast burns" needs two guards to mean anything.** A textbook's citations
  stop when its next edition appears, and a reprint filed under a later date
  starts at full speed; both look like a flash. Books are left out of that
  list, and so is anything with more than 12% of its citations in or before
  its own publication year.
- A map is only as wide as one field. Citations to and from other fields count
  toward a paper's total and its history, but only links inside the map are
  drawn.
