// Papers map server: static map tiles + a small JSON API over the baked data.
//
//   bun server/index.ts                 serves every map under data/build/*/serve
//   PORT=4600 PAPERS_MAP=cs bun server/index.ts      (PAPERS_MAP picks the default map)
//
// Everything heavy was precomputed by pipeline/bake.py. Here the per-paper
// arrays are held in memory, neighbour lists are read straight out of the CSR
// files by offset, and text search is an FTS5 query.
//
// Routes:  /api/maps                         which maps exist
//          /m/<map>/api/... , /m/<map>/tiles/...   one map
//          /api/... , /tiles/...             the default map
//
// A map can be arranged in other ways than by field ("lenses", see
// pipeline/lenses.py). Each has its own tiles under /lens/<id>/tiles/..., and
// every API route that returns positions takes ?lens=<id>.
import { Database } from "bun:sqlite";
import { closeSync, existsSync, openSync, readdirSync, readFileSync, readSync, statSync } from "node:fs";
import { join, normalize, resolve } from "node:path";
import { lensX, type LensId } from "../web/src/map/lens";

const ROOT = resolve(import.meta.dir, "..");
const BUILD = process.env.PAPERS_BUILD ?? join(ROOT, "data/build");
const WEB = join(ROOT, "web/dist");
const PORT = Number(process.env.PORT ?? 4600);

/** Compressed-sparse-row file pair: `${name}.idx` (u32 offsets) + one or more data files. */
class Csr {
  idx: Uint32Array;
  fds: number[];
  constructor(dir: string, idx: ArrayBuffer, files: string[]) {
    this.idx = new Uint32Array(idx);
    this.fds = files.map((f) => openSync(join(dir, f), "r"));
  }
  count(i: number) {
    return this.idx[i + 1] - this.idx[i];
  }
  /** rows [offset, offset+limit) of entry i from data file k, as raw little-endian bytes */
  read(i: number, k: number, bytesPer: number, offset = 0, limit = Infinity): Buffer {
    const start = this.idx[i] + offset;
    const n = Math.max(0, Math.min(this.idx[i + 1] - start, limit));
    const out = Buffer.allocUnsafe(n * bytesPer);
    if (n) readSync(this.fds[k], out, 0, out.length, start * bytesPer);
    return out;
  }
  u32(i: number, offset = 0, limit = Infinity) {
    const b = this.read(i, 0, 4, offset, limit);
    return new Uint32Array(b.buffer, b.byteOffset, b.length / 4);
  }
}
const norm = (s: string) =>
  s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();


const LISTS: Record<string, { title: string; blurb: string }> = {
  top: { title: "Most cited", blurb: "The landmarks: papers with the most citations of all time." },
  hot: { title: "Hot right now", blurb: "Most citations received in the last three years." },
  enduring: { title: "Slow burns", blurb: "Took 15 years or more to collect half of their citations, and kept going." },
  classic: { title: "Classics still in use", blurb: "At least 25 years old, with a quarter or more of all citations arriving in the last three years." },
  flash: { title: "Fast burns", blurb: "Collected half of their citations within three years, then faded." },
};

const MAX_POINTS = 1500; // neighbours returned with coordinates, for drawing links
const LIST = 30; // neighbours returned with titles, for the side panel

