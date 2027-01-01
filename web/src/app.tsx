import { useEffect, useLayoutEffect, useRef } from "preact/hooks";
import { applyTokens, paneCover, previewStyle, readUrl, select, setColorMode, setLens, setStyle, setTheme, switchMap, syncUrl } from "./actions";
import { api, BASE, fmt, setApiLens } from "./api";
import { LENS_IDS, type LensId } from "./map/lens";
import { PapersMap } from "./map/map";
import { STYLE_IDS, STYLE_OPTIONS } from "./map/styles";
import { radius } from "./map/view";
import { MODES, themeOf, type ColorMode } from "./map/theme";
import * as S from "./state";
import { Detail } from "./ui/Detail";
import { Discover } from "./ui/Discover";
import { Icon } from "./ui/icons";
import { Search } from "./ui/Search";
import { Select } from "./ui/Select";

const RANGES = [0, 20, 10, 5]; // years back from today; 0 = all of time
const COLOR_MODES = Object.keys(MODES) as ColorMode[];

/** Position the shared sliding highlight by segment, independent of button width. */
function track<T>(choices: readonly T[], active: T | null) {
  return { "--count": choices.length, "--index": active === null ? 0 : choices.indexOf(active) };
}

/** A paper as the map draws it, for the key: a disc, hollow once nobody cites it. */
function paperMark(r: number, dead: boolean) {
  return dead ? <circle r={r - 0.6} fill="currentColor" fill-opacity="0.14" stroke="currentColor" stroke-width="1.2" /> : <circle r={r} fill="currentColor" />;
}

/** A paper in the size key, at the size the map gives it. */
function Glyph({ cites, boost, hollow = false }: { cites: number; boost: number; hollow?: boolean }) {
  const r = Math.max(1.6, radius(cites, boost));
  const s = Math.ceil(r * 2 + 6);
  return (
    <svg width={s} height={s} viewBox={`${-s / 2} ${-s / 2} ${s} ${s}`} aria-hidden="true" style={{ color: "var(--ink-2)" }}>
      {paperMark(r, hollow)}
    </svg>
  );
}

/** Three dot sizes and what they stand for, true to the current zoom; and what a hollow dot is. */
function SizeKey() {
  S.viewInfo.value; // dots grow as you zoom in: follow the camera
  const boost = S.map.value?.paperBoost() ?? 1;
  // the largest round number whose dot still fits the key, and the two decades under it
  const top = [100000, 10000, 1000, 100].find((c) => radius(c, boost) <= 10.5) ?? 100;
  return (
    <div class="sizes" data-tip="Size: citations · Hollow: no longer cited" data-tip-pos="bottom">
      {[top / 100, top / 10, top].map((c) => (
        <span key={c}>
          <Glyph cites={c} boost={boost} />
          {fmt.compact(c)}
        </span>
      ))}
      <span class="hollow">
        <Glyph cites={top / 10} boost={boost} hollow />
      </span>
    </div>
  );
}

/**
 * The key, along the foot of the bar. Its tabs choose what colour shows; after
 * them stands what each colour is: a tab per research area (press one to hide
 * or show it), or the scale when colour is a number.
 */
/**
 * A tab's name on two lines whenever it has more than one word, split where
 * the longer line is shortest, so the tabs can be narrow and none is cut.
 */
function twoLines(name: string): string[] {
  const words = name.split(" ");
  let best = [name];
  let width = Infinity;
  for (let i = 1; i < words.length; i++) {
    const a = words.slice(0, i).join(" ");
    const b = words.slice(i).join(" ");
    if (a === "&" || Math.max(a.length, b.length) >= width) continue;
    width = Math.max(a.length, b.length);
    best = [a, b];
  }
  return best;
}

