// Canvas-2D layers of the map: the area streams and time grid underneath the
// WebGL papers, and labels on top of them.
import type { Bands } from "../api";
import { LENS_L, LENS_R, LIFE_GUTTER, LIFE_START, lensAt, lensValue, type LensId } from "./lens";
import { FONT } from "./fonts";
import { rgba, type Theme } from "./theme";
import { BOUNCE_LIFT, radius, type View } from "./view";

export function prepare(canvas: HTMLCanvasElement, w: number, h: number, dpr: number) {
  const pw = Math.round(w * dpr);
  const ph = Math.round(h * dpr);
  if (canvas.width !== pw || canvas.height !== ph) {
    canvas.width = pw;
    canvas.height = ph;
  }
  const ctx = canvas.getContext("2d")!;
  // Match the WebGL viewport exactly even when browser zoom rounds a dimension.
  ctx.setTransform(pw / w, 0, 0, ph / h, 0, 0);
  return ctx;
}

// ---- time axis --------------------------------------------------------------
export interface Tick {
  y: number; // screen px
  label: string;
  major: boolean;
}

export function timeTicks(view: View): Tick[] {
  // The axis is not linear, so tick density is decided year by year: a year
  // gets a tick if it is a multiple of some step whose ticks would sit at
  // least ~46px apart *at that point of the axis*. Nothing finer than a year:
  // positions inside a year are publication order, not exact dates.
  const steps = [1, 2, 5, 10, 20, 50];
  const b = view.bounds();
  const ya = Math.max(view.y0, Math.floor(view.year(Math.max(0, b.y0))));
  const yb = Math.min(view.y1, Math.ceil(view.year(Math.min(1, b.y1))));
  const ticks: Tick[] = [];
  for (let yr = ya; yr <= yb; yr++) {
    const px = Math.abs(view.sy(view.yearToWorld(yr + 0.5)) - view.sy(view.yearToWorld(yr - 0.5)));
    const step = steps.find((s) => s * px >= 46) ?? 50;
    if (yr % step !== 0) continue;
    ticks.push({ y: view.sy(view.yearToWorld(yr)), label: String(yr), major: yr % 10 === 0 || step === 1 });
  }
  return ticks;
}

// ---- the horizontal axis of a lens --------------------------------------------
/** A lens whose horizontal scale is to be drawn (two of them, cross-fading, while the arrangement changes). */
export interface LensAxis {
  id: LensId;
  max: number;
  alpha: number;
  lastYear: number;
}
const CAPTION: Partial<Record<LensId, string>> = { cites: "citations", now: "citations, last 3 years", life: "how far into its life half its citations came" };

/** More streams than this (computer science has 18) are too many to name at once. */
const MANY_STREAMS = 18;
/** Whether the map is read by its colour groups: it has many streams, seen from afar, with more than one group shown. */
const namedByGroup = (bands: Bands, zoom: number, mask: number) =>
  bands.areas.length > MANY_STREAMS && zoom < 2.4 && new Set(bands.areas.filter((a) => (mask >> a.slot) & 1).map((a) => a.slot)).size > 1;