/** One baked map: its arrays, graph files and database, and the queries over them. */
async function openCorpus(name: string, DATA: string) {
  const t0 = performance.now();
  const buf = async (f: string) => await Bun.file(join(DATA, f)).arrayBuffer();
  const X = new Float64Array(await buf("x.f64"));
  const Y = new Float64Array(await buf("y.f64"));
  const CITES = new Uint32Array(await buf("cites.u32"));
  const YEAR = new Uint16Array(await buf("year.u16"));
  const AREA = new Uint8Array(await buf("area.u8"));
  const HALF = new Uint8Array(await buf("half.u8"));
  const RECENT = new Uint8Array(await buf("recent.u8"));
  const N = X.length;
  const meta = await Bun.file(join(DATA, "meta.json")).json();
  // other arrangements: x is computed, the tile level of each paper is stored
  const lenses = new Map<string, { max: number; lvl: Uint8Array; tileIndex: ArrayBuffer }>();
  for (const [id, cfg] of Object.entries((meta.lenses ?? {}) as Record<string, { max: number }>)) {
    const dir = join(DATA, "lens", id);
    if (!existsSync(join(dir, "lvl.u8")) || !existsSync(join(dir, "tileindex.bin"))) {
      delete meta.lenses[id];
      continue;
    }
    lenses.set(id, { max: cfg.max, lvl: new Uint8Array(await buf(`lens/${id}/lvl.u8`)), tileIndex: await buf(`lens/${id}/tileindex.bin`) });
  }
  /** Where a paper is in a lens: its x and its tile level (y never changes). */
  const place = (lens: string | null) => {
    const l = lens ? lenses.get(lens) : undefined;
    if (!l) return null;
    return {
      x: (p: number) => lensX(lens as LensId, l.max, meta.lastYear + 1, { pid: p, cites: CITES[p], half: HALF[p], recent: RECENT[p], year: YEAR[p] }),
      lvl: (p: number) => l.lvl[p],
    };
  };
  const refs = new Csr(DATA, await buf("refs.idx"), ["refs.dat"]);
    const cited = new Csr(DATA, await buf("cites.idx"), ["cites.dat"]);
    const hist = new Csr(DATA, await buf("hist.idx"), ["hist.yr", "hist.n"]);

  const db = new Database(join(DATA, "papers.sqlite"), { readonly: true });
  db.run("pragma cache_size=-200000; pragma mmap_size=4000000000;");
  // links.py can add or atomically replace this optional file independently
  // of a bake. Only a selected paper needs it, so check it on detail requests.
  const linkFile = join(DATA, "links.sqlite");
  let linkInode: number | undefined;
  let links: Database | null = null;
  function readingLocation(oa: number) {
    try {
      const inode = statSync(linkFile, { throwIfNoEntry: false })?.ino;
      if (inode !== linkInode) {
        links?.close();
        links = null;
        linkInode = inode;
        if (inode !== undefined) links = new Database(linkFile, { readonly: true });
      }
      return links?.query("select url, is_open from links where oa = ?").get(oa) ?? null;
    } catch (err) {
      // Even if the file changed mid-request, DOI and search must still work.
      console.warn(`map "${name}": reading links unavailable`, err);
      links?.close();
      links = null;
      return null;
    }
  }
  const qPaper = db.query(
    `select p.pid, p.oa, p.doi, p.title, p.authors, p.n_authors, p.venue, p.year, p.date, p.type,
            p.topic, t.name as topic_name, p.area, p.cites, p.n_refs, p.fwci, p.year_listed, p.adopted, p.x, p.y, p.lvl,
            p.half, p.recent, p.peak
     from papers p left join topics t on t.topic = p.topic where p.pid = ?`,
  );
  const qFts = db.query("select rowid from fts where fts match ? limit ?");
  const qByDoi = db.query("select pid from papers where doi = ? limit 5");
  const qByOa = db.query("select pid from papers where oa = ? limit 1");

  const BRIEF = "pid, title, authors, n_authors, venue, year, cites, area, x, y, lvl";
  function briefs(pids: ArrayLike<number>, lens: string | null = null) {
    if (!pids.length) return [];
    const list = Array.from(pids, (p) => Number(p) | 0);
    const rows = db.query(`select ${BRIEF} from papers where pid in (${list.join(",")})`).all() as any[];
    const by = new Map(rows.map((r) => [r.pid, r]));
    const at = place(lens);
    return list.map((p) => by.get(p)).filter(Boolean).map((r) => {
      if (at) {
        r.x = at.x(r.pid);
        r.lvl = at.lvl(r.pid);
      }
      return shorten(r);
    });
  }
  function shorten(r: any) {
    r.half = HALF[r.pid];
    r.recent = RECENT[r.pid];
    const names = r.authors ? String(r.authors).split("; ") : [];
    r.byline = names.slice(0, 3).join(", ") + (r.n_authors > 3 ? ` +${r.n_authors - 3}` : "");
    delete r.authors;
    return r;
  }

  // ---- search -----------------------------------------------------------------
  function search(raw: string, limit: number, lens: string | null = null) {
    const q = raw.trim();
    if (!q) return [];
    // direct identifiers
    const doi = q.match(/\b(10\.\d{4,9}\/\S+)/i);
    if (doi) {
      const hit = qByDoi.all(doi[1].toLowerCase()) as any[];
      if (hit.length) return briefs(hit.map((h) => h.pid), lens);
    }
    const oa = q.match(/^(?:https?:\/\/openalex\.org\/)?W(\d+)$/i);
    if (oa) {
      const hit = qByOa.get(Number(oa[1])) as any;
      if (hit) return briefs([hit.pid], lens);
    }
    const words = norm(q).split(" ").filter(Boolean).slice(0, 12);
    if (!words.length) return [];
    const open = !/\s$/.test(raw); // still typing the last word
    const terms = words.map((w, i) => (i === words.length - 1 && open && w.length >= 2 ? `"${w}"*` : `"${w}"`));
    // rowid == citation rank, and FTS5 returns matches in rowid order, so the
    // first rows back are already the most cited matches: no sort needed.
    let ids = (qFts.all(terms.join(" "), 60) as any[]).map((r) => r.rowid);
    if (!ids.length && words.length > 2) {
      // forgive one stray word
      for (let skip = words.length - 1; skip >= 0 && !ids.length; skip--) {
        ids = (qFts.all(terms.filter((_, i) => i !== skip).join(" "), 30) as any[]).map((r) => r.rowid);
      }
    }
    const rows = briefs(ids, lens);
    const nq = words.join(" ");
    const score = (r: any, i: number) => {
      const t = norm(r.title);
      let s = -i * 0.5; // citation order
      if (t === nq) s += 1000;
      else if (t.startsWith(nq)) s += 30;
      else if (t.includes(nq)) s += 12;
      return s;
    };
    return rows
      .map((r, i) => [score(r, i), r] as const)
      .sort((a, b) => b[0] - a[0])
      .slice(0, limit)
      .map((x) => x[1]);
  }

  // ---- paper detail -----------------------------------------------------------

  function points(pids: Uint32Array, lens: string | null = null) {
    const at = place(lens);
    const n = pids.length;
    const o = { pid: new Array(n), x: new Array(n), y: new Array(n), c: new Array(n), a: new Array(n), h: new Array(n), r: new Array(n), t: new Array(n) };
    for (let i = 0; i < n; i++) {
      const p = pids[i];
      o.pid[i] = p;
      o.x[i] = at ? at.x(p) : X[p];
      o.y[i] = Y[p];
      o.c[i] = CITES[p];
      o.a[i] = AREA[p];
      o.h[i] = HALF[p];
      o.r[i] = RECENT[p];
      o.t[i] = YEAR[p];
    }
    return o;
  }

  function paper(pid: number, lens: string | null = null) {
    const p = qPaper.get(pid) as any;
    if (!p) return null;
    p.location = readingLocation(p.oa);
    const at = place(lens);
    if (at) {
      p.x = at.x(pid);
      p.lvl = at.lvl(pid);
    }
    p.authors = p.authors ? String(p.authors).split("; ") : [];
    const yr = hist.read(pid, 0, 2);
    const hn = hist.read(pid, 1, 4);
    const years = new Uint16Array(yr.buffer, yr.byteOffset, yr.length / 2);
    const counts = new Uint32Array(hn.buffer, hn.byteOffset, hn.length / 4);
    const r = refs.u32(pid, 0, MAX_POINTS);
    const c = cited.u32(pid, 0, MAX_POINTS);
    return {
      paper: p,
      hist: { year: Array.from(years), n: Array.from(counts) },
      refs: { total: refs.count(pid), points: points(r, lens), items: briefs(r.subarray(0, LIST), lens) },
      cited: { total: cited.count(pid), points: points(c, lens), items: briefs(c.subarray(0, LIST), lens) },
    };
  }

  // ---- lineage ------------------------------------------------------------------
  // Where a paper comes from and where it led: follow each paper's most cited
  // references back in time, and its most cited citing papers forward.
  function lineage(pid: number, lens: string | null = null) {
    const seen = new Set<number>([pid]);
    const edges: [number, number][] = []; // [citing, cited]
    const walk = (csr: Csr, depth: number, older: boolean) => {
      let frontier = [pid];
      for (let d = 0; d < depth && frontier.length; d++) {
        const fan = d === 0 ? 4 : 2;
        const next: number[] = [];
        for (const p of frontier) {
          let taken = 0;
          for (const q of csr.u32(p, 0, 16)) {
            if (taken >= fan) break;
            if (older ? YEAR[q] > YEAR[p] : YEAR[q] < YEAR[p]) continue; // keep time flowing one way
            if (q === pid) continue;
            edges.push(older ? [p, q] : [q, p]);
            taken++;
            if (!seen.has(q)) {
              seen.add(q);
              next.push(q);
            }
          }
        }
        frontier = next;
      }
    };
    walk(refs, 4, true);
    walk(cited, 3, false);
    seen.delete(pid);
    const ids = Uint32Array.from([...seen].sort((a, b) => a - b));
    return { points: points(ids, lens), items: briefs(ids, lens), edges };
  }

  // ---- curated lists ----------------------------------------------------------
  // "Which papers matter here?" answered a few different ways. Each is one pass
  // over in-memory arrays in citation order, so the first matches are the answer.
  // Books and reference works among the well cited, for the lists where an
  // edition effect would be mistaken for a pattern (a textbook's citations stop
  // when its next edition appears, which looks exactly like a "fast burn").
  let wellCited = 0;
  while (wellCited < N && CITES[wellCited] >= 300) wellCited++;
  const BOOKISH = new Set<number>(
    (db.query("select pid from papers where pid < ? and type in ('book', 'book-chapter', 'book-review', 'monograph', 'other', 'reference-entry', 'dataset', 'report', 'dissertation')").all(wellCited) as any[]).map((r) => r.pid),
  );
  /** Share of a paper's citations dated in or before its own publication year. A real
   *  paper starts near zero; a reprint filed under a later date starts at full speed. */
  const headStart = (pid: number) => {
    const yr = hist.read(pid, 0, 2);
    const hn = hist.read(pid, 1, 4);
    const years = new Uint16Array(yr.buffer, yr.byteOffset, yr.length / 2);
    const counts = new Uint32Array(hn.buffer, hn.byteOffset, hn.length / 4);
    let early = 0;
    let all = 0;
    for (let i = 0; i < years.length; i++) {
      all += counts[i];
      if (years[i] <= YEAR[pid]) early += counts[i];
    }
    return all ? early / all : 0;
  };
  const AREA_GROUP = new Uint8Array(256);
  for (const a of meta.areas) AREA_GROUP[a.id] = a.group;
  const listCache = new Map<string, number[]>();

  function list(kind: string, group: number | null, from: number, to: number, limit: number) {
    const key = `${kind}|${group}|${from}|${to}|${limit}`;
    let pids = listCache.get(key);
    if (!pids) {
      const last = meta.lastYear as number;
      const ok = (p: number) => (group === null || AREA_GROUP[AREA[p]] === group) && YEAR[p] >= from && YEAR[p] <= to;
      pids = [];
      if (kind === "hot") {
        // needs a real sort: score = citations in the last three years
        const cand: [number, number][] = [];
        for (let p = 0; p < N && CITES[p] >= 150; p++) if (ok(p)) cand.push([(CITES[p] * RECENT[p]) / 255, p]);
        cand.sort((a, b) => b[0] - a[0]);
        pids = cand.slice(0, limit).map((c) => c[1]);
      } else {
        const test: Record<string, (p: number) => boolean> = {
          top: () => true,
          enduring: (p) => HALF[p] >= 15 && HALF[p] !== 255,
          classic: (p) => last - YEAR[p] >= 25 && RECENT[p] >= 64,
          flash: (p) => HALF[p] <= 3 && last - YEAR[p] >= 12 && RECENT[p] <= 20 && CITES[p] >= 300 && !BOOKISH.has(p) && headStart(p) < 0.12,
        };
        const t = test[kind] ?? test.top;
        for (let p = 0; p < N && pids.length < limit && CITES[p] >= 20; p++) if (ok(p) && t(p)) pids.push(p);
      }
      if (listCache.size > 500) listCache.clear();
      listCache.set(key, pids);
    }
    return pids;
  }

  const bandsGz = Bun.gzipSync(new Uint8Array(await buf("bands.json")));
  const tileIndex = await buf("tileindex.bin");
  console.log(`map "${name}": ${N.toLocaleString()} papers, loaded in ${(performance.now() - t0).toFixed(0)} ms`);
  const close = () => {
    links?.close();
    db.close();
    for (const c of [refs, cited, hist]) for (const fd of c.fds) closeSync(fd);
  };
  return { name, DATA, N, X, Y, meta, refs, cited, hist, briefs, search, paper, lineage, list, bandsGz, tileIndex, lenses, place, points, close };
}
type Corpus = Awaited<ReturnType<typeof openCorpus>>;