function Legend() {
  const m = S.meta.value!;
  const mode = S.mode.value;
  const mask = S.mask.value;
  const groups = [...m.groups].sort((a, b) => a.slot - b.slot);
  const toggle = (slot: number, solo: boolean) => {
    const bit = 1 << slot;
    if (solo) S.mask.value = mask === bit ? 255 : bit;
    else {
      // hiding the last group still shown brings all of them back
      const next = (mask ^ bit) & 255;
      S.mask.value = groups.some((g) => (next >> g.slot) & 1) ? next : 255;
    }
  };
  const ramp = mode === "area" ? [] : themeOf(S.theme.value).ramps[mode];
  return (
    <div class="legend">
      <div class="seg track" role="radiogroup" aria-label="Colour papers by" style={track(COLOR_MODES, mode)}>
        {COLOR_MODES.map((k) => (
          <button key={k} role="radio" aria-checked={mode === k} aria-label={MODES[k].label} data-tip={MODES[k].label} data-tip-pos="bottom-start" data-mode={k} class={mode === k ? "on" : ""} onClick={() => setColorMode(k)}>
            <Icon name={k} />
          </button>
        ))}
      </div>
      {mode === "area" ? (
        <div class="groups" key={m.name}>
          {groups.map((g) => (
            <button
              key={g.id}
              class={`group${(mask >> g.slot) & 1 ? "" : " off"}`}
              aria-label={g.name}
              style={`--c:${S.slotColor(g.slot)}`}
              title={`${g.name}: ${m.areas.filter((a) => a.group === g.id).map((a) => a.name).join(", ")}. Click to hide or show; double-click to show only this.`}
              aria-pressed={!!((mask >> g.slot) & 1)}
              onClick={(e) => toggle(g.slot, e.detail >= 2 || e.altKey)}
            >
              <span class="gname">
                {twoLines(g.name).map((line, i) => (
                  <span key={i}>{line}</span>
                ))}
              </span>
            </button>
          ))}
          {/* always there, so the tabs keep their widths when it is needed */}
          <button
            class="group reset"
            aria-label="Show every area"
            data-tip="Show all"
            data-tip-pos="bottom"
            style={{ visibility: mask === 255 ? "hidden" : undefined }}
            tabIndex={mask === 255 ? -1 : 0}
            onClick={() => (S.mask.value = 255)}
          >
            <Icon name="reset" size={13} />
          </button>
        </div>
      ) : (
        <div class="groups">
          <div class="ramp-box" title={MODES[mode].hint}>
            <span>{MODES[mode].lo}</span>
            <span class="ramp" style={{ background: `linear-gradient(90deg, ${ramp.join(",")})` }} />
            <span>{MODES[mode].hi}</span>
            {MODES[mode].mid && <span class="mid">{MODES[mode].mid}</span>}
          </div>
        </div>
      )}
    </div>
  );
}

/** What is drawn besides the papers: the citation links, the titles, the names of the fields. */
function Flags() {
  const flag = (state: { value: boolean }, icon: string, label: string) => (
    <button
      class="flag"
      aria-pressed={state.value}
      aria-label={label}
      data-tip={`${state.value ? "Hide" : "Show"} ${label.toLowerCase()}`}
      data-tip-pos="bottom"
      onClick={() => (state.value = !state.value)}
    >
      <Icon name={icon} weight={1.45} />
    </button>
  );
  return (
    <div class="flags" role="group" aria-label="Map layers">
      {flag(S.showEdges, "links", "Citation links")}
      {flag(S.showLabels, "titles", "Paper titles")}
      {flag(S.showNames, "names", "Field names")}
    </div>
  );
}

/** What each arrangement puts left to right. */
const LENSES: Record<LensId, { label: string; short: string; guide: [string, string] }> = {
  field: { label: "Arrange by field", short: "field", guide: ["", ""] },
  cites: { label: "Arrange by citations", short: "citations", guide: ["Right", "is more cited. Zoom in for the less cited."] },
  now: { label: "Arrange by citations in the last 3 years", short: "cited lately", guide: ["Right", "is cited more lately, whatever its age."] },
  life: { label: "Arrange by lifespan: early burst to still rising", short: "lifespan", guide: ["Right", "is cited later in its life: still rising. Left: an early burst."] },
};