const short = (n: number) =>
  n < 1000 ? String(Math.round(n)) : n < 1_000_000 ? (n / 1000).toFixed(n < 10_000 && n % 1000 ? 1 : 0).replace(/\.0$/, "") + "K" : (n / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";

/** How a lens value reads on the axis. */
export function lensLabel(id: LensId, value: number) {
  return id === "life" ? `${Math.round(value * 100)}%` : short(value);
}

export function lensTicks(view: View, ax: LensAxis): { x: number; label: string; major: boolean }[] {
  const left = view.inset.l;
  const right = view.w - view.inset.r;
  const out: { x: number; label: string; major: boolean }[] = [];
  const add = (v: number, major: boolean) => {
    const x = view.sx(lensAt(ax.id, ax.max, v));
    if (x >= left - 2 && x <= right + 2) out.push({ x, label: lensLabel(ax.id, v), major });
  };
  const vLo = Math.max(0, lensValue(ax.id, ax.max, view.wx(left)));
  const vHi = lensValue(ax.id, ax.max, Math.min(LENS_R, view.wx(right)));
  if (ax.id === "life") {
    const px = (LENS_R - LENS_L) * (1 - LIFE_START) * view.kx; // px for the whole of a life
    const step = [0.25, 0.1, 0.05, 0.02, 0.01].find((s2) => s2 * px >= 70) ?? 0.01;
    for (let k = 0; k <= Math.round(1 / step); k++) add(k * step, Math.abs(((k * step * 4) % 1)) < 1e-9);
    return out;
  }
  // a log scale: 1-2-5 steps, more of them as a decade gets room, and round linear steps once deep inside one
  const pxDecade = ((LENS_R - LENS_L) / ax.max) * view.kx;
  if (pxDecade < 2600) {
    const mant = pxDecade >= 1100 ? [1, 1.5, 2, 3, 4, 5, 6, 8] : pxDecade >= 230 ? [1, 2, 5] : [1];
    const every = pxDecade >= 60 ? 1 : 2;
    for (let d = 0; d <= Math.ceil(ax.max); d += every) for (const m of mant) if (d > 0 || Number.isInteger(m)) add(m * Math.pow(10, d), m === 1);
  } else {
    const raw = Math.max(1, (vHi - vLo) / Math.max(2, (right - left) / 100));
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = Math.max(1, [1, 2, 5, 10].map((m) => m * p).find((s2) => s2 >= raw) ?? 10 * p);
    for (let v = Math.ceil(vLo / step) * step; v <= vHi; v += step) add(v, true);
  }
  return out;
}

/** Vertical rules of a lens axis, under the papers. */
function drawLensGrid(ctx: CanvasRenderingContext2D, view: View, theme: Theme, ax: LensAxis) {
  const { h } = view;
  ctx.lineWidth = 1;
  for (const t of lensTicks(view, ax)) {
    ctx.strokeStyle = rgba(theme.ink, (t.major ? (theme.name === "dark" ? 0.07 : 0.08) : 0.035) * ax.alpha);
    ctx.beginPath();
    const x = Math.round(t.x) + 0.5;
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
    ctx.stroke();
  }
}

// ---- streams ----------------------------------------------------------------
/** x of a band edge at an arbitrary world-y, interpolating the yearly samples. */
function edgeAt(curve: number[], view: View, wy: number) {
  const f = Math.min(curve.length - 1, Math.max(0, view.year(wy) - view.y0));
  const i = Math.min(curve.length - 2, Math.floor(f));
  return curve[i] + (curve[i + 1] - curve[i]) * (f - i);
}

export function drawUnderlay(
  ctx: CanvasRenderingContext2D,
  view: View,
  theme: Theme,
  bands: Bands | null,
  opts: { mask: number; showTopics: number; dim: number; neutral?: boolean; zoom: number; cut?: number; yearCounts?: number[]; streams?: number; axes?: LensAxis[]; dpr?: number },
) {
  const { w, h } = view;
  const painted = theme.style !== "original" && !opts.neutral && (opts.streams ?? 1) > .01;
  if (painted) ctx.clearRect(0, 0, w, h);
  else {
    ctx.fillStyle = theme.surface;
    ctx.fillRect(0, 0, w, h);
  }
  if (!bands) return;
  const b = view.bounds();
  const streams = opts.streams ?? 1;
  const n = bands.years.length;
  const i0 = Math.max(0, Math.floor(view.year(Math.max(0, b.y0)) - view.y0) - 1);
  const i1 = Math.min(n - 1, Math.ceil(view.year(Math.min(1, b.y1)) - view.y0) + 1);
  const ys: number[] = [];
  for (let i = i0; i <= i1; i++) ys.push(view.sy(view.yearToWorld(bands.years[i])));

  const trace = (curve: number[], reverse: boolean, move: boolean) => {
    if (!reverse) {
      for (let i = i0; i <= i1; i++) {
        const x = view.sx(curve[i]);
        if (i === i0 && move) ctx.moveTo(x, ys[0]);
        else ctx.lineTo(x, ys[i - i0]);
      }
    } else {
      for (let i = i1; i >= i0; i--) ctx.lineTo(view.sx(curve[i]), ys[i - i0]);
    }
  };

  // during the opening reveal the streams are only drawn up to the sweep line
  const cutting = opts.cut !== undefined && opts.cut < 1e8;
  if (streams > 0.01) {
    ctx.globalAlpha = streams;
    if (cutting) {
      const yc = view.sy(opts.cut!);
      ctx.save();
      ctx.beginPath();
      if (view.dir < 0) ctx.rect(0, yc, w, h - yc);
      else ctx.rect(0, 0, w, yc);
      ctx.clip();
    }
    // Tide draws the categorical streams in WebGL below the citations.
    // Keep the neutral beds for numeric scales.
    if (!painted) {
      // the streams are orientation at a distance; up close the papers carry the
      // colour themselves, so the wash backs off as you zoom in
      const near = Math.min(1, Math.max(0, Math.log2(Math.max(1, opts.zoom)) / 4));
      const wash = (theme.name === "dark" ? 0.075 : 0.085) * (0.45 + 0.55 * opts.dim) * (1 - 0.55 * near);
      // Each stream is laid down like a bed of sediment: its wash deepens in two
      // steps toward the middle, so a stream has a body and the gaps between
      // streams read as seams.
      const bed = (lo: number[], hi: number[], f: number) => {
        ctx.beginPath();
        for (let i = i0; i <= i1; i++) {
          const x = view.sx(lo[i] + (hi[i] - lo[i]) * f);
          if (i === i0) ctx.moveTo(x, ys[0]);
          else ctx.lineTo(x, ys[i - i0]);
        }
        for (let i = i1; i >= i0; i--) ctx.lineTo(view.sx(hi[i] - (hi[i] - lo[i]) * f), ys[i - i0]);
        ctx.closePath();
      };
      for (const a of bands.areas) {
        const on = (opts.mask >> a.slot) & 1;
        // when colour means something else (a sequential mode), the streams go grey
        // and are told apart by their gaps and names alone
        const tint = !on || opts.neutral ? theme.ink2 : theme.slots[a.slot];
        const alpha = !on ? 0.025 : opts.neutral ? ((a.rank ?? 0) % 2 ? 0.045 : 0.075) : wash;
        const wide = (view.sx(edgeAt(a.hi, view, view.cy)) - view.sx(edgeAt(a.lo, view, view.cy))) / 60;
        const steps = !on ? 0 : Math.min(1, Math.max(0, wide - 0.4));
        ctx.fillStyle = rgba(tint, alpha * (1 - 0.3 * steps));
        bed(a.lo, a.hi, 0);
        ctx.fill();
        if (steps > 0.02) {
          ctx.fillStyle = rgba(tint, alpha * 0.34 * steps);
          bed(a.lo, a.hi, 0.16);
          ctx.fill();
          bed(a.lo, a.hi, 0.33);
          ctx.fill();
        }
      }
      // What separates two streams: a gap in the surface colour.
      ctx.lineJoin = "round";
      ctx.strokeStyle = theme.surface;
      for (let k = 1; k < bands.areas.length; k++) {
        const a = bands.areas[k];
        const major = a.slot !== bands.areas[k - 1].slot;
        ctx.lineWidth = major ? 2.5 : 1.25;
        ctx.beginPath();
        trace(a.lo, false, true);
        ctx.stroke();
      }
    }
    // topic boundaries appear once an area is wide enough to matter
    if (opts.showTopics > 0.01) {
      ctx.strokeStyle = rgba(theme.surface, 0.75 * opts.showTopics);
      ctx.lineWidth = 1;
      for (const t of bands.topics) {
        const mid = edgeAt(t.lo, view, view.cy);
        if (mid < b.x0 - 0.2 * (b.x1 - b.x0) || mid > b.x1 + 0.2 * (b.x1 - b.x0)) continue;
        ctx.beginPath();
        trace(t.lo, false, true);
        ctx.stroke();
      }
    }

    if (cutting) ctx.restore();
    ctx.globalAlpha = 1;
  }
  for (const ax of opts.axes ?? []) drawLensGrid(ctx, view, theme, ax);

  // year grid
  ctx.lineWidth = 1;
  for (const t of timeTicks(view)) {
    ctx.strokeStyle = rgba(theme.ink, t.major ? (theme.name === "dark" ? 0.07 : 0.08) : 0.035);
    ctx.beginPath();
    const y = Math.round(t.y) + 0.5;
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  // Papers per year, as bars growing out of the left edge. The streams always
  // fill the full width whatever the year, so this is where the growth of the
  // field shows.
  const yc = opts.yearCounts;
  if (yc && yc.length) {
    let max = 1;
    for (const c of yc) if (c > max) max = c;
    const reach = Math.max(10, Math.min(view.inset.l - 18, 46));
    const pts: [number, number][] = [];
    for (let i = Math.max(0, i0 - 1); i <= Math.min(yc.length - 1, i1 + 1); i++)
      pts.push([(reach * yc[i]) / max, view.sy(view.yearToWorld(view.y0 + i + 0.5))]);
    if (pts.length > 1) {
      ctx.beginPath();
      ctx.moveTo(0, pts[0][1]);
      for (const [x, y] of pts) ctx.lineTo(x, y);
      ctx.lineTo(0, pts[pts.length - 1][1]);
      ctx.closePath();
      ctx.fillStyle = rgba(theme.ink, theme.name === "dark" ? 0.07 : 0.055);
      ctx.fill();
      ctx.beginPath();
      pts.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.lineJoin = "round";
      ctx.lineWidth = 1;
      ctx.strokeStyle = rgba(theme.ink, theme.name === "dark" ? 0.2 : 0.18);
      ctx.stroke();
    }
  }
}

// ---- labels -----------------------------------------------------------------
/** The most paper titles ever written on the map at once. */
export const MAX_TITLES = 10;
export interface LabelPoint {
  pid: number;
  sx: number;
  sy: number;
  cites: number;
  title: string;
  slot: number;
  /** 3 = pinned from a list, 2 = selected, 1 = linked to the selection, 0 = ordinary */
  rank: number;
  year?: number;
  /** what to order titles by, when that is not plain citations */
  weight?: number;
}

export interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}
const hits = (a: Box, b: Box) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;

function shorten(title: string, max: number) {
  if (title.length <= max) return title;
  const cut = title.slice(0, max);
  const sp = cut.lastIndexOf(" ");
  return (sp > max * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s,;:.\-–—]+$/, "") + "…";
}

