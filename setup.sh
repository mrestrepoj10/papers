#!/bin/sh
# Install finished maps or build from OpenAlex. Run ./start.sh afterwards.
set -eu
cd "$(dirname "$0")"

usage() {
  cat <<'EOF'
Usage: ./setup.sh --prebuilt [cs|aero|civil|biomed|ee]
       ./setup.sh [construction|cs|aero|civil|biomed|ee|--all|--download-only]

--prebuilt installs all five finished maps (18.15 GB download, 40 GB free)
or one named map. Use Bun and tar. No GitHub login is needed. The
construction map has no finished download yet, so build it.

Otherwise build construction by default, one named map, or the original five.
--download-only prepares the shared OpenAlex mirror without building a map.

The public build needs Python 3.9+ with venv and pip. Allow several hours
and 100 GB free for one map or 130 GB for all five. Rerun to resume.
Set WORKERS to limit parallel downloads and MEMORY to adjust DuckDB's budget.
EOF
}

prebuilt=false
if [ "${1-}" = --prebuilt ]; then
  prebuilt=true
  shift
  if [ "$#" -eq 0 ]; then set -- --all; fi
fi
if [ "$#" -gt 1 ]; then usage >&2; exit 2; fi
case "${1-construction}" in
  -h|--help) usage; exit 0 ;;
  --download-only)
    if $prebuilt; then usage >&2; exit 2; fi
    maps="" ;;
  --all) maps="cs ee biomed civil aero" ;; # largest first to limit peak disk usage during install
  construction)
    if $prebuilt; then echo "The construction map has no finished download yet. Run ./setup.sh construction to build it." >&2; exit 2; fi
    maps=construction ;;
  cs|aero|civil|biomed|ee) maps="$1" ;;
  *) usage >&2; exit 2 ;;
esac

# A stopped build can already have a usable field view but no lenses yet.
map_ready() {
  [ ! -e "$1/.setup-in-progress" ] || return 1
  for part in meta.json papers.sqlite bands.json tileindex.bin tiles/0/0_0.bin \
              x.f64 y.f64 cites.u32 year.u16 area.u8 lvl.u8 half.u8 recent.u8 \
              refs.idx cites.idx hist.idx; do
    [ -s "$1/serve/$part" ] || return 1
  done
  for part in refs.dat cites.dat hist.yr hist.n; do
    [ -f "$1/serve/$part" ] || return 1
  done
  for lens in cites now life; do
    for part in lvl.u8 tileindex.bin tiles/0/0_0.bin; do
      [ -s "$1/serve/lens/$lens/$part" ] || return 1
    done
  done
}

# Existing maps can be used offline, even if the raw mirror has been removed.
pending=""
for name in $maps; do
  if map_ready "data/build/$name"; then
    echo "$name is already built. Skipping."
  else
    pending="$pending $name"
  fi
done

if $prebuilt && [ -n "$pending" ]; then
  if ! command -v bun >/dev/null 2>&1; then
    echo "Install Bun from https://bun.sh/ to download the finished maps." >&2
    exit 1
  fi
  bun tools/installMaps.ts $pending
  pending=""
fi

py=.venv/bin/python
if [ -n "$pending" ] || [ -z "$maps" ]; then
  echo "Preparing OpenAlex data in data/raw (about 60 GB for the shared mirror)."
  echo "The first download can take hours. If interrupted, rerun the same command."
  if [ ! -x "$py" ]; then
    if ! command -v "${PYTHON:-python3}" >/dev/null 2>&1; then
      echo "Install Python 3.9+ with venv and pip, or set PYTHON to your Python executable." >&2
      exit 1
    fi
    "${PYTHON:-python3}" -m venv .venv
  fi
  "$py" -c 'import sys, sqlite3
if sys.version_info < (3, 9):
    sys.exit("Use Python 3.9 or newer with venv and SQLite FTS5.")
try:
    sqlite3.connect(":memory:").execute("create virtual table test using fts5(title)")
except sqlite3.OperationalError:
    sys.exit("Python needs SQLite FTS5 to build the search index.")'
  "$py" -m pip --version >/dev/null 2>&1 || "$py" -m ensurepip
  "$py" -m pip install --disable-pip-version-check --only-binary=:all: -r pipeline/requirements.txt
  "$py" -u pipeline/fetch_openalex.py --workers "${WORKERS:-8}"
fi

for name in $pending; do
  echo "Building $name in data/build/$name"
  mkdir -p "data/build/$name"
  touch "data/build/$name/.setup-in-progress"
  pipeline/build.sh "$name"
  "$py" -u pipeline/check.py --name "$name" --tiles 128
  rm "data/build/$name/.setup-in-progress"
done
if [ -n "$maps" ]; then
  echo "Data ready. Run ./start.sh with Bun installed, then open http://localhost:4600"
else
  echo "OpenAlex mirror ready. Run ./setup.sh to build the construction map."
fi