/** Choose how the map is arranged. Time stays put; left-to-right changes meaning. */
function LensSwitch() {
  const m = S.map.value;
  const ids = LENS_IDS.filter((id) => m?.hasLens(id));
  if (ids.length < 2) return null;
  const cur = S.lens.value;
  return (
    <div
      class="lens track"
      role="radiogroup"
      aria-label="Arrange papers"
      style={track(ids, cur)}
    >
      {ids.map((id) => (
        <button key={id} role="radio" aria-checked={cur === id} aria-label={LENSES[id].label} data-tip={LENSES[id].label} data-tip-pos="bottom" data-lens={id} class={cur === id ? "on" : ""} onClick={() => setLens(id)}>
          <Icon name={id} />
        </button>
      ))}
    </div>
  );
}

function Tooltip() {
  const h = S.hover.value;
  const map = S.map.value;
  const selected = S.selectedPid.value;
  const tip = useRef<HTMLDivElement>(null);
  const mode = S.mode.value;
  const lens = S.lens.value;
  const painted = S.activeStyle.value !== "original" && lens === "field" && mode === "area";
  // Measure the wrapped card before paint, outside the map's draw loop.
  useLayoutEffect(() => {
    const el = tip.current;
    if (!map || !el || !h) return;
    const { width: stageWidth, height: stageHeight } = el.parentElement!.getBoundingClientRect();
    const cover = paneCover(stageWidth, stageHeight);
    el.style.width = ""; // a previous paper may have used a narrower side column
    let { width, height } = el.getBoundingClientRect();
    // Clear the dot's full pointer target (12px beyond its rim) so the
    // card stays still as the mouse moves across the same paper.
    const gap = radius(h.cites, map.paperBoost()) + 14;
    const margin = 8;
    const right = stageWidth - cover.r - margin;
    const bottom = stageHeight - cover.b - margin;
    let x = h.sx + 12, y = h.sy + gap;
    if (y + height > bottom) {
      const toRight = right - h.sx - gap;
      const toLeft = h.sx - gap - margin;
      const room = Math.max(toRight, toLeft);
      // Try wrapping beside the paper before going above it. Keep enough
      // width for readable lines and check that the extra lines fit.
      if (width > room && room >= 180) {
        el.style.width = `${Math.floor(room)}px`;
        const wrapped = el.getBoundingClientRect();
        if (wrapped.height <= bottom - margin) ({ width, height } = wrapped);
        else el.style.width = "";
      }
      if (width <= room) {
        x = width <= toRight ? h.sx + gap : h.sx - gap - width;
        y = h.sy - height / 2;
      } else if (h.sy - margin > bottom - h.sy) {
        y = h.sy - gap - height;
      }
    }
    x = Math.max(margin, Math.min(right - width, x));
    y = Math.max(margin, Math.min(bottom - height, y));
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    map.setTip({ x0: x, y0: y, x1: x + width, y1: y + height });
    return () => map.setTip(null);
  }, [h, map, selected, mode, lens, painted, S.winTick.value, S.discoverOpen.value]);
  if (!h || (!h.byline && !h.title) || h.pid === selected) return null;
  let extra: string | null = null;
  if (mode === "halflife" && h.half !== 255 && h.year > 0)
    extra = `half of them in its first ${h.half || 1} of ${Math.max(1, S.meta.value!.lastYear + 1 - h.year)} years`;
  if (mode === "recent" && h.cites > 0 && h.year > 0) extra = `${Math.round((h.recent / 255) * 100)}% in the last 3 years`;
  if (mode === "pace" && h.year > 0) extra = `${fmt.compact(Math.round(h.cites / Math.max(1, S.meta.value!.lastYear + 1 - h.year)))} a year`;
  // otherwise, the number the arrangement is sorted by
  if (!extra && lens === "now" && h.cites > 0) extra = `${fmt.compact(Math.round((h.cites * h.recent) / 255))} in the last 3 years`;
  if (!extra && lens === "life" && h.half !== 255 && h.year > 0) extra = `half of them in its first ${h.half || 1} of ${Math.max(1, S.meta.value!.lastYear + 1 - h.year)} years`;
  return (
    <div class={painted ? "tip floating" : "tip"} ref={tip} role="tooltip">
      <div class="t">{h.title}</div>
      {(h.byline || h.year > 0) && <div class="m">{[h.byline, h.year || null].filter(Boolean).join(" · ")}</div>}
      <div class="s">
        <span>
          <b>{fmt.int(h.cites)}</b> citations
        </span>
        {extra && <span>· {extra}</span>}
      </div>
    </div>
  );
}