// ---- which maps exist ---------------------------------------------------------
const available = new Map<string, { dir: string; label: string; short: string; papers: number }>();
function scan() {
  available.clear();
  for (const name of existsSync(BUILD) ? readdirSync(BUILD) : []) {
    const dir = join(BUILD, name, "serve");
    if (!existsSync(join(dir, "papers.sqlite")) || !existsSync(join(dir, "meta.json"))) continue;
    try {
      const m = JSON.parse(readFileSync(join(dir, "meta.json"), "utf8"));
      if (m.label && m.t0) available.set(name, { dir, label: m.label, short: m.short ?? m.label, papers: m.papers }); // skips builds in an older format
    } catch {}
  }
}
scan();
if (!available.size) {
  console.error(`No maps found under ${BUILD}.`);
  if (process.env.PAPERS_BUILD) console.error("Check PAPERS_BUILD or unset it to use data/build.");
  console.error("Run ./setup.sh --prebuilt for the finished maps or ./setup.sh to build the construction map from OpenAlex. See README.md for disk requirements.");
  process.exit(1);
}
const DEFAULT = process.env.PAPERS_MAP && available.has(process.env.PAPERS_MAP) ? process.env.PAPERS_MAP : ["construction", "cs"].find((m) => available.has(m)) ?? [...available.keys()][0];