const widthCache = new Map<string, number>();
/** Text measured before a web font arrived was measured in its fallback. */
export const forgetTextWidths = () => widthCache.clear();
function textWidth(ctx: CanvasRenderingContext2D, font: string, text: string) {
  const k = font + "|" + text;
  let w = widthCache.get(k);
  if (w === undefined) {
    ctx.font = font;
    w = ctx.measureText(text).width;
    if (widthCache.size > 6000) widthCache.clear();
    widthCache.set(k, w);
  }
  return w;
}

export interface LabelState {
  /** pid -> time first shown, so labels fade in and tend to stay put */
  shown: Map<number, number>;
}

export function drawOverlay(
  ctx: CanvasRenderingContext2D,
  view: View,
  theme: Theme,
  bands: Bands | null,
  o: {
    candidates: LabelPoint[]; // most important first
    hover: LabelPoint | null;
    selected: LabelPoint | null;
    labels: boolean;
    painted: boolean;
    /** when the pointer came to rest on the hovered paper (ms, the clock of `now`); 0: no pulse */
    hoverAt: number;
    bounce: number;
    /** whether the fields (and, closer in, their topics) are named on the map */
    names: boolean;
    mask: number;
    showTopics: number;
    boost: number;
    now: number;
    state: LabelState;
    dim: number;
    obstacles: Box[];
    tip: Box | null;
    markers: { n: number; sx: number; sy: number; cites: number }[];
    cut: number; // opening reveal: nothing above this world y is named yet
    zoom: number;
    /** the time axis as a control: the pointer's year, and a range being dragged out */
    axis?: { cursor: { y: number; onAxis: boolean } | null; brush: { a: number; b: number } | null; region: Box | null; yearCounts: number[]; lastYear: number };
    /** the horizontal scale of the lens in force (none on the field map) */
    lens?: { axes: LensAxis[]; top: number; cursorX: number | null; fog?: { x: number; y: number } | null };
  },
): boolean {
  const { w, h } = view;
  ctx.clearRect(0, 0, w, h);
  const painted = o.painted;
  let animating = false;
  const placed: Box[] = o.obstacles.map((r) => ({ x0: r.x0 - 6, y0: r.y0 - 6, x1: r.x1 + 6, y1: r.y1 + 6 }));
  // titles keep off the row where the horizontal axis is labelled
  if (o.lens?.axes.length) placed.push({ x0: 0, y0: o.lens.top - 12, x1: w, y1: o.lens.top + 12 });
  // while a year is being read across the map, titles keep off that line
  if (o.axis?.cursor?.onAxis && !o.axis.brush) placed.push({ x0: 0, y0: o.axis.cursor.y - 22, x1: w, y1: o.axis.cursor.y + 9 });
  const halo = (text: string, x: number, y: number, fill: string, alpha = 1, width = 3.5) => {
    ctx.globalAlpha = alpha;
    ctx.lineWidth = width;
    ctx.strokeStyle = rgba(theme.surface, 0.9);
    ctx.lineJoin = "round";
    ctx.strokeText(text, x, y);
    ctx.fillStyle = fill;
    ctx.fillText(text, x, y);
    ctx.globalAlpha = 1;
  };
  // Let the paint show between the letters. Tide's light theme uses
  // dark type on a pale wash, just like its paper dots.
  const paleWater = painted && theme.name === "light";
  const caption = (text: string, x: number, y: number, alpha: number) => {
    ctx.save();
    ctx.shadowColor = paleWater ? "rgba(255,255,255,.94)" : "rgba(0,0,0,.94)";
    ctx.shadowBlur = 4 * Math.hypot(ctx.getTransform().a, ctx.getTransform().b);
    ctx.shadowOffsetY = 1;
    ctx.strokeStyle = paleWater ? "rgba(255,255,255,.54)" : "rgba(0,0,0,.42)";
    ctx.lineWidth = 2.25;
    ctx.lineJoin = "round";
    ctx.globalAlpha = alpha;
    ctx.strokeText(text, x, y);
    ctx.fillStyle = paleWater ? theme.ink : "#ffffff";
    ctx.fillText(text, x, y);
    ctx.restore();
  };

  // ---- time axis labels (left gutter) ----
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  const ticks = timeTicks(view);
  const region = o.axis?.region;
  const nearTag = (y: number) => region && Math.abs(region.x1 - region.x0) >= 3 && Math.abs(region.y1 - region.y0) >= 3 &&
    (Math.abs(region.y0 - y) < 20 || Math.abs(region.y1 - y) < 20);
  if (!nearTag(h / 2) && !ticks.some((t) => t.y > 80 && t.y < h - 40)) {
    // zoomed inside a single year: pin its name to the gutter
    const yr = Math.floor(view.year(view.wy(h / 2)));
    if (yr >= view.y0 && yr < view.y1) {
      ctx.font = `500 11px ${FONT}`;
      halo(String(yr), 16, h / 2, theme.ink2, 1, 4);
    }
  }
  for (const t of ticks) {
    if (t.y < 14 || t.y > h - 10 || nearTag(t.y)) continue;
    ctx.font = `${t.major ? 500 : 400} 11px ${FONT}`;
    halo(t.label, 16, t.y, painted ? (t.major ? theme.ink : theme.ink2) : (t.major ? theme.ink2 : theme.ink3), 1, 4);
    placed.push({ x0: 8, y0: t.y - 9, x1: 16 + 40, y1: t.y + 9 });
  }

  // ---- stream names ----
  // (called further down, after the landmark papers have claimed their labels)
  const drawStreamNames = () => {
    if (!bands || o.cut < 1e8) return; // not while the opening reveal is still sweeping
    const b = view.bounds();
    const rows: number[] = [];
    for (let y = 40; y < h - 24; y += 36) rows.push(y);
    const free = (box: Box) => !placed.some((p) => hits(p, box));
    /** Name a stream: across it where it is wide enough, otherwise along it. */
    const nameBand = (name: string, lo: number[], hi: number[], font: string, color: string, alpha: number, spacing: number, mayRotate: boolean) => {
      const text = name.toUpperCase();
      ctx.font = font;
      ctx.letterSpacing = `${spacing}px`;
      const tw = ctx.measureText(text).width;
      const edges = (y: number): [number, number] | null => {
        const wy = view.wy(y);
        if (wy < 0 || wy > 1 || wy > o.cut) return null;
        return [Math.max(view.sx(edgeAt(lo, view, wy)), view.inset.l + 4), Math.min(view.sx(edgeAt(hi, view, wy)), w - view.inset.r - 4)];
      };
      let best: { x: number; y: number; score: number; rot: boolean } | null = null;
      for (const y of rows) {
        const e = edges(y);
        if (!e) continue;
        const room = e[1] - e[0];
        const cx = (e[0] + e[1]) / 2;
        // prefer roomy rows in the upper part of the view, where the eye lands first
        const bias = -Math.abs(y - h * 0.3) * 0.2;
        if (room >= tw + 14) {
          const box = { x0: cx - tw / 2 - 6, y0: y - 9, x1: cx + tw / 2 + 6, y1: y + 9 };
          const score = 1000 + Math.min(room, tw * 3) + bias;
          if (free(box) && (!best || score > best.score)) best = { x: cx, y, score, rot: false };
        } else if (mayRotate && room >= 15) {
          const ea = edges(y - tw / 2 - 4);
          const eb = edges(y + tw / 2 + 4);
          if (!ea || !eb) continue;
          const lo2 = Math.max(e[0], ea[0], eb[0]) + 7;
          const hi2 = Math.min(e[1], ea[1], eb[1]) - 7;
          if (hi2 < lo2) continue;
          const x = Math.min(hi2, Math.max(lo2, cx));
          const box = { x0: x - 8, y0: y - tw / 2 - 5, x1: x + 8, y1: y + tw / 2 + 5 };
          const score = Math.min(hi2 - lo2, 40) + bias;
          if (free(box) && (!best || score > best.score)) best = { x, y, score, rot: true };
        }
      }
      if (best) {
        ctx.textAlign = "center";
        if (best.rot) {
          ctx.save();
          ctx.translate(best.x, best.y);
          ctx.rotate(-Math.PI / 2);
          halo(text, 0, 0, color, alpha, 4);
          ctx.restore();
          placed.push({ x0: best.x - 9, y0: best.y - tw / 2 - 6, x1: best.x + 9, y1: best.y + tw / 2 + 6 });
        } else {
          halo(text, best.x, best.y, color, alpha, 4);
          placed.push({ x0: best.x - tw / 2 - 8, y0: best.y - 10, x1: best.x + tw / 2 + 8, y1: best.y + 10 });
        }
      }
      ctx.letterSpacing = "0px";
    };
    // Stream names stand in one row along the bottom of the map, each set
    // upright in its own stream and reading upward: they are all found in one
    // place, and a stream too narrow for its name across still carries it.
    // They keep the order of the streams and a little room between them; where
    // that would push a name off its stream, the slightest streams go unnamed.
    const nameStreams = (list: { name: string; lo: number[]; hi: number[]; weight: number }[], alpha: number) => {
      ctx.font = theme.type.stream;
      ctx.letterSpacing = `${theme.type.streamSpacing}px`;
      const base = h - view.inset.b - 12;
      const GAP = 17;
      const left = view.inset.l + 12;
      const right = w - view.inset.r - 12;
      const edges = (lo: number[], hi: number[], y: number): [number, number] | null => {
        const wy = view.wy(y);
        if (wy < 0 || wy > 1 || wy > o.cut) return null;
        return [view.sx(edgeAt(lo, view, wy)), view.sx(edgeAt(hi, view, wy))];
      };
      let cands: { text: string; tw: number; lo: number; hi: number; x: number; weight: number }[] = [];
      for (const st of list) {
        const text = st.name.toUpperCase();
        const tw = ctx.measureText(text).width;
        if (base - tw < view.inset.t + 30) continue;
        // where the stream runs over the height its name takes
        let a = -Infinity;
        let b = Infinity;
        let mid: [number, number] | null = null;
        for (const f of [0.1, 0.5, 0.9]) {
          const e = edges(st.lo, st.hi, base - tw * f);
          if (!e) continue;
          if (!mid || f === 0.5) mid = e;
          a = Math.max(a, e[0]);
          b = Math.min(b, e[1]);
        }
        if (!mid) continue;
        if (b < a) [a, b] = mid; // the stream leans right across the name: go by its middle
        const lo = Math.max(a, left);
        const hi = Math.min(b, right);
        if (hi < lo) continue; // not in view down here
        cands.push({ text, tw, lo, hi, x: (lo + hi) / 2, weight: st.weight });
      }
      cands.sort((p, q) => p.x - q.x);
      for (;;) {
        // nearest places to the streams' middles that keep GAP between neighbours (isotonic regression on x - i * GAP)
        const blocks: { sum: number; n: number }[] = [];
        cands.forEach((c, i) => {
          blocks.push({ sum: (c.lo + c.hi) / 2 - i * GAP, n: 1 });
          while (blocks.length > 1 && blocks[blocks.length - 2].sum / blocks[blocks.length - 2].n > blocks[blocks.length - 1].sum / blocks[blocks.length - 1].n) {
            const top = blocks.pop()!;
            blocks[blocks.length - 1].sum += top.sum;
            blocks[blocks.length - 1].n += top.n;
          }
        });
        let i = 0;
        for (const bl of blocks) for (let k = 0; k < bl.n; k++, i++) cands[i].x = bl.sum / bl.n + i * GAP;
        // one that has been pushed off its stream (or off the map) makes way, the slightest stream first
        const off = cands.filter((c) => c.x < c.lo - 5 || c.x > c.hi + 5 || c.x < left || c.x > right);
        if (!off.length) break;
        const drop = off.reduce((p, q) => (q.weight < p.weight ? q : p));
        cands = cands.filter((c) => c !== drop);
      }
      ctx.textAlign = "left";
      for (const c of cands) {
        const box = { x0: c.x - 9, y0: base - c.tw - 6, x1: c.x + 9, y1: base + 6 };
        if (painted && !free(box)) continue;
        ctx.save();
        ctx.translate(c.x, base);
        ctx.rotate(-Math.PI / 2);
        halo(c.text, 0, 0, theme.ink, painted ? Math.min(1, alpha * 1.4) : alpha, painted ? 4.5 : 4);
        ctx.restore();
        placed.push(box);
      }
      ctx.textAlign = "center";
      ctx.letterSpacing = "0px";
    };
    // A map with many streams would turn into a fence of names: from afar it is
    // labelled by its colour groups (the legend's names), and the individual
    // streams get their names once you zoom in or show one group alone.
    const shown = bands.areas.filter((a) => (o.mask >> a.slot) & 1);
    if (!o.names) {
      // the reader has put the names of the fields away
    } else if (namedByGroup(bands, o.zoom, o.mask)) {
      const groups = bands.groups.flatMap((g) => {
        const members = shown.filter((a) => a.slot === g.slot).sort((p, q) => p.rank - q.rank);
        return members.length ? [{ name: g.name, lo: members[0].lo, hi: members[members.length - 1].hi, weight: members.reduce((n, a) => n + a.papers, 0) }] : [];
      });
      nameStreams(groups, 0.7 * (0.5 + 0.5 * o.dim));
    } else nameStreams(shown.map((a) => ({ name: a.short ?? a.name, lo: a.lo, hi: a.hi, weight: a.papers })), 0.68 * (0.5 + 0.5 * o.dim));
    if (o.names && o.showTopics > 0.05) {
      for (const t of bands.topics) {
        const mid = (edgeAt(t.lo, view, view.cy) + edgeAt(t.hi, view, view.cy)) / 2;
        if (mid < b.x0 || mid > b.x1) continue;
        nameBand(t.name, t.lo, t.hi, theme.type.topic, theme.ink2, 0.9 * o.showTopics * (0.5 + 0.5 * o.dim), theme.type.topicSpacing, false);
      }
    }
    ctx.textAlign = "left";
  };

  // ---- paper titles ----
  // Only the few most cited papers in view are named (MAX_TITLES at most, the
  // selected paper included), so the picture stays a picture. The first three
  // are set larger; every title tries eight places around its dot.
  const TIERS = [
    { size: theme.type.titleSize[0], font: theme.type.title[0], alpha: 1, chars: 48 },
    { size: theme.type.titleSize[1], font: theme.type.title[1], alpha: 0.94, chars: 40 },
  ];
  const dots: (Box & { pid: number })[] = [];
  const topDots: (Box & { pid: number })[] = [];
  const drawLabel = (p: LabelPoint, tier: number, alpha: number, r: number, force: boolean) => {
    const T = TIERS[tier];
    const font = T.font;
    const gap = r + 5;
    const d = gap * 0.72;
    const hgt = T.size * 0.56;
    const xMin = view.inset.l + 2;
    const xMax = w - view.inset.r - 4;
    // the full title first; where that finds no room (a paper against the edge,
    // or hemmed in by other named papers) a shorter cut of it gets a second try
    for (const chars of force ? [T.chars] : [T.chars, 26]) {
      const text = shorten(p.title, chars);
      if (chars < T.chars && text.length >= shorten(p.title, T.chars).length) break;
      const tw = textWidth(ctx, font, text);
      // above and below slide sideways to stay on screen
      const mid = Math.max(xMin, Math.min(xMax - tw, p.sx - tw / 2));
      const opts: [number, number][] = [
        [p.sx + gap, p.sy], // right
        [p.sx - gap - tw, p.sy], // left
        [mid, p.sy - gap - hgt], // above
        [mid, p.sy + gap + hgt], // below
        [p.sx + d, p.sy - d - hgt * 0.4],
        [p.sx + d, p.sy + d + hgt * 0.4],
        [p.sx - d - tw, p.sy - d - hgt * 0.4],
        [p.sx - d - tw, p.sy + d + hgt * 0.4],
      ];
      const boxAt = (x: number, y: number) => ({ x0: x - 6, y0: y - T.size * 0.85, x1: x + tw + 6, y1: y + T.size * 0.85 });
      const onScreen = ([x, y]: [number, number]) => !(x < xMin || x + tw > xMax || y < 12 || y > h - 12);
      // a label that must be shown still takes a free place if there is one
      const fits = (o2: [number, number]) => onScreen(o2) && !placed.some((q) => hits(q, boxAt(o2[0], o2[1])));
      const tryAt = force ? [opts.find(fits) ?? opts[0]] : opts;
      // A title never crosses another named paper's dot, or it would read as
      // that one's name. It keeps off every sizeable dot if it can; only the
      // three largest titles may give that up to be shown at all.
      for (const strict of force || tier > 0 ? [true] : [true, false]) {
        for (const [x, y] of tryAt) {
          const box = boxAt(x, y);
          if (!force) {
            if (!onScreen([x, y]) || placed.some((q) => hits(q, box))) continue;
            if (strict && dots.some((q) => q.pid !== p.pid && hits(q, box))) continue;
            if (topDots.some((q) => q.pid !== p.pid && hits(q, box))) continue;
          }
          ctx.font = font;
          ctx.textAlign = "left";
          // Keep the space reserved while the hover text is here so
          // neighbouring titles stay put when the pointer moves on.
          if (!o.tip || (p.pid !== o.hover?.pid && !hits(box, o.tip))) {
            if (painted) caption(text, x, y, alpha);
            else halo(text, x, y, theme.ink, alpha, tier === 0 ? 4 : 3.5);
          }
          placed.push(box);
          return true;
        }
      }
    }
    return false;
  };

  const ring = (p: Pick<LabelPoint, "sx" | "sy">, r: number, width: number, color: string) => {
    ctx.beginPath();
    ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
    ctx.lineWidth = width + 2;
    ctx.strokeStyle = theme.surface;
    ctx.stroke();
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke();
  };

  // Give a hovered paper a glint on one edge. Keep the paired arcs for
  // persistent markers so they stay easy to find among the citation paths.
  const focusLight = (x: number, y: number, r: number, kind: "pin" | "selected" | "hover" = "pin") => {
    const light = theme.ink;
    ctx.save();
    ctx.lineCap = "round";
    ctx.shadowColor = light;
    ctx.shadowBlur = 8;
    ctx.beginPath();
    if (kind === "hover") {
      const glint = ctx.createLinearGradient(x - .6 * r, y - .8 * r, x, y);
      glint.addColorStop(0, rgba(light, .55));
      glint.addColorStop(1, rgba(light, 0));
      ctx.strokeStyle = glint;
      ctx.lineWidth = 1.5;
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.lineWidth = kind === "selected" ? 2 : 1.5;
      ctx.strokeStyle = rgba(light, kind === "selected" ? .95 : .65);
      for (let side = 0; side <= 1; side++) {
        const arc = Math.PI * side;
        ctx.moveTo(x + Math.cos(arc + .26) * r, y + Math.sin(arc + .26) * r);
        ctx.arc(x, y, r, arc + .26, arc + Math.PI - .26);
      }
      ctx.stroke();
      ctx.strokeStyle = rgba(light, .12);
      ctx.lineWidth = 4;
      ctx.stroke();
    }
    ctx.restore();
  };

  // numbered pins for the list open in the side panel
  o.markers.forEach((m) => {
    if (m.sx < -20 || m.sx > w + 20 || m.sy < -20 || m.sy > h + 20) return;
    const r = Math.max(radius(m.cites, o.boost), 3);
    if (painted) focusLight(m.sx, m.sy, r + 3);
    else ring(m, r + 2.5, 1.5, theme.ink);
    const bx = m.sx - r * 0.72 - 7;
    const by = m.sy - r * 0.72 - 7;
    ctx.beginPath();
    ctx.arc(bx, by, 8.5, 0, Math.PI * 2);
    ctx.fillStyle = theme.ink;
    ctx.fill();
    ctx.font = `500 10.5px ${FONT}`;
    ctx.textAlign = "center";
    ctx.fillStyle = theme.surface;
    ctx.fillText(String(m.n), bx, by + 0.5);
    ctx.textAlign = "left";
    placed.push({ x0: bx - 10, y0: by - 10, x1: bx + 10, y1: by + 10 });
  });

  if (o.selected) {
    const r = radius(o.selected.cites, o.boost);
    if (painted) focusLight(o.selected.sx, o.selected.sy, r + 5, "selected");
    else {
      // the chosen paper sits in a reticle: a fine ring with four ticks
      const R = r + 5;
      ring(o.selected, R, 1.25, theme.ink);
      ctx.beginPath();
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        ctx.moveTo(o.selected.sx + dx * (R + 2.5), o.selected.sy + dy * (R + 2.5));
        ctx.lineTo(o.selected.sx + dx * (R + 7.5), o.selected.sy + dy * (R + 7.5));
      }
      ctx.lineCap = "round";
      ctx.lineWidth = 3.25;
      ctx.strokeStyle = theme.surface;
      ctx.stroke();
      ctx.lineWidth = 1.25;
      ctx.strokeStyle = theme.ink;
      ctx.stroke();
      ctx.lineCap = "butt";
    }
    placed.push({ x0: o.selected.sx - r - 6, y0: o.selected.sy - r - 6, x1: o.selected.sx + r + 6, y1: o.selected.sy + r + 6 });
    drawLabel(o.selected, 0, 1, r + 9, true);
  }
  if (o.hover && o.hover.pid !== o.selected?.pid) {
    const r = radius(o.hover.cites, o.boost);
    if (painted) focusLight(o.hover.sx, o.hover.sy - BOUNCE_LIFT * o.bounce, r + o.bounce + 2, "hover");
    else {
      // the pointer landing on a paper is answered at once: two rings go out
      // from it, one after the other, before its links have even been fetched
      const age = o.hoverAt > 0 ? o.now - o.hoverAt : 1e9;
      for (const delay of [0, 170]) {
        const t = (age - delay) / 620;
        if (t <= 0 || t >= 1) continue;
        const e = 1 - (1 - t) * (1 - t); // fast out, slowing
        ctx.beginPath();
        ctx.arc(o.hover.sx, o.hover.sy, r + 3.5 + e * (16 + r * 0.5), 0, Math.PI * 2);
        ctx.lineWidth = 2.4 * (1 - t) + 0.6;
        ctx.strokeStyle = rgba(theme.ink, 0.75 * (1 - t) * (1 - t));
        ctx.stroke();
        animating = true;
      }
      ring(o.hover, r + o.bounce + 3.5, 1.8, theme.ink);
    }
  }

  // On a map of many streams their names come first and the titles fit around
  // them: a name has one place, a title has eight. Topic names, close up, wait.
  const namesFirst = !!bands && bands.areas.length > MANY_STREAMS && o.showTopics <= 0.05;
  if (namesFirst) drawStreamNames();

  if (o.labels) {
    const limit = Math.max(0, (w < 700 ? 6 : MAX_TITLES) - (o.selected ? 1 : 0));
    const all = o.candidates.filter((p) => p.pid !== o.selected?.pid); // most cited first
    const top = all.slice(0, limit);
    for (const p of all.slice(0, 70)) {
      const r = radius(p.cites, o.boost);
      if (r >= 4.5) dots.push({ pid: p.pid, x0: p.sx - r, y0: p.sy - r, x1: p.sx + r, y1: p.sy + r });
    }
    for (const p of top) {
      const r = radius(p.cites, o.boost);
      topDots.push({ pid: p.pid, x0: p.sx - r - 1, y0: p.sy - r - 1, x1: p.sx + r + 1, y1: p.sy + r + 1 });
    }
    const next = new Map<number, number>();
    top.forEach((p, i) => {
      const tier = i < 3 ? 0 : 1;
      const r = radius(p.cites, o.boost);
      const since = o.state.shown.get(p.pid) ?? o.now;
      const fade = Math.min(1, (o.now - since) / 220);
      const base = p.rank ? 1 : 0.5 + 0.5 * o.dim;
      if (drawLabel(p, tier, (0.25 + 0.75 * fade) * TIERS[tier].alpha * base, r, false)) {
        next.set(p.pid, since);
        if (fade < 1) animating = true;
      }
    });
    if (!namesFirst) drawStreamNames();
    o.state.shown = next;
  } else if (!namesFirst) drawStreamNames();
  // a masked lens draws each row only as far left as it is complete: say so where the papers stop
  if (o.lens?.fog && o.lens.axes.length === 1) {
    const f = o.lens.fog;
    const text = "zoom in for more";
    ctx.font = `500 11px ${FONT}`;
    ctx.textAlign = "right";
    const tw = ctx.measureText(text).width;
    const box = { x0: f.x - 18 - tw - 22, y0: f.y - 10, x1: f.x - 10, y1: f.y + 10 };
    if (box.x0 > view.inset.l + 8 && !placed.some((q) => hits(q, box))) {
      halo(text, f.x - 30, f.y, theme.ink3, 1, 3);
      ctx.strokeStyle = theme.ink3;
      ctx.lineWidth = 1.2;
      ctx.beginPath(); // a small arrow toward the papers still to come
      ctx.moveTo(f.x - 12, f.y);
      ctx.lineTo(f.x - 24, f.y);
      ctx.moveTo(f.x - 20, f.y - 3.5);
      ctx.lineTo(f.x - 24, f.y);
      ctx.lineTo(f.x - 20, f.y + 3.5);
      ctx.stroke();
    }
    ctx.textAlign = "left";
  }
  if (o.lens) for (const ax of o.lens.axes) drawLensAxis(ctx, view, theme, ax, o.lens.top, o.lens.axes.length === 1 ? o.lens.cursorX : null, o.obstacles, halo);
  if (o.axis) drawAxisReadout(ctx, view, theme, bands, o.axis, o.zoom, o.mask, halo);
  return animating;
}