/** Things to do to the view: turn time over, zoom, change the theme, open the guide. */
function Tools() {
  const m = S.map.value;
  const tool = (icon: string, label: string, act: () => void, pressed?: boolean, pos = "bottom") => (
    <button class="tool" aria-label={label} data-tip={label} data-tip-pos={pos} aria-pressed={pressed} onClick={act}>
      <Icon name={icon} weight={icon === "plus" || icon === "minus" ? 1.6 : 1.4} />
    </button>
  );
  const dark = S.theme.value === "dark";
  const tide = S.mapStyle.value === "tide" && S.lens.value === "field" && S.mode.value === "area";
  return (
    <div class="tools">
      {tool("flip", "Flip time", () => m?.flipTime())}
      {tool("minus", "Zoom out", () => { S.touched.value = true; S.range.value = null; m?.zoomBy(1 / 1.8); })}
      {tool("plus", "Zoom in", () => { S.touched.value = true; S.range.value = null; m?.zoomBy(1.8); })}
      {tool("fit", "Whole map", () => { S.touched.value = false; S.range.value = null; m?.home(); })}
      <div class="map-look">
        <Select variant="style" label="Map style" value={S.mapStyle.value} options={STYLE_OPTIONS} onChange={setStyle} onPreview={previewStyle} />
        {tide && tool(S.flow.value ? "pause" : "play", S.flow.value ? "Pause flow" : "Play flow", () => (S.flow.value = !S.flow.value), undefined, "bottom-end")}
      </div>
      <InfoButton />
      {tool(dark ? "sun" : "moon", dark ? "Light theme" : "Dark theme", () => setTheme(dark ? "light" : "dark"), undefined, "bottom-end")}
    </div>
  );
}

/** Preview on entry only, so closing the guide wins over lingering hover or focus. */
function InfoButton() {
  const pinned = S.guide.value === "pinned";
  return (
    <div
      class={`info ${S.guide.value}`}
      onPointerEnter={(e) => {
        if (e.pointerType !== "touch" && S.guide.value === "closed") S.guide.value = "hover";
      }}
      onPointerLeave={() => {
        if (S.guide.value === "hover") S.guide.value = "closed";
      }}
      onFocusIn={(e) => {
        if (!pinned && (e.target as HTMLElement).matches(":focus-visible")) S.guide.value = "focus";
      }}
      onFocusOut={(e) => {
        if (S.guide.value === "focus" && !e.currentTarget.contains(e.relatedTarget as Node | null)) S.guide.value = "closed";
      }}
    >
      <button
        class="tool"
        aria-label="How to read this"
        aria-expanded={S.guide.value !== "closed"}
        aria-pressed={pinned}
        onClick={() => (S.guide.value = pinned ? "closed" : "pinned")}
      >
        <Icon name="info" weight={1.4} />
      </button>
      <About />
    </div>
  );
}