// Maps are loaded on first use and kept. A map rebuilt on disk (bake.py swaps
// the whole serve directory in at once) is noticed by its meta.json changing
// and loaded afresh, so the arrays in memory never disagree with the tiles.
const open = new Map<string, { corpus: Promise<Corpus>; stamp: number; checked: number }>();
const stampOf = (dir: string) => {
  try {
    return statSync(join(dir, "meta.json")).mtimeMs;
  } catch {
    return 0;
  }
};
function corpus(name: string): Promise<Corpus> | null {
  let a = available.get(name);
  if (!a) {
    scan(); // perhaps it was built after the server started
    a = available.get(name);
    if (!a) return null;
  }
  const now = Date.now();
  let o = open.get(name);
  if (o && now - o.checked > 2000) {
    o.checked = now;
    const stamp = stampOf(a.dir);
    if (stamp && stamp !== o.stamp) {
      o.corpus.then((c) => setTimeout(() => c.close(), 30_000)).catch(() => {}); // let requests in flight finish
      scan();
      o = undefined;
    }
  }
  if (!o) {
    const dir = a.dir;
    const p = openCorpus(name, dir);
    p.catch(() => open.delete(name)); // a failed load (files half-written, say) is retried on the next request
    o = { corpus: p, stamp: stampOf(dir), checked: now };
    open.set(name, o);
  }
  return o.corpus;
}
await corpus(DEFAULT);