/** The labels of a lens's horizontal axis: a row of values under the top bar, and the value under the pointer. */
function drawLensAxis(
  ctx: CanvasRenderingContext2D,
  view: View,
  theme: Theme,
  ax: LensAxis,
  top: number,
  cursorX: number | null,
  obstacles: Box[],
  halo: (text: string, x: number, y: number, fill: string, alpha?: number, width?: number) => void,
) {
  const left = view.inset.l;
  const right = view.w - view.inset.r;
  const taken: Box[] = obstacles.map((r) => ({ x0: r.x0 - 8, y0: r.y0, x1: r.x1 + 8, y1: r.y1 }));
  const free = (x0: number, x1: number) => !taken.some((r) => x0 < r.x1 && x1 > r.x0 && top - 9 < r.y1 && top + 9 > r.y0);
  ctx.textBaseline = "middle";
  // what the axis measures, at its left end
  const cap = (CAPTION[ax.id] ?? "").toUpperCase() + "  →";
  ctx.font = `600 10.5px ${FONT}`;
  ctx.letterSpacing = "1.6px";
  ctx.textAlign = "left";
  const cw = ctx.measureText(cap).width;
  let cx = left + 12;
  for (let tries = 0; tries < 6 && !free(cx - 4, cx + cw + 8); tries++) {
    const hit = taken.find((r) => cx - 4 < r.x1 && cx + cw + 8 > r.x0 && top - 9 < r.y1 && top + 9 > r.y0)!;
    cx = hit.x1 + 6;
  }
  if (cx + cw < right) {
    halo(cap, cx, top, theme.ink, 0.62 * ax.alpha, 4);
    taken.push({ x0: cx - 8, y0: top - 9, x1: cx + cw + 14, y1: top + 9 });
  }
  ctx.letterSpacing = "0px";
  ctx.textAlign = "center";
  // the value under the pointer, as a tag (drawn last, but it claims its place first)
  let tag: { x: number; text: string; tw: number } | null = null;
  if (cursorX !== null && cursorX > left && cursorX < right) {
    const wx = view.wx(cursorX);
    const v = lensValue(ax.id, ax.max, wx);
    const text = wx < LENS_L || wx > LENS_R + 0.004 ? null : ax.id === "life" ? (wx < LENS_L + (LENS_R - LENS_L) * LIFE_GUTTER * 1.4 ? "never cited" : lensLabel(ax.id, v)) : lensLabel(ax.id, Math.floor(v));
    if (text) {
      ctx.font = `500 11px ${FONT}`;
      const tw = ctx.measureText(text).width;
      tag = { x: Math.min(right - tw / 2 - 10, Math.max(left + tw / 2 + 10, cursorX)), text, tw };
    }
  }
  for (const t of lensTicks(view, ax)) {
    ctx.font = `${t.major ? 500 : 400} 11px ${FONT}`;
    const tw = ctx.measureText(t.label).width;
    if (t.x - tw / 2 < left + 4 || t.x + tw / 2 > right - 4 || !free(t.x - tw / 2 - 4, t.x + tw / 2 + 4)) continue;
    if (tag && Math.abs(t.x - tag.x) < (tw + tag.tw) / 2 + 14) continue;
    halo(t.label, t.x, top, t.major ? theme.ink2 : theme.ink3, ax.alpha, 4);
  }
  if (tag && free(tag.x - tag.tw / 2 - 7, tag.x + tag.tw / 2 + 7)) {
    ctx.beginPath();
    ctx.roundRect(tag.x - tag.tw / 2 - 7, top - 10, tag.tw + 14, 20, 6);
    ctx.fillStyle = theme.panel;
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = rgba(theme.ink, 0.16);
    ctx.stroke();
    ctx.font = `500 11px ${FONT}`;
    ctx.fillStyle = theme.ink;
    ctx.fillText(tag.text, tag.x, top + 0.5);
  }
  ctx.textAlign = "left";
}

