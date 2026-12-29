// Charts drawn on this computer. Each has a keyboard or table route to the same numbers.
import { html, useState, useRef, useEffect, useLayoutEffect, money, monthName, percent, day, priceDigits } from "/js/lib.js";
import * as LWC from "/vendor/lightweight-charts.js";

const point = (angle, r, c = 250) => [c + Math.sin(angle) * r, c - Math.cos(angle) * r];

function petalPath(length, half) {
  // A leaf shape pointing up from the middle, widest two thirds of the way out.
  const inner = 56, tip = Math.max(length, inner + 8), wide = inner + (tip - inner) * .62;
  const w = Math.tan(half) * wide;
  return `M250 ${250 - inner}C${250 - w * .7} ${250 - inner - (wide - inner) * .5} ${250 - w} ${250 - wide} 250 ${250 - tip}` +
    `C${250 + w} ${250 - wide} ${250 + w * .7} ${250 - inner - (wide - inner) * .5} 250 ${250 - inner}Z`;
}

/** One petal per category. Reaching the ring means the plan is used up; past it is overspending. */
export function Bloom({ rows, currency, spent, planned, elapsed, onPick }) {
  const first = useRef(true);
  const [hover, setHover] = useState(null);
  useEffect(() => { first.current = false; }, []);
  const RING = 186, LONGEST = 222, INNER = 56;
  const step = (Math.PI * 2) / rows.length;
  const reach = (ratio) => INNER + (RING - INNER) * Math.min(ratio, 1) + (LONGEST - RING) * Math.min(Math.max(ratio - 1, 0) / .6, 1);
  const shown = hover != null ? rows[hover] : null;
  const pace = INNER + (RING - INNER) * elapsed;
  return html`<svg class="bloom ${first.current ? "opening" : ""}" viewBox="-72 0 644 500" role="group"
      aria-label="Spending this month against plan, one petal per category">
    <circle cx="250" cy="250" r=${RING} fill="var(--sunk)" stroke="var(--line-strong)" stroke-width="1.5" />
    ${elapsed < 1 && html`<circle cx="250" cy="250" r=${pace} fill="none" stroke="var(--soft)" stroke-width="1.2" stroke-dasharray="2 5" />`}
    ${rows.map((r, i) => {
      const ratio = r.plan ? r.spent / r.plan : r.spent ? 2 : 0;
      const angle = step * i;
      return html`<g transform="rotate(${angle * 180 / Math.PI} 250 250)" key=${r.account_id}>
        ${r.spent > 0 && html`<path class="petal" d=${petalPath(reach(ratio), Math.min(step / 2 * 1.02, .42))} style="transform-origin:250px 250px;animation-delay:${i * 35}ms"
          fill=${ratio > 1.0001 ? "var(--peony)" : "var(--petal)"} fill-opacity="1"
          onMouseEnter=${() => setHover(i)} onMouseLeave=${() => setHover(null)} onClick=${() => onPick(r.account_id)}
        ><title>${r.name}: ${money(r.spent, currency)} of ${money(r.plan, currency)}</title></path>`}</g>`;
    })}
    ${rows.map((r, i) => {
      const angle = step * i, side = Math.sin(angle);
      const anchor = Math.abs(side) < .3 ? "middle" : side > 0 ? "start" : "end";
      const [px, y] = point(angle, 236);
      const x = px - (anchor === "start" ? 14 : anchor === "end" ? -14 : 0);
      const words = r.name.length > 12 ? r.name.split(/ (?=\S+$)/) : [r.name];
      return html`<text x=${x} y=${y + 5 - (words.length - 1) * 8} font-size="18" pointer-events="none" font-weight=${hover === i ? 600 : 400} text-anchor=${anchor}
        >${words.map((w, j) => html`<tspan x=${x} dy=${j ? 19 : 0}>${w}</tspan>`)}</text>`;
    })}
    <circle cx="250" cy="250" r="54" fill="var(--surface)" stroke="var(--line)" />
    <text x="250" y="250" text-anchor="middle" class="middle" style="font-size:${money(shown ? shown.spent : spent, currency, { whole: true }).length > 7 ? 21 : 28}px">
      ${money(shown ? shown.spent : spent, currency, { whole: true })}</text>
    <text x="250" y="272" text-anchor="middle" font-size="16">of ${money(shown ? shown.plan : planned, currency, { whole: true })}</text>
  </svg>`;
}