// ---- http -------------------------------------------------------------------
const gz = (req: Request) => (req.headers.get("accept-encoding") ?? "").includes("gzip");
function json(req: Request, data: unknown, cache = "public, max-age=300") {
  const body = JSON.stringify(data);
  const headers: Record<string, string> = { "content-type": "application/json; charset=utf-8", "cache-control": cache };
  if (body.length > 1400 && gz(req)) {
    headers["content-encoding"] = "gzip";
    return new Response(Bun.gzipSync(Buffer.from(body), { level: 4 }), { headers });
  }
  return new Response(body, { headers });
}
const notFound = () => new Response("not found", { status: 404 });
const TILE = /^\/tiles\/(\d{1,2})\/(\d{1,6})_(\d{1,6})\.bin$/;
const MAPPED = /^\/m\/([a-z0-9_-]{1,40})(\/.*)$/;
const LENS = /^\/lens\/([a-z]{1,12})(\/tiles\/.*)$/;
const server = Bun.serve({
  port: PORT,
  idleTimeout: 30,
  async fetch(req) {
    const url = new URL(req.url);
    let path = url.pathname;
    if (path === "/api/maps") {
      scan();
      return json(req, {
        default: DEFAULT,
        // the default map first, then the rest by name
        maps: [...available]
          .map(([name, a]) => ({ name, label: a.label, short: a.short, papers: a.papers }))
          .sort((a, b) => Number(b.name === DEFAULT) - Number(a.name === DEFAULT) || a.label.localeCompare(b.label)),
      });
    }
    let name = DEFAULT;
    const mapped = MAPPED.exec(path);
    if (mapped) {
      name = mapped[1];
      path = mapped[2];
    }
    if (path.startsWith("/tiles/") || path.startsWith("/api/") || path.startsWith("/lens/")) {
      let c: Corpus | null;
      try {
        c = await corpus(name);
      } catch {
        return new Response("this map is not available right now", { status: 503 });
      }
      if (!c) return notFound();
      // tiles of another arrangement live in their own directory
      let tileDir = join(c.DATA, "tiles");
      let tileIndex = c.tileIndex;
      const lensed = LENS.exec(path);
      if (lensed) {
        const l = c.lenses.get(lensed[1]);
        if (!l) return notFound();
        tileDir = join(c.DATA, "lens", lensed[1], "tiles");
        tileIndex = l.tileIndex;
        path = lensed[2];
      } else if (path.startsWith("/lens/")) return notFound();
      if (path === "/tiles/index.bin")
        return new Response(tileIndex, { headers: { "content-type": "application/octet-stream", "cache-control": "public, max-age=300" } });
      const tile = TILE.exec(path);
      if (tile) {
        const f = Bun.file(join(tileDir, tile[1], `${tile[2]}_${tile[3]}.bin`));
        if (!(await f.exists())) return notFound();
        return new Response(f, {
          headers: { "content-type": "application/octet-stream", "content-encoding": "gzip", "cache-control": "public, max-age=86400" },
        });
      }
      if (path.startsWith("/tiles/")) return notFound();
      if (path === "/api/fieldx" && req.method === "POST") {
        // Where papers sit in the field arrangement: u32 paper ids in, f32 world x out,
        // in the same order. The tiles of the other arrangements do not carry it, and
        // papers travelling between an arrangement and the field map need both ends.
        const body = await req.arrayBuffer();
        if (body.byteLength % 4 || body.byteLength > 4 * 200_000) return new Response("bad request", { status: 400 });
        const ids = new Uint32Array(body);
        const out = new Float32Array(ids.length);
        for (let i = 0; i < ids.length; i++) out[i] = ids[i] < c.N ? c.X[ids[i]] : 0;
        return new Response(out, { headers: { "content-type": "application/octet-stream", "cache-control": "no-store" } });
      }
      const t = performance.now();
      const res = api(c, req, url, path);
      res.headers.set("server-timing", `app;dur=${(performance.now() - t).toFixed(1)}`);
      return res;
    }
    if (mapped) return notFound();
    // built web app (in development Vite serves this and proxies /api, /tiles and /m here)
    const rel = normalize(path).replace(/^(\.\.[/\\])+/, "");
    let f = Bun.file(join(WEB, rel === "/" ? "index.html" : rel));
    if (!(await f.exists())) f = Bun.file(join(WEB, "index.html"));
    if (!(await f.exists())) return new Response("web app not built: run `bun run build` in web/", { status: 404 });
    const immutable = rel.startsWith("/assets/");
    return new Response(f, { headers: { "cache-control": immutable ? "public, max-age=31536000, immutable" : "no-cache" } });
  },
});