const compact = (n: number) =>
  n < 1000 ? String(n) : n < 10_000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "K" : n < 1_000_000 ? Math.round(n / 1000) + "K" : (n / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";

/**
 * The time axis read back to the reader. Wherever the pointer is, its year is
 * marked on the axis. On the axis itself the whole year is read out: how many
 * papers it has, and what share of them each stream holds, which is exactly
 * what the width of a stream means. A range being dragged out is shaded.
 */
function drawAxisReadout(
  ctx: CanvasRenderingContext2D,
  view: View,
  theme: Theme,
  bands: Bands | null,
  axis: NonNullable<Parameters<typeof drawOverlay>[4]["axis"]>,
  zoom: number,
  mask: number,
  halo: (text: string, x: number, y: number, fill: string, alpha?: number, width?: number) => void,
) {
  const { w, h } = view;
  const left = view.inset.l;
  const yearAt = (sy: number) => Math.min(axis.lastYear, Math.max(view.y0, Math.floor(view.year(Math.min(1, Math.max(0, view.wy(sy)))))));
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  /** a small tag on the axis; returns its right edge */
  const tag = (year: string, sub: string | null, y: number, strong: boolean) => {
    const f1 = `500 11px ${FONT}`;
    const f2 = `500 11px ${FONT}`;
    ctx.font = f1;
    const tw = ctx.measureText(year).width;
    ctx.font = f2;
    const sw = sub ? ctx.measureText(sub).width + 7 : 0;
    const wd = tw + sw + 14;
    const yy = Math.min(h - 13, Math.max(13, y));
    ctx.beginPath();
    ctx.roundRect(7, yy - 10, wd, 20, 6);
    ctx.fillStyle = strong ? theme.ink : theme.panel;
    ctx.fill();
    if (!strong) {
      ctx.lineWidth = 1;
      ctx.strokeStyle = rgba(theme.ink, 0.16);
      ctx.stroke();
    }
    ctx.font = f1;
    ctx.fillStyle = strong ? theme.surface : theme.ink;
    ctx.fillText(year, 14, yy + 0.5);
    if (sub) {
      ctx.font = f2;
      ctx.fillStyle = rgba(theme.surface, 0.68);
      ctx.fillText(sub, 14 + tw + 7, yy + 0.5);
    }
    return 7 + wd;
  };
  const rule = (y: number, alpha: number) => {
    ctx.strokeStyle = rgba(theme.ink, alpha);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(left, Math.round(y) + 0.5);
    ctx.lineTo(w, Math.round(y) + 0.5);
    ctx.stroke();
  };

  if (axis.region) {
    const { x0, y0, x1, y1 } = axis.region;
    const x = Math.min(x0, x1), y = Math.min(y0, y1);
    const dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0);
    if (dx < 3 || dy < 3) return;
    // Keep the selected papers at their usual contrast. Only the surrounding
    // map recedes, with a two-tone edge readable on every stream.
    ctx.save();
    ctx.beginPath();
    ctx.rect(left, 0, w - left, h);
    ctx.rect(x, y, dx, dy);
    ctx.fillStyle = rgba(theme.surface, .38);
    ctx.fill("evenodd");
    ctx.beginPath();
    ctx.roundRect(x, y, dx, dy, 3);
    ctx.lineWidth = 3;
    ctx.strokeStyle = rgba(theme.surface, .62);
    ctx.stroke();
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = rgba(theme.ink, .95);
    ctx.stroke();
    ctx.restore();
    if (dy > 26) {
      tag(String(yearAt(y)), null, y, true);
      tag(String(yearAt(y + dy)), null, y + dy, true);
    } else tag(String(yearAt(y1)), null, y1, true);
    return;
  }

  if (axis.brush) {
    const a = Math.min(axis.brush.a, axis.brush.b);
    const b = Math.max(axis.brush.a, axis.brush.b);
    ctx.fillStyle = rgba(theme.ink, theme.name === "dark" ? 0.075 : 0.06);
    ctx.fillRect(left, a, w - left, b - a);
    ctx.fillStyle = theme.ink;
    ctx.fillRect(0, a, 3, b - a);
    rule(a, 0.5);
    rule(b, 0.5);
    if (b - a > 26) {
      tag(String(yearAt(a)), null, a, true);
      tag(String(yearAt(b)), null, b, true);
    } else tag(String(yearAt(axis.brush.b)), null, axis.brush.b, true);
    return;
  }
  const c = axis.cursor;
  if (!c) return;
  const year = yearAt(c.y);
  if (!c.onAxis) {
    tag(String(year), null, c.y, false);
    return;
  }
  // the whole year, read across the map
  const wy = Math.min(1, Math.max(0, view.wy(c.y)));
  rule(c.y, 0.4);
  const n = axis.yearCounts[year - view.y0] ?? 0;
  const edge = tag(String(year), `${compact(n)} papers`, c.y, true);
  if (!bands) return;
  // what share of the year each stream holds; a crowded map is read by its colour groups
  const spans: { lo: number; hi: number }[] = [];
  if (namedByGroup(bands, zoom, mask)) {
    for (const g of bands.groups) {
      const members = bands.areas.filter((a) => a.slot === g.slot).sort((p, q) => p.rank - q.rank);
      if (members.length) spans.push({ lo: edgeAt(members[0].lo, view, wy), hi: edgeAt(members[members.length - 1].hi, view, wy) });
    }
  } else for (const a of bands.areas) spans.push({ lo: edgeAt(a.lo, view, wy), hi: edgeAt(a.hi, view, wy) });
  const x0 = Math.max(left, edge) + 6;
  const x1 = w - view.inset.r - 6;
  ctx.font = `500 11px ${FONT}`;
  ctx.textAlign = "center";
  ctx.strokeStyle = rgba(theme.ink, 0.55);
  for (const sp of spans) {
    const a = view.sx(sp.lo);
    const b = view.sx(sp.hi);
    // a tick where each stream begins and ends
    for (const x of [a, b]) {
      if (x < left || x > w) continue;
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, c.y - 4);
      ctx.lineTo(Math.round(x) + 0.5, c.y + 4);
      ctx.stroke();
    }
    const share = (sp.hi - sp.lo) * 100;
    const text = share >= 9.95 ? `${Math.round(share)}%` : share >= 0.95 ? `${share.toFixed(1)}%` : "<1%";
    const va = Math.max(a, x0);
    const vb = Math.min(b, x1);
    if (vb - va < ctx.measureText(text).width + 12) continue;
    halo(text, (va + vb) / 2, c.y - 11 < 12 ? c.y + 12 : c.y - 11, theme.ink, 1, 4);
  }
  ctx.textAlign = "left";
}
