"""Offline first-run and resume checks. Run .venv/bin/python pipeline/test_setup.py."""
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

import corpus
import fetch_openalex as fetch

DATE = "2026-10-14"
TOPIC = "topics/updated_date=2026-10-05/part_0000.parquet"


def manifest(entity, files, date=DATE):
    return json.dumps({"entity": entity, "date": date, "files": [
        {"url": "s3://openalex/data/parquet/" + name, "meta": {"content_length": length, "record_count": 1}}
        for name, length in files
    ]}).encode()


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Reader's papers"
        self.root.mkdir()
        self.raw = self.root / "data" / "raw"
        raw = patch.object(fetch, "RAW", self.raw)
        raw.start()
        self.addCleanup(raw.stop)
        self.works = manifest("works", [("works/z", 100), ("works/a", 200)])
        self.part = b"PAR1topic payloadPAR1"
        self.topics = manifest("topics", [(TOPIC, len(self.part))])

    def test_fresh_mirror_and_offline_rerun(self):
        data = {"works/manifest.json": self.works, "topics/manifest.json": self.topics, TOPIC: self.part}
        with patch("urllib.request.urlopen", side_effect=lambda url, **kw: io.BytesIO(data[url.removeprefix(fetch.BASE_URL)])) as get:
            date, jobs = fetch.load_manifest()
            self.assertEqual(jobs, [(0, "openalex/data/parquet/works/z", 100, 1),
                                    (1, "openalex/data/parquet/works/a", 200, 1)])
            fetch.fetch_topics(date)
            self.assertEqual((self.raw / "taxonomy/topics/2026-10-05_part_0000.parquet").read_bytes(), self.part)
            self.assertEqual(fetch.load_manifest(), (date, jobs))
            fetch.fetch_topics(date)
            self.assertEqual(get.call_count, 3)

    def test_interrupted_topics_and_snapshot_mismatch(self):
        folder = self.raw / "taxonomy"
        other = manifest("topics", [(TOPIC, len(self.part))], "2026-10-15")
        with patch("urllib.request.urlopen", side_effect=map(io.BytesIO, [other, self.topics, b"PAR1", self.part])) as get:
            with self.assertRaisesRegex(ValueError, "differ"):
                fetch.fetch_topics(DATE)
            self.assertFalse((folder / "topics.json").exists())
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                fetch.fetch_topics(DATE)
            self.assertEqual(list((folder / "topics").iterdir()), [])
            fetch.fetch_topics(DATE)
            self.assertEqual(get.call_count, 4)

    def test_no_renumbering_or_links_only_taxonomy_download(self):
        (self.raw / "links").mkdir(parents=True)
        for name in ("0000.parquet", "0001.parquet"):
            (self.raw / "links" / name).write_bytes(b"cached")
        with patch("urllib.request.urlopen") as get:
            with self.assertRaisesRegex(ValueError, "original manifest"):
                fetch.load_manifest()
            (self.raw / "manifest.json").write_bytes(self.works)
            with patch.object(sys, "argv", ["fetch_openalex.py", "--links-only"]):
                fetch.main()
            self.assertFalse((self.raw / "taxonomy").exists())
            get.assert_not_called()

    def test_resume_one_missing_component(self):
        for name in ("works", "refs", "links"):
            (self.raw / name).mkdir(parents=True)
        for name in ("works", "refs"):
            (self.raw / name / "0000.parquet").write_bytes(b"cached")
        source = pa.BufferOutputStream()
        pq.write_table(pa.table({"id": [1, 2]}), source, row_group_size=1)
        data = source.getvalue()
        job = (0, "openalex/data/parquet/works/file", len(data), 2, False, self.root)
        with patch("pyarrow.fs.S3FileSystem") as s3, patch.object(fetch, "transform_links", side_effect=lambda t: t):
            remote = s3.return_value.open_input_file
            remote.side_effect = lambda key: pa.BufferReader(data)
            with self.assertRaisesRegex(ValueError, "saved manifest"):
                fetch.fetch_one((*job[:2], len(data) + 1, *job[3:]))
            self.assertEqual(list(fetch.missing(0, False)), ["links"])
            self.assertEqual(fetch.fetch_one(job)[-1], "ok")
            self.assertEqual(fetch.fetch_one(job)[-1], "skip")
            self.assertEqual(remote.call_count, 2)
        self.assertEqual(pq.read_table(self.raw / "links/0000.parquet")["id"].to_pylist(), [1, 2])
        for name in ("works", "refs"):
            self.assertEqual((self.raw / name / "0000.parquet").read_bytes(), b"cached")

    def test_partial_downloads_are_excluded_from_citations(self):
        for folder, rows in [("works", [9, 2, 5]), ("refs", [1, 2, 5, 9, 10])]:
            path = self.raw / folder
            path.mkdir(parents=True)
            pq.write_table(pa.table({"id": rows}), path / "0000.parquet", row_group_size=2)
            (path / "0001.tmp123").write_bytes(b"unfinished")
        with patch.object(corpus, "RAW", self.raw), duckdb.connect() as db:
            corpus.expansion_citers(db)
            self.assertEqual(db.execute("select id from xpac order by id").fetchall(), [(1,), (10,)])

    def test_setup_commands(self):
        # Trace the real shell entry points without installing dependencies or using S3.
        (self.root / "pipeline").mkdir()
        for file in ["setup.sh", "pipeline/build.sh", "pipeline/build_more.sh"]:
            shutil.copy2(fetch.ROOT / file, self.root / file)
        py = self.root / ".venv/bin/python"
        py.parent.mkdir(parents=True)
        py.write_text("""#!/bin/sh
echo "$@"
case "$*" in
  *fetch_openalex.py*) exit "${FETCH_EXIT:-0}" ;;
  *check.py*) exit "${CHECK_EXIT:-0}" ;;
esac
""")
        py.chmod(0o755)
        bun = self.root / "bun"
        bun.write_text('#!/bin/sh\necho "$@"\n')
        bun.chmod(0o755)

        def run(*args, status=0, **env):
            env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "WORKERS": "3", **env}
            result = subprocess.run([self.root / "setup.sh", *args], cwd=self.root.parent,
                                    capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, status, result.stderr)
            return result.stdout

        self.assertIn("--all", run("--help"))
        self.assertNotIn("fetch_openalex", run("invalid", status=2))
        self.assertNotIn("installMaps", run("--prebuilt", "--download-only", status=2))
        self.assertIn("installMaps.ts aero", run("--prebuilt", "aero"))
        ready = run("--prebuilt")
        self.assertEqual(set(ready.splitlines()[0].split()[1:]), {"cs", "aero", "civil", "biomed", "ee"})
        self.assertNotIn("fetch_openalex", ready)
        self.assertNotIn("corpus.py", run("--download-only"))
        self.assertNotIn("corpus.py", run("--all", status=1, FETCH_EXIT="1"))
        self.assertNotIn("installMaps", run("--prebuilt", "construction", status=2))
        marker = self.root / "data/build/construction/.setup-in-progress"
        self.assertNotIn("Data ready", run(status=1, CHECK_EXIT="1"))
        self.assertTrue(marker.exists())
        default = run()
        self.assertIn("corpus.py --name construction", default)
        self.assertIn("--curated construction", default)
        self.assertFalse(marker.exists())
        self.assertIn("--subfield 2202", run("aero"))
        self.assertIn("corpus.py --name cs", run("cs"))
        all_maps = run("--all")
        self.assertEqual(all_maps.count("fetch_openalex.py --workers 3"), 1)
        for name in ("cs", "aero", "civil", "biomed", "ee"):
            for stage in ("corpus", "layout", "bake", "lenses", "check"):
                self.assertEqual(all_maps.count(f"{stage}.py --name {name}"), 1)


if __name__ == "__main__":
    unittest.main()