/** How to read the map, mostly in pictures: a panel that hangs under the info button. */
function About() {
  const m = S.meta.value!;
  const tide = S.activeStyle.value === "tide" && S.lens.value === "field" && S.mode.value === "area";
  const glow = themeOf(S.theme.value, S.activeStyle.value).halo > 0;
  const row = (glyph: preact.JSX.Element, head: string, rest: string) => (
    <li>
      <svg width="56" height="33" viewBox="0 0 44 26" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        {glyph}
      </svg>
      <span>
        <b>{head}</b> {rest}
      </span>
    </li>
  );
  const key = (k: string, what: string) => (
    <li>
      <span class="kbd">{k}</span> {what}
    </li>
  );
  return (
    <div class="about-pop" role="dialog" aria-label="How to read this map">
      <div class="about panel">
      <h2>Reading the map</h2>
      <ul class="about-list">
        {row(
          <>
            <circle cx="6" cy="15" r="2" fill="currentColor" stroke="none" />
            <circle cx="16" cy="14" r="4" fill="currentColor" stroke="none" />
            <circle cx="33" cy="13" r="9" fill="currentColor" stroke="none" />
          </>,
          "Each dot",
          "is a paper. Bigger dots have more citations.",
        )}
        {row(
          <>
            <circle cx="9" cy="13" r="5.500" fill="currentColor" fill-opacity="0.12" stroke-width="1.2" />
            {glow && <circle cx="33" cy="13" r="9.500" fill="currentColor" fill-opacity="0.16" stroke="none" />}
            <circle cx="33" cy="13" r="5.500" fill="currentColor" stroke="none" />
          </>,
          "Fuller dots",
          `are still cited at their usual pace. As citations slow, the center fades.${glow ? " A glow marks a rising citation rate." : ""}`,
        )}
        {row(
          <>
            <path d="M22 22V4M22 4l-4.500 4.500M22 4l4.500 4.500" />
            <path d="M6 22h6M6 15h4M6 8h6" opacity="0.5" />
          </>,
          "Up",
          "is newer. Recent decades get more room.",
        )}
        {S.lens.value !== "field" &&
          row(
            <>
              <path d="M5 13h33M38 13l-4.500-4.500M38 13l-4.500 4.500" />
              <circle cx="9" cy="13" r="1.500" fill="currentColor" stroke="none" />
              <circle cx="19" cy="13" r="3" fill="currentColor" stroke="none" />
            </>,
            LENSES[S.lens.value].guide[0],
            LENSES[S.lens.value].guide[1],
          )}
        {S.lens.value === "field" && row(
          <>
            <path d="M12 24C12 16 6 12 8 2h10c-2 9 6 14 6 22z" fill="var(--s3)" stroke="none" opacity="0.55" />
            <path d="M24 24c0-8-8-13-6-22h14c-1 8 4 14 4 22z" fill="var(--s7)" stroke="none" opacity="0.55" />
            <path d="M15.500 13h14M15.500 10.500v5M29.500 10.500v5" />
          </>,
          "Stream width",
          "shows the field's share of papers that year. Highly cited papers count for more.",
        )}
        {tide && row(
          <g stroke="var(--accent)">
            <path d="M3 9C11 1 16 17 24 9S36 10 41 8M3 16C11 8 16 24 24 16S36 17 41 15" />
          </g>,
          "Tide",
          "darkens toward earlier years. Use the button beside the style menu to pause or resume the current.",
        )}
        {S.lens.value === "field" && row(
          <>
            <path d="M4 24V2h11v22z" fill="var(--s1)" stroke="none" opacity="0.5" />
            <path d="M16.500 24V2h11v22z" fill="var(--s2)" stroke="none" opacity="0.5" />
            <path d="M29 24V2h11v22z" fill="var(--s6)" stroke="none" opacity="0.5" />
            <path d="M12 13h8M24 13h8" stroke-dasharray="1 3" />
          </>,
          "Side by side:",
          "fields that cite each other.",
        )}
        {row(
          <>
            <circle cx="30" cy="5" r="2.500" fill="currentColor" stroke="none" />
            <circle cx="13" cy="21" r="3.500" fill="currentColor" stroke="none" />
            <path d="M30 7.500C30 16 13 10 13 17.500" />
          </>,
          "Line",
          "a citation, from a paper down to what it cites.",
        )}
        {row(
          <>
            <path d="M9 3v20" />
            <path d="M6 5h3M6 10h3M6 15h3M6 20h3" opacity="0.5" />
            <rect x="9" y="8" width="29" height="9" rx="1.500" fill="currentColor" stroke="none" opacity="0.22" />
            <path d="M9 8h29M9 17h29" />
          </>,
          "Years:",
          "drag along them to zoom into a period; point at one to read it.",
        )}
      </ul>
      <p class="about-lenses">
        {LENS_IDS.filter((id) => S.map.value?.hasLens(id)).map((id) => (
          <span key={id} class={S.lens.value === id ? "on" : ""}>
            <Icon name={id} size={14} /> {LENSES[id].short}
          </span>
        ))}
      </p>
      <ul class="about-keys">
        {key("/", "search")}
        {key("+ −", "zoom")}
        {key("0", "whole map")}
        {key("Esc", "close")}
        {key("drag", "zoom to box")}
        {key("⇧ drag", "pan")}
        {key("⇧ scroll", "stretch time")}
        {key("2× click", "zoom in")}
        {key("[ ]", "map style")}
      </ul>
      <p class="about-foot">
        {fmt.int(m.papers)} papers · {fmt.int(m.edges)} citations ·{" "}
        <a href="https://openalex.org" target="_blank" rel="noreferrer">OpenAlex</a>, Oct 2026
      </p>
      </div>
    </div>
  );
}

