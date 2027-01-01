# Papers for civil engineering construction

A fork of [bddicken/papers](https://github.com/bddicken/papers) that adds a map of civil engineering construction and opens on it. The app, the pipeline and the other maps are Ben Dicken's work.

The map has five main streams: projects and safety; BIM, AI and offsite; concrete and materials; roads and bridges; and ground, tunnels and dams. Zoom in, or show one of them alone, to see the 21 streams they are made of. Construction is spread across OpenAlex's categories, so papers are picked by topic, by journal and by phrases in the title. Five streams have no OpenAlex topic at all and are found by title: capital projects in every sector that builds, lean and production planning, automated code checking, reality capture, and offsite construction. The choices are in [pipeline/construction.py](pipeline/construction.py), ready to edit.

There is no finished download of this map yet. Build it from the public OpenAlex data, with Python 3.9+, [Bun](https://bun.sh/) and about 100 GB free.

```sh
./setup.sh      # several hours the first time, then rerun to resume
./start.sh      # http://localhost:4600
```

To look at it first, make a preview from about fifteen thousand of the most cited papers. It takes a few minutes and needs no account. OpenAlex gives each network address a small free allowance a day; if it runs out, run the same command the next day and it goes on from there. Citations are counted only between the papers in the preview, so they are far below the real counts.

```sh
python3 -m venv .venv && .venv/bin/python -m pip install -r pipeline/requirements.txt
.venv/bin/python pipeline/preview.py
PAPERS_BUILD=data/preview/data/build ./start.sh
```

The rest of this page is the original README.

# Papers

Explore 13.6 million computer science papers and 115 million citation links from [OpenAlex](https://openalex.org/). Each stream follows a research area. Newer papers appear higher up, and larger dots have more citations.

![Atlas view of computer science papers grouped by research area, with lines connecting papers to the work they cite](docs/atlas.png)

*Choose **Atlas** in the top-right style menu for this view. Press `[` or `]` to switch between Atlas and Tide.*

Search for a paper and click its dot to see what it cites and who cited it. **Read paper** opens a free copy when one is known. Otherwise, follow the publication or source link, or look for a copy on Scholar. Drag across empty space to zoom in. Press `0` to return to the full map.

## Get the full dataset

The [data release](https://github.com/bddicken/papers/releases/tag/maps-2026-10-14-v1)
contains **all five maps** with 28,271,071 entries across computer science,
aerospace, civil, biomedical and electrical engineering. It includes corrected
paper records, reading links, citation graphs and search indexes. Full texts
stay on the publishers' and repositories' sites.

The maps are an **18.15 GB download** separate from the code. Allow **40 GB
free** for installation. You need [Bun](https://bun.sh/) and `tar` on macOS
or Linux. No login or API key is required.

On a new system, clone the repository first.

```sh
git clone https://github.com/bddicken/papers.git
cd papers
```

From the repository root, install all five maps and start the app.

```sh
./setup.sh --prebuilt
./start.sh
```

Open [localhost:4600](http://localhost:4600). On later visits, just run `./start.sh`.
If interrupted, rerun `./setup.sh --prebuilt` to reuse verified downloads and
installed maps. For computer science alone, use `./setup.sh --prebuilt cs`
(8.52 GB download, 25 GB free). If the release is unavailable, you can
[build all five maps from OpenAlex](#build-from-public-openalex).

## Build from public OpenAlex

The [setup script](setup.sh) can also read the public
[OpenAlex file list](https://openalex.s3.amazonaws.com/data/parquet/works/manifest.json)
and download the columns needed to build the maps yourself. This takes several
hours and requires Python 3.9+ with `venv`. Choose one command.

```sh
./setup.sh --all            # build all five maps, allow 130 GB free
./setup.sh cs               # build just computer science, allow 100 GB free
./setup.sh --download-only  # only the shared source data, about 60 GB on disk
```

After building a map, run `./start.sh`. Counts and links
can differ from the corrected release. See the guide for
[individual downloads](docs/guide.md#install-the-finished-maps),
[custom builds](docs/guide.md#rebuild-the-data) and
[reading links](docs/guide.md#add-reading-links-to-existing-maps).