function useWidth(fallback = 600) {
  const ref = useRef();
  const [width, set] = useState(fallback);
  useLayoutEffect(() => {
    const watch = new ResizeObserver(([e]) => set(Math.max(e.contentRect.width, 120)));
    watch.observe(ref.current);
    return () => watch.disconnect();
  }, []);
  return [ref, width];
}

function ticks(low, high, count = 4) {
  if (high === low) { high += 1; }
  const rough = (high - low) / count, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= rough);
  const out = [];
  for (let v = Math.floor(low / step) * step; v <= high + step * .999; v += step) out.push(v);
  return out;
}

const short = (v, currency) => new Intl.NumberFormat(undefined, { style: "currency", currency, currencyDisplay: "narrowSymbol", notation: "compact", maximumFractionDigits: 1 }).format(v);

function Tip({ x, width, children }) {
  return html`<div style="position:absolute;top:0;${x > width / 2 ? `right:${width - x + 12}px` : `left:${x + 12}px`};background:var(--ink);color:var(--surface);
    padding:7px 11px;border-radius:7px;font-size:13px;pointer-events:none;white-space:nowrap;z-index:2">${children}</div>`;
}

/** A single quantity over time. */
export function Area({ rows, currency, height = 170, label }) {
  const [ref, width] = useWidth();
  const [at, setAt] = useState(null);
  const left = 54, bottom = 24, top = 10, right = 10;
  const values = rows.map((r) => r.value);
  const marks = ticks(Math.min(...values), Math.max(...values), 3);
  const low = marks[0], high = marks.at(-1);
  const x = (i) => left + (rows.length < 2 ? 0 : i * (width - left - right) / (rows.length - 1));
  const y = (v) => top + (high - v) / (high - low) * (height - top - bottom);
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i)} ${y(v)}`).join("");
  const every = Math.ceil(rows.length / Math.max(Math.floor(width / 85), 1));
  const move = (e) => {
    const px = e.clientX - ref.current.getBoundingClientRect().left;
    setAt(Math.max(0, Math.min(rows.length - 1, Math.round((px - left) / Math.max(width - left - right, 1) * (rows.length - 1)))));
  };
  const key = (e) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (by) { e.preventDefault(); setAt((a) => Math.max(0, Math.min(rows.length - 1, (a ?? rows.length - 1) + by))); }
  };
  return html`<div ref=${ref} style="position:relative" onPointerMove=${move} onPointerLeave=${() => setAt(null)}>
    <svg width=${width} height=${height} role="img" tabindex="0" onKeyDown=${key} onBlur=${() => setAt(null)} style="display:block"
      aria-label="${label}. From ${money(values[0], currency)} to ${money(values.at(-1), currency)}.">
      ${marks.map((m) => html`<g><line x1=${left} x2=${width - right} y1=${y(m)} y2=${y(m)} stroke="var(--line)" />
        <text x=${left - 8} y=${y(m) + 4} text-anchor="end" font-size="12" fill="var(--soft)">${short(m, currency)}</text></g>`)}
      <path d="${line}L${x(rows.length - 1)} ${y(low)}L${x(0)} ${y(low)}Z" fill="var(--accent)" fill-opacity=".09" />
      <path d=${line} fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round" />
      ${rows.map((r, i) => (rows.length - 1 - i) % every === 0 && html`<text x=${x(i)} y=${height - 5} font-size="12" fill="var(--soft)"
        text-anchor=${i === rows.length - 1 ? "end" : "middle"}>${monthName(r.date.slice(0, 7), "short")}</text>`)}
      ${at != null && html`<line x1=${x(at)} x2=${x(at)} y1=${top} y2=${height - bottom} stroke="var(--line-strong)" />
        <circle cx=${x(at)} cy=${y(values[at])} r="5" fill="var(--accent)" stroke="var(--surface)" stroke-width="2" />`}
    </svg>
    ${at != null && html`<${Tip} x=${x(at)} width=${width}><b>${money(values[at], currency)}</b><br />${day(rows[at].date)}<//>`}
  </div>`;
}

/** Income beside spending, by month. */
export function InOut({ rows, currency, height = 190 }) {
  const [ref, width] = useWidth();
  const [at, setAt] = useState(null);
  const left = 54, bottom = 24, top = 10;
  const marks = ticks(0, Math.max(...rows.flatMap((r) => [r.income, r.expense]), 1), 3);
  const high = marks.at(-1), band = (width - left) / rows.length, bar = Math.min(16, band / 2 - 3);
  const y = (v) => top + (high - Math.max(v, 0)) / high * (height - top - bottom);
  const column = (x, v, fill) => {
    const t = y(v), b = height - bottom, r = Math.min(4, bar / 2, b - t);
    return v > 0 ? html`<path d="M${x} ${b}V${t + r}Q${x} ${t} ${x + r} ${t}H${x + bar - r}Q${x + bar} ${t} ${x + bar} ${t + r}V${b}Z" fill=${fill} />` : null;
  };
  const every = Math.ceil(rows.length / Math.max(Math.floor(width / 48), 1));
  return html`<div>
    <p class="row small soft" style="margin-bottom:6px"><span><i class="key" style="background:var(--up)"></i>Income</span>
      <span><i class="key" style="background:var(--pollen)"></i>Spending</span></p>
    <div ref=${ref} style="position:relative" onPointerLeave=${() => setAt(null)}>
    <svg width=${width} height=${height} role="img" aria-label="Income and spending by month" style="display:block">
      ${marks.map((m) => html`<g><line x1=${left} x2=${width} y1=${y(m)} y2=${y(m)} stroke="var(--line)" />
        <text x=${left - 8} y=${y(m) + 4} text-anchor="end" font-size="12" fill="var(--soft)">${short(m, currency)}</text></g>`)}
      ${rows.map((r, i) => {
        const middle = left + band * (i + .5);
        return html`<g onPointerEnter=${() => setAt(i)} opacity=${at == null || at === i ? 1 : .45}>
          <rect x=${left + band * i} y="0" width=${band} height=${height} fill="transparent" />
          ${column(middle - bar - 1, r.income, "var(--up)")}${column(middle + 1, r.expense, "var(--pollen)")}
          ${(rows.length - 1 - i) % every === 0 && html`<text x=${middle} y=${height - 5} text-anchor="middle" font-size="12" fill="var(--soft)">${monthName(r.month, "short")}</text>`}</g>`;
      })}
    </svg>
    ${at != null && html`<${Tip} x=${left + band * (at + .5)} width=${width}><b>${monthName(rows[at].month)}</b><br />
      In ${money(rows[at].income, currency)}<br />Out ${money(rows[at].expense, currency)}<br />Saved ${money(rows[at].income - rows[at].expense, currency)}<//>`}
    </div></div>`;
}

export function Range({ low, high, value }) {
  const at = Math.max(0, Math.min(1, (value - low) / (high - low || 1))) * 100;
  return html`<div class="meter" style="height:5px"><b style="left:${at}%;background:var(--accent);width:3px"></b></div>`;
}

// Market charts ----------------------------------------------------------------------

const SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"];
export const seriesColor = (i) => SERIES[i];

function useChart(make, inputs) {
  const box = useRef();
  useEffect(() => {
    const css = getComputedStyle(box.current), v = (n) => css.getPropertyValue(n).trim();
    const chart = LWC.createChart(box.current, {
      autoSize: true,
      layout: { background: { color: "transparent" }, textColor: v("--soft"), fontFamily: v("--body"), fontSize: 12, attributionLogo: true,
        panes: { separatorColor: v("--line"), separatorHoverColor: v("--accent-wash") } },
      grid: { vertLines: { color: "transparent" }, horzLines: { color: v("--line") } },
      rightPriceScale: { borderColor: v("--line"), scaleMargins: { top: .2, bottom: .08 } }, timeScale: { borderColor: v("--line") },
      crosshair: { mode: LWC.CrosshairMode.Normal },
    });
    make(chart, v);
    return () => chart.remove();
  }, inputs);
  return box;
}

const pairs = (bars, values) => bars.map((b, i) => values[i] == null ? { time: b.time } : { time: b.time, value: values[i] });

export function PriceChart({ data, style, studies, onHover }) {
  const box = useChart((chart, v) => {
    const { bars, indicators: n } = data;
    const digits = priceDigits(bars.at(-1).close);
    const priceFormat = { type: "price", precision: digits, minMove: 10 ** -digits };
    const quiet = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, lineWidth: 1.5, priceFormat };
    const line = (values, color, extra = {}, pane = 0) => chart.addSeries(LWC.LineSeries, { ...quiet, color, ...extra }, pane).setData(pairs(bars, values));
    const main = style === "candles"
      ? chart.addSeries(LWC.CandlestickSeries, { upColor: v("--up"), downColor: v("--down"), wickUpColor: v("--up"), wickDownColor: v("--down"), borderVisible: false, priceFormat })
      : chart.addSeries(LWC.AreaSeries, { lineColor: v("--accent"), topColor: `${v("--accent")}38`, bottomColor: `${v("--accent")}00`, lineWidth: 2, priceFormat });
    main.setData(style === "candles" ? bars : bars.map((b) => ({ time: b.time, value: b.close })));
    if (studies.volume && bars.some((b) => b.volume)) {
      const volume = chart.addSeries(LWC.HistogramSeries, { priceScaleId: "volume", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
      volume.priceScale().applyOptions({ scaleMargins: { top: .82, bottom: 0 } });
      volume.setData(bars.map((b) => ({ time: b.time, value: b.volume, color: `${v(b.close >= b.open ? "--up" : "--down")}55` })));
    }
    if (studies.bands) { line(n.bollinger.upper, "#8fa8a0", { lineStyle: 2 }); line(n.bollinger.lower, "#8fa8a0", { lineStyle: 2 }); }
    if (studies.sma50) line(n.sma50, SERIES[0]);
    if (studies.sma200) line(n.sma200, SERIES[1]);
    let pane = 1;
    if (studies.rsi) {
      const s = chart.addSeries(LWC.LineSeries, { ...quiet, color: SERIES[2], lastValueVisible: true, priceFormat: { type: "price", precision: 0, minMove: 1 } }, pane++);
      s.setData(pairs(bars, n.rsi));
      for (const level of [30, 70]) s.createPriceLine({ price: level, color: v("--line-strong"), lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
    }
    if (studies.macd) {
      const h = chart.addSeries(LWC.HistogramSeries, { ...quiet, lastValueVisible: false }, pane);
      h.setData(bars.map((b, i) => n.macd.histogram[i] == null ? { time: b.time } : { time: b.time, value: n.macd.histogram[i], color: `${v(n.macd.histogram[i] >= 0 ? "--up" : "--down")}88` }));
      line(n.macd.line, SERIES[0], {}, pane);
      line(n.macd.signal, SERIES[1], {}, pane);
      pane++;
    }
    chart.panes().forEach((p, i) => p.setStretchFactor(i ? 1 : 4));
    chart.timeScale().applyOptions({ timeVisible: data.interval.endsWith("m") });
    chart.timeScale().fitContent();
    const index = new Map(bars.map((b, i) => [b.time, i]));
    chart.subscribeCrosshairMove((e) => onHover(e.time != null ? index.get(e.time) ?? null : null));
  }, [data, style, JSON.stringify(studies)]);
  return html`<div class="canvas" ref=${box}></div>`;
}

export function LinesChart({ times, lines }) {
  const box = useChart((chart) => {
    lines.forEach((l, i) => {
      chart.addSeries(LWC.LineSeries, { color: seriesColor(i), lineWidth: 2, priceLineVisible: false, title: l.name,
        priceFormat: { type: "custom", formatter: (x) => percent(x, 1) } }).setData(times.map((time, j) => ({ time, value: l.values[j] })));
    });
    chart.timeScale().fitContent();
  }, [times, lines]);
  return html`<div class="canvas" ref=${box}></div>`;
}