/**
 * How many papers of the view have no dot. The map draws the most cited of
 * whatever is on screen; this is the rest, waiting further in.
 */
function Unseen() {
  const info = S.viewInfo.value;
  // it keeps its place in the bar when there is nothing to say (everything is drawn, or the papers are on the move)
  if (!info || !info.hidden) return <div class="unseen" style={{ visibility: "hidden" }} aria-hidden="true" />;
  return (
    <div
      class="unseen"
      tabIndex={0}
      data-tip={`${fmt.int(info.shown)} papers drawn. About ${fmt.int(info.hidden)} more in view have no dot: zoom in to see them.`}
      data-tip-pos="bottom"
    >
      {fmt.compact(info.hidden)} hidden
    </div>
  );
}

/** Jump to a stretch of time: all of it, or the last so many years. */
function TimeRange() {
  const m = S.meta.value!;
  const map = S.map.value;
  if (!S.viewInfo.value) return null;
  const active = !S.touched.value ? 0 : S.range.value;
  const go = (n: number) => {
    if (!map) return;
    if (!n) {
      S.touched.value = false;
      S.range.value = null;
      map.home();
    } else {
      S.touched.value = true;
      S.range.value = n;
      map.fitYears(m.lastYear + 1 - n, m.lastYear + 1);
    }
  };
  return (
    <div class="range track" role="group" aria-label="Time range" style={track(RANGES, active)}>
      {RANGES.map((n) => (
        <button key={n} class={active === n ? "on" : ""} aria-pressed={active === n} aria-label={n ? `The last ${n} years` : "All years"} onClick={() => go(n)}>
          {n ? `${n}y` : "All"}
        </button>
      ))}
    </div>
  );
}