function api(c: Corpus, req: Request, url: URL, path: string): Response {
  const { N, X, Y, meta, refs, cited, hist, briefs, search, paper, lineage, list } = c;
  const lq = url.searchParams.get("lens");
  const lens = lq && c.lenses.has(lq) ? lq : null; // anything else is the main arrangement
  if (path === "/api/meta") return json(req, meta);
  if (path === "/api/bands")
    return new Response(c.bandsGz, {
      headers: { "content-type": "application/json", "content-encoding": "gzip", "cache-control": "public, max-age=3600" },
    });
  if (path === "/api/search") {
    const limit = Math.min(Number(url.searchParams.get("limit") ?? 12) || 12, 50);
    return json(req, { results: search(url.searchParams.get("q") ?? "", limit, lens) }, "public, max-age=60");
  }
  let m = /^\/api\/paper\/(\d+)$/.exec(path);
  if (m) {
    const pid = Number(m[1]);
    if (pid >= N) return notFound();
    const p = paper(pid, lens);
    return p ? json(req, p) : notFound();
  }
  m = /^\/api\/paper\/(\d+)\/peek$/.exec(path);
  if (m) {
    // a paper's most cited references and citing papers, for the hover preview: where each is and how it is drawn
    const pid = Number(m[1]);
    if (pid >= N) return notFound();
    return json(req, { refs: c.points(refs.u32(pid, 0, 30), lens), cited: c.points(cited.u32(pid, 0, 60), lens) }, "public, max-age=3600");
  }
  m = /^\/api\/paper\/(\d+)\/lineage$/.exec(path);
  if (m) {
    const pid = Number(m[1]);
    if (pid >= N) return notFound();
    return json(req, lineage(pid, lens));
  }
  m = /^\/api\/paper\/(\d+)\/(refs|cited)$/.exec(path);
  if (m) {
    const pid = Number(m[1]);
    if (pid >= N) return notFound();
    const offset = Math.max(0, Number(url.searchParams.get("offset") ?? 0) | 0);
    const limit = Math.min(100, Math.max(1, Number(url.searchParams.get("limit") ?? 30) | 0));
    const csr = m[2] === "refs" ? refs : cited;
    return json(req, { total: csr.count(pid), offset, items: briefs(csr.u32(pid, offset, limit), lens) });
  }
  if (path === "/api/hist") {
    // citation histories for several papers at once: { pid: [firstYear, n, n, n, ...] }
    const ids = (url.searchParams.get("pids") ?? "")
      .split(",")
      .filter((x) => /^\d{1,9}$/.test(x))
      .map(Number)
      .filter((n) => n < N)
      .slice(0, 300);
    const out: Record<number, number[]> = {};
    for (const pid of ids) {
      const yr = hist.read(pid, 0, 2);
      const hn = hist.read(pid, 1, 4);
      const years = new Uint16Array(yr.buffer, yr.byteOffset, yr.length / 2);
      const counts = new Uint32Array(hn.buffer, hn.byteOffset, hn.length / 4);
      if (!years.length) {
        out[pid] = [];
        continue;
      }
      const first = years[0];
      const dense = new Array(years[years.length - 1] - first + 2).fill(0);
      dense[0] = first;
      for (let i = 0; i < years.length; i++) dense[years[i] - first + 1] = counts[i];
      out[pid] = dense;
    }
    return json(req, out, "public, max-age=3600");
  }
  if (path === "/api/lists") {
    // every parameter is pinned to a small set of values, so the result cache stays small
    const k = url.searchParams.get("kind") ?? "top";
    const kind = k in LISTS ? k : "top";
    const g = url.searchParams.get("group");
    const group = g !== null && /^\d{1,3}$/.test(g) && meta.groups.some((x: any) => x.id === Number(g)) ? Number(g) : null;
    const yr = (v: string | null, d: number) => (v !== null && /^\d{4}$/.test(v) ? Math.min(meta.lastYear, Math.max(meta.y0, Number(v))) : d);
    const from = yr(url.searchParams.get("from"), meta.y0);
    const to = yr(url.searchParams.get("to"), meta.lastYear);
    const limit = Math.min(100, Math.max(1, Number(url.searchParams.get("limit") ?? 30) | 0));
    return json(req, { kinds: LISTS, kind, items: briefs(list(kind, group, from, to, limit), lens) });
  }
  if (path === "/api/papers") {
    const ids = (url.searchParams.get("pids") ?? "")
      .split(",")
      .filter((x) => /^\d{1,9}$/.test(x))
      .map(Number)
      .filter((n) => n < N)
      .slice(0, 200);
    return json(req, { items: briefs(ids, lens) });
  }
  return notFound();
}

console.log(`serving ${[...available.keys()].join(", ")} (default: ${DEFAULT}) on http://localhost:${server.port}`);