export function App() {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    applyTokens();
  }, [S.theme.value, S.activeStyle.value]);

  // Load the map that is asked for: on arrival, and again whenever another is
  // chosen from the menu. The page stays; the new map fades in over the old.
  const root = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    let alive = true;
    Promise.all([api.meta(), api.bands()])
      .then(([meta, bands]) => {
        if (!alive || !host.current) return;
        const old = S.map.value;
        const oldRoot = root.current;
        const first = !old;
        if (!first) {
          // nothing of the old map carries over but the settings in the bar
          select(null);
          S.hover.value = null;
          S.mask.value = 255;
          S.range.value = null;
          S.touched.value = false;
        }
        S.meta.value = meta;
        S.bands.value = bands;
        const url = first ? readUrl() : null;
        // settings carried in a shared link
        if (url) {
          if (url.mode) S.mode.value = url.mode;
          if (url.mask !== null && url.mask > 0 && url.mask < 256) S.mask.value = url.mask;
          S.showEdges.value = url.edges;
          S.showLabels.value = url.labels;
          S.showNames.value = url.names;
        }
        const el = (root.current = document.createElement("div"));
        el.className = first ? "map" : "map arriving";
        host.current.appendChild(el);
        const m = new PapersMap(
          el,
          meta,
          bands,
          {
            hover: (h) => (S.hover.value = h),
            select: (pid) => select(pid),
            view: (info) => {
              S.viewInfo.value = info;
              syncUrl();
            },
            input: () => {
              S.touched.value = true;
              S.range.value = null;
            },
          },
          themeOf(S.theme.value, S.activeStyle.value),
          BASE,
        );
        if (old) {
          // the old map stands still under the new one while that fades in, then goes
          old.destroy();
          setTimeout(() => {
            oldRoot?.remove();
            old.release();
          }, 450);
        }
        document.title = `A map of ${meta.label.toLowerCase()} research`;
        if (first) api.maps().then((r) => (S.maps.value = r.maps)).catch(() => {});
        S.map.value = m;
        m.setPeekLoader((pid) => api.peek(pid));
        m.setFieldXLoader((pids) => api.fieldX(pids));
        const lens = url ? url.lens : S.lens.value === "field" ? null : S.lens.value;
        if (lens && m.hasLens(lens)) {
          S.lens.value = lens;
          setApiLens(lens);
          m.setLens(lens, null, false);
        } else {
          S.lens.value = "field";
          setApiLens("field");
        }
        if (url?.view) {
          S.touched.value = true; // a shared view must not be replaced by the home view
          m.setState(url.view);
        }
        if (url && url.pid !== null) select(url.pid, { fly: !url.view });
        else if (first && !url?.view && !url?.lens) m.playReveal(); // a fresh visit opens with the field filling in over time
        (window as any).__map = m;
      })
      .catch((e) => (S.fatal.value = String(e?.message ?? e)));
    return () => {
      alive = false;
    };
  }, [S.mapName.value]);
  useEffect(() => () => S.map.value?.destroy(), []);
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => { S.flow.value = !media.matches; };
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  // push option changes into the map
  useEffect(() => {
    syncUrl();
    S.map.value?.setOptions({ mode: S.mode.value, mask: S.mask.value, edges: S.showEdges.value, labels: S.showLabels.value, names: S.showNames.value, flow: S.flow.value });
  }, [S.map.value, S.mode.value, S.mask.value, S.showEdges.value, S.showLabels.value, S.showNames.value, S.flow.value]);

  // One panel at a time floats over the right of the map: a paper, or the lists.
  const pane = S.selectedPid.value !== null ? "detail" : S.discoverOpen.value ? "discover" : null;
  // picking a paper puts the guide away
  useEffect(() => {
    if (S.selectedPid.value !== null) S.guide.value = "closed";
  }, [S.selectedPid.value]);

  // layout that depends on the window size follows the window
  useEffect(() => {
    const onResize = () => (S.winTick.value += 1);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // The panel floats over the map and the map keeps its size and place under
  // it. Two things take notice: titles are not written under the panel, and a
  // paper the map is asked to show is brought clear of it (paneCover).
  const paneEl = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const m = S.map.value;
    if (!m) return;
    m.setAxisTop(22);
    m.setCover(() => paneCover(m.view.w, m.view.h));
    const el = paneEl.current;
    if (!el) {
      m.setObstacles([]);
      return;
    }
    // the panel is as tall as what it holds, which changes as a paper loads
    const mark = () => m.setObstacles([{ x0: el.offsetLeft, y0: el.offsetTop, x1: el.offsetLeft + el.offsetWidth, y1: el.offsetTop + el.offsetHeight }]);
    mark();
    const ro = new ResizeObserver(mark);
    ro.observe(el);
    return () => ro.disconnect();
  }, [S.map.value, pane, S.winTick.value]);

  // If the reader has not moved yet, the whole map stays fitted to the window.
  useEffect(() => {
    const m = S.map.value;
    if (!m) return;
    m.setInsets({ r: 0, b: 0, l: window.innerWidth <= 760 ? 44 : 64 });
    if (S.touched.value) return;
    // a frame later, when the map has taken its new size
    const id = requestAnimationFrame(() => !S.touched.value && m.home(true));
    return () => cancelAnimationFrame(id);
  }, [S.map.value, S.winTick.value]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement)?.tagName ?? "")) return;
      const m = S.map.value;
      if (!m || e.metaKey || e.ctrlKey) return;
      if (e.key === "Escape") {
        if (m.cancelRegion()) e.preventDefault();
        else if (S.guide.value !== "closed") S.guide.value = "closed";
        else select(null);
      }
      else if (e.key === "[" || e.key === "]") {
        const i = STYLE_IDS.indexOf(S.mapStyle.value);
        setStyle(STYLE_IDS[(i + (e.key === "]" ? 1 : -1) + STYLE_IDS.length) % STYLE_IDS.length]);
      }
      else if (e.key === "+" || e.key === "=") {
        S.range.value = null;
        S.touched.value = true;
        m.zoomBy(1.8);
      }
      else if (e.key === "-" || e.key === "_") {
        S.range.value = null;
        S.touched.value = true;
        m.zoomBy(1 / 1.8);
      }
      else if (e.key === "0" || e.key === "h") {
        S.touched.value = false;
        S.range.value = null;
        m.home();
      }
      else if (e.key.startsWith("Arrow")) {
        const d = 120;
        m.panBy(e.key === "ArrowLeft" ? d : e.key === "ArrowRight" ? -d : 0, e.key === "ArrowUp" ? d : e.key === "ArrowDown" ? -d : 0);
      } else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  if (S.fatal.value)
    return (
      <div class="error">
        <div>
          <h2>Could not load the map</h2>
          <p class="muted">{S.fatal.value}</p>
          <p class="muted">Is the data server running? Start it with <code>bun server/index.ts</code>.</p>
        </div>
      </div>
    );

  const ready = S.meta.value !== null;
  return (
    <div class="shell">
      {/* every control is in the bar; the map has the rest of the window, and a paper or the lists open as a panel over its right side */}
      <header class="topbar">
        {ready && (
          <>
            <div class="topbar-main">
              <div class="brand">
                {S.maps.value.length > 1 ? (
                  <Select
                    variant="bare"
                    label="Choose a map"
                    value={S.meta.value!.name}
                    options={S.maps.value.map((m) => ({ value: m.name, label: m.short ?? m.label }))}
                      onChange={switchMap}
                  />
                ) : (
                  <small>{S.meta.value!.short ?? S.meta.value!.label}</small>
                )}
              </div>
              <Search key={S.meta.value!.name} />
              <button
                class={`pill${S.discoverOpen.value && pane === "discover" ? " on" : ""}`}
                aria-pressed={pane === "discover"}
                aria-label="Discover the landmark papers"
                data-tip="Discover"
                data-tip-pos="bottom"
                onClick={() => {
                  // from the guide or a paper, the button brings the lists; from the lists, it puts them away
                  const show = pane !== "discover";
                  S.guide.value = "closed";
                  S.discoverOpen.value = show;
                  if (show) select(null);
                }}
              >
                <Icon name="discover" size={16} />
              </button>
              <LensSwitch />
              <span class="topbar-space" />
              <SizeKey />
              <Unseen />
              <Flags />
              <TimeRange />
              <Tools />
            </div>
            <Legend />
          </>
        )}
      </header>
      <main class="stage">
        <div class="map-host" ref={host} />
        {!ready && <div class="loading">Loading the map…</div>}
        {ready && <Tooltip />}
        {ready && pane && <div class="pane" ref={paneEl}>{pane === "detail" ? <Detail /> : <Discover key={S.meta.value!.name} />}</div>}
      </main>
    </div>
  );
}
