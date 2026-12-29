// The market side: a command line and up to four panels.
import { html, useState, useEffect, useRef, useMemo, api, changed, toast, useApi, useAction, money, number, percent, compact, price, shares, tone, arrow, day, clock, YahooNotice } from "/js/lib.js";
import { PriceChart, LinesChart, Range, Area, seriesColor } from "/js/charts.js";

const enc = encodeURIComponent;

// code: [name, what it shows, how many securities it takes (0, 1 or many)]
export const FUNCTIONS = {
  GP: ["Price chart", "Candles, moving averages, RSI and MACD", 1], TREND: ["Trend reading", "What the price history says, in plain words", 1],
  DES: ["Description", "What the company does and its key figures", 1], FA: ["Financial statements", "Income, balance sheet and cash flow", 1],
  CN: ["News", "Latest headlines for a security", 1], ANR: ["Analyst views", "Ratings and price targets", 1], OMON: ["Options", "Calls and puts by expiry", 1],
  DVD: ["Dividends", "Payment history", 1], HDS: ["Holders", "Largest institutions", 1], HP: ["Price history", "Daily prices as a table", 1],
  COMP: ["Compare", "Returns side by side, for example FERN LUMA COMP", 2], CORR: ["Correlation", "How closely securities move together", 2],
  WEI: ["World indices", "Stock markets by region", 0], SECT: ["Sectors", "Which parts of the market are moving", 0], MOST: ["Movers", "Largest gains, losses and volume", 0],
  FXC: ["Currencies", "Cross rates", 0], CMDTY: ["Commodities", "Metals, energy and crops", 0], CRYP: ["Crypto", "Coins", 0], RATE: ["Yields", "Government bond yields", 0],
  W: ["Watchlist", "Securities you follow", 0], ALRT: ["Alerts", "Tell me when a price is reached", 0], PORT: ["My portfolio", "Your own holdings, from your accounts", 0],
  HELP: ["All functions", "Everything you can type", 0],
};
const takes = (fn) => FUNCTIONS[fn][2];
const START = [["GP", 0], ["TREND", 0], ["WEI", null], ["PORT", null]];

/** Turn typed text into {fn, symbols}. A leading $ forces a word to be read as a ticker. */
export function parse(text, current) {
  const words = text.trim().toUpperCase().split(/[\s,]+/).filter(Boolean);
  if (!words.length) return null;
  let fn = null;
  if (FUNCTIONS[words.at(-1)]) fn = words.pop();
  else if (FUNCTIONS[words[0]]) fn = words.shift();
  const symbols = words.map((w) => w.replace(/^\$/, ""));
  if (!fn) fn = symbols.length > 1 ? "COMP" : takes(current.fn) === 1 ? current.fn : "GP";
  return { fn, symbols };
}

const load = (source) => { try { return JSON.parse(localStorage.getItem(`openbloom.terminal.${source}`)); } catch { return null; } };

export function Terminal({ status, switcher, end }) {
  const { market } = status;
  if (market.source === "off") return html`<div class="shell night terminal"><header class="top"><${Brand} />${switcher}<span class="push"></span>${end}</header><span></span><${MarketOff} /></div>`;
  return html`<${Desk} key=${market.source} status=${status} switcher=${switcher} end=${end} />`;
}

export const Brand = () => html`<a class="brand" href="#/overview" style="color:inherit;text-decoration:none"><img src="/icon.svg" alt="" /><span>OpenBloom</span></a>`;

export function MarketOff() {
  const on = useAction(async () => { await api("/settings", { market_source: "yahoo" }); changed(); });
  return html`<div class="nothing" style="padding:9vh 24px;margin:0 auto"><h1>Turn on market data</h1><p>The Terminal needs prices from the internet. This is the only thing OpenBloom ever fetches, and it stays off until you choose otherwise.</p>
    <p class="soft"><${YahooNotice} /></p>${on.error && html`<p class="problem">${on.error.message}</p>`}
    <div class="row wrap"><button class="button main" disabled=${on.busy} onClick=${() => on.run()}>Turn on Yahoo Finance</button><button class="button" onClick=${async () => { await api("/demo", { on: true }); changed(); }}>Look at the demo market instead</button></div></div>`;
}

function Desk({ status, switcher, end }) {
  const { market } = status;
  const [desk, setDesk] = useState(() => {
    const saved = load(market.source);
    const panels = START.map(([fn, i], n) => {
      const p = saved?.panels?.[n];
      return p && FUNCTIONS[p.fn] && Array.isArray(p.symbols) ? { ...p, back: [] } : { fn, symbols: i != null ? [market.defaults[i]] : [], linked: true, back: [] };
    });
    return { panels, count: [1, 2, 4].includes(saved?.count) ? saved.count : 4, active: 0 };
  });
  const input = useRef();
  useEffect(() => { try { localStorage.setItem(`openbloom.terminal.${market.source}`, JSON.stringify({ count: desk.count, panels: desk.panels.map(({ back, ...p }) => p) })); } catch { /* storage is optional */ } }, [desk]);
  useEffect(() => {
    const key = (e) => {
      const typing = /INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName);
      if ((e.key === "/" && !typing) || (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey))) { e.preventDefault(); input.current?.focus(); input.current?.select(); }
      if (e.altKey && /^Digit[1-4]$/.test(e.code)) { e.preventDefault(); setDesk((d) => ({ ...d, active: Math.min(Number(e.code[5]) - 1, d.count - 1) })); }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  const open = (i, next) => setDesk((d) => {
    const old = d.panels[i];
    let symbols = next.symbols ?? [];
    if (takes(next.fn) >= 1 && !symbols.length) symbols = old.symbols.length ? old.symbols : d.panels.find((p) => p.symbols.length)?.symbols ?? [market.defaults[0]];
    if (takes(next.fn) === 1) symbols = symbols.slice(0, 1);
    if (takes(next.fn) === 2 && symbols.length < 2) symbols = [...new Set([...symbols, ...market.defaults])].slice(0, 3);
    if (takes(next.fn) === 0) symbols = old.symbols;
    const moved = takes(next.fn) === 1 && symbols[0] !== old.symbols[0];
    return { ...d, active: i, panels: d.panels.map((p, j) => {
      if (j === i) return { ...p, fn: next.fn, symbols, back: [...p.back, { fn: p.fn, symbols: p.symbols }].slice(-20) };
      return moved && old.linked && p.linked && takes(p.fn) === 1 ? { ...p, symbols } : p;
    }) };
  });
  const run = (text) => { const next = parse(text, desk.panels[desk.active]); if (next) open(desk.active, next); };
  return html`<div class="shell night terminal">
    <header class="top"><${Brand} />${switcher}<${CommandLine} inputRef=${input} run=${run} current=${desk.panels[desk.active]} />
      <div class="segments hide-small" role="group" aria-label="Panels">${[1, 2, 4].map((n) => html`<button aria-pressed=${desk.count === n} aria-label="${n} ${n > 1 ? "panels" : "panel"}" style="padding:4px 10px"
        onClick=${() => setDesk({ ...desk, count: n, active: Math.min(desk.active, n - 1) })}>${n}</button>`)}</div>${end}</header>
    <${Tape} open=${(s) => open(desk.active, { fn: takes(desk.panels[desk.active].fn) === 1 ? desk.panels[desk.active].fn : "GP", symbols: [s] })} />
    <main class="panels n${desk.count}">${desk.panels.slice(0, desk.count).map((p, i) => html`<${Panel} key=${i} panel=${p} index=${i} active=${desk.active === i && desk.count > 1} status=${status}
      focus=${() => desk.active !== i && setDesk({ ...desk, active: i })} open=${(fn, symbols) => open(i, { fn, symbols })}
      link=${() => setDesk({ ...desk, panels: desk.panels.map((q, j) => j === i ? { ...q, linked: !q.linked } : q) })}
      back=${() => setDesk({ ...desk, panels: desk.panels.map((q, j) => j === i ? { ...q, ...q.back.at(-1), back: q.back.slice(0, -1) } : q) })} />`)}</main></div>`;
}

function CommandLine({ inputRef, run, current }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState([]);
  const [at, setAt] = useState(-1);
  const [open, setOpen] = useState(false);
  const words = text.trimStart().toUpperCase().split(/\s+/);
  const last = words.at(-1);
  useEffect(() => {
    if (words.length > 1 || last.length < 2) { setFound([]); return; }
    let live = true;
    const timer = setTimeout(() => api(`/market/search?q=${enc(text.trim())}`).then((r) => live && setFound(r.rows.slice(0, 6)), () => live && setFound([])), 250);
    return () => { live = false; clearTimeout(timer); };
  }, [text]);
  const symbol = words.length > 1 && !FUNCTIONS[words[0]] ? words.slice(0, -1).join(" ") : "";
  const functions = Object.entries(FUNCTIONS).filter(([code, f]) => !last ? true : code.startsWith(last) || (last.length > 2 && f[0].toUpperCase().includes(last))).filter(([, f]) => !symbol || f[2]);
  const items = [
    ...found.map((s) => ({ code: s.symbol, name: s.name, side: s.exchange || s.type, text: s.symbol, then: true })),
    ...functions.map(([code, f]) => ({ code, name: f[0], side: f[1], text: symbol ? `${symbol} ${code}` : code })),
  ].slice(0, 26);
  const pick = (item) => { if (item.then) { setText(`${item.text} `); setAt(-1); inputRef.current.focus(); } else finish(item.text); };
  const finish = (value) => { run(value); setText(""); setAt(-1); setOpen(false); inputRef.current.blur(); };
  const key = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setOpen(true); setAt((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + items.length + 1) % (items.length + 1) === items.length ? -1 : (a + (e.key === "ArrowDown" ? 1 : -1) + items.length + 1) % (items.length + 1)); }
    else if (e.key === "Enter") { e.preventDefault(); if (at >= 0 && items[at]) pick(items[at]); else if (text.trim()) finish(text); }
    else if (e.key === "Tab" && items[Math.max(at, 0)] && text) { e.preventDefault(); setText(`${items[Math.max(at, 0)].text} `); setAt(-1); }
    else if (e.key === "Escape") { setOpen(false); inputRef.current.blur(); }
  };
  return html`<div class="command" role="search"><input ref=${inputRef} value=${text} spellcheck="false" autocomplete="off" role="combobox" aria-expanded=${open} aria-controls="suggestions" aria-label="Command"
      aria-activedescendant=${at >= 0 ? `s${at}` : null} placeholder="Type a ticker and a function, such as ${current.symbols[0] ?? "FERN"} DES. Press / to start."
      onInput=${(e) => { setText(e.target.value); setOpen(true); setAt(-1); }} onKeyDown=${key} onFocus=${() => setOpen(true)} onBlur=${() => setTimeout(() => setOpen(false), 120)} />
    ${open && items.length > 0 && html`<ul class="suggest" id="suggestions" role="listbox">${items.map((item, i) => html`<li id="s${i}" role="option" aria-selected=${i === at} onMouseDown=${(e) => { e.preventDefault(); pick(item); }}>
      <b>${item.code}</b><span>${item.name}</span><span class="soft">${item.side}</span></li>`)}</ul>`}</div>`;
}

function Tape({ open }) {
  const { data } = useApi("/market/watchlist", { every: 60000 });
  return html`<div class="tape" aria-label="Watchlist">${data?.quotes?.map((q) => html`<button class="plain" onClick=${() => open(q.symbol)}><b>${q.symbol}</b><span>${price(q.price)}</span><span class=${tone(q.change_pct)}>${percent(q.change_pct)}</span></button>`)}
    ${data && !data.symbols.length && html`<span class="soft">Your watchlist runs along here. Type W to add to it.</span>`}</div>`;
}

const FITTED = new Set(["GP", "COMP"]);
function Panel({ panel, index, active, status, focus, open, link, back }) {
  const { fn, symbols } = panel;
  const View = VIEWS[fn];
  const n = takes(fn);
  return html`<section class="panel ${active ? "active" : ""}" aria-label="Panel ${index + 1}: ${FUNCTIONS[fn][0]}" onPointerDown=${focus} onFocusIn=${focus}>
    <header><h2>${n > 0 && html`<b>${symbols.join(" ")}</b>`}${FUNCTIONS[fn][0]}</h2>
      ${status.market.simulated && fn !== "HELP" && html`<span class="small soft nowrap">simulated</span>`}
      <span class="push row" style="gap:2px">${panel.back.length > 0 && html`<button class="icon" title="Back" aria-label="Back" onClick=${back}>‹</button>`}
        ${n === 1 && html`<button class="icon small" aria-pressed=${panel.linked} title="Linked panels follow the same security" onClick=${link}>${panel.linked ? "Linked" : "Link"}</button>
          <select class="icon small" style="width:auto;border:0;min-height:0" aria-label="Function" value=${fn} onChange=${(e) => open(e.target.value, symbols)}>${Object.entries(FUNCTIONS).filter(([, f]) => f[2] === 1).map(([c, f]) => html`<option value=${c} selected=${c === fn}>${c} ${f[0]}</option>`)}</select>`}</span></header>
    <div class="panel-body ${FITTED.has(fn) ? "fit" : ""}"><${View} key=${`${fn}${symbols.join()}`} symbol=${symbols[0]} symbols=${symbols} open=${open} status=${status} /></div></section>`;
}

/** Shows waiting and failure states, then the view. */
function Get({ path, every, children }) {
  const { data, error, loading, reload } = useApi(path, { every });
  if (data) return children(data, reload);
  if (loading) return html`<p class="nothing soft">Loading…</p>`;
  return html`<div class="nothing"><p>${error?.message}</p>${error?.kind !== "unsupported" && html`<button class="button tiny" onClick=${reload}>Try again</button>`}</div>`;
}

const Change = ({ value, pct }) => html`<span class=${tone(pct ?? value)}><span aria-hidden="true">${arrow(pct ?? value)}</span> ${value != null ? `${number(value, 2, true)} ` : ""}${percent(pct)}</span>`;

const VIEWS = {
  GP({ symbol }) {
    const [period, setPeriod] = useState("1y");
    const [style, setStyle] = useState("candles");
    const [studies, setStudies] = useState({ sma50: true, sma200: true, bands: false, rsi: false, macd: false, volume: true });
    const [at, setAt] = useState(null);
    const flip = (k) => setStudies({ ...studies, [k]: !studies[k] });
    return html`<div class="tools">${["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y"].map((p) => html`<button class="icon" aria-pressed=${p === period} onClick=${() => setPeriod(p)}>${p}</button>`)}<span class="gap"></span>
        <button class="icon" aria-pressed=${style === "candles"} onClick=${() => setStyle(style === "candles" ? "line" : "candles")}>Candles</button>
        ${[["sma50", "50 avg"], ["sma200", "200 avg"], ["bands", "Bands"], ["rsi", "RSI"], ["macd", "MACD"], ["volume", "Volume"]].map(([k, l]) => html`<button class="icon" aria-pressed=${studies[k]} onClick=${() => flip(k)}>${l}</button>`)}</div>
      <div class="chart"><${Get} path="/market/history/${enc(symbol)}?period=${period}" every=${60000}>${(d) => {
        const i = at != null && at < d.bars.length ? at : d.bars.length - 1, b = d.bars[i], n = d.indicators;
        const unit = { "1d": "day", "1wk": "week", "1mo": "month" }[d.interval] ?? "bar";
        return html`<div class="legend"><span>${d.interval.endsWith("m") ? clock(b.time) : day(new Date(b.time * 1000).toISOString().slice(0, 10))}</span><span>Open ${price(b.open)}</span><span>High ${price(b.high)}</span><span>Low ${price(b.low)}</span><b>Close ${price(b.close)}</b>
            ${studies.sma50 && n.sma50[i] != null && html`<span><i style="background:${seriesColor(0)}"></i>50-${unit} ${price(n.sma50[i])}</span>`}${studies.sma200 && n.sma200[i] != null && html`<span><i style="background:${seriesColor(1)}"></i>200-${unit} ${price(n.sma200[i])}</span>`}
            ${studies.rsi && n.rsi[i] != null && html`<span><i style="background:${seriesColor(2)}"></i>RSI ${number(n.rsi[i], 0)}</span>`}${studies.macd && n.macd.line[i] != null && html`<span>MACD ${number(n.macd.line[i])}</span>`}</div>
          <${PriceChart} data=${d} style=${style} studies=${studies} onHover=${setAt} />`;
      }}<//></div>`;
  },

  TREND({ symbol, open }) {
    const test = {
      above_50: ["Price is above its 50-day average", "Price is below its 50-day average"], "50_above_200": ["50-day average is above the 200-day", "50-day average is below the 200-day"],
      "200_rising": ["200-day average is rising", "200-day average is falling"], six_months: ["Price is up over six months", "Price is down over six months"],
    };
    const verdict = { up: "Upward trend", down: "Downward trend", mixed: "No clear trend", too_short: "Too little history to call a trend" };
    const say = (n) => ({
      rsi: () => n.value == null ? null : `Recent buying pressure is ${{ high: "unusually strong", low: "unusually weak", middle: "in its normal range" }[n.state]}: RSI is ${number(n.value, 0)} on a scale of 0 to 100.`,
      volatility: () => n.value == null ? null : `Prices have been swinging at a yearly rate of ${percent(n.value * 100, 0, false)} lately, against ${percent(n.usual * 100, 0, false)} over the past year.`,
      drawdown: () => n.value > -.005 ? "It is at or near its highest close of the past year." : `It is ${percent(-n.value * 100, 1, false)} below its highest close of the past year. The deepest fall in that time was ${percent(-n.worst * 100, 1, false)}.`,
      cross: () => `The 50-day average moved ${n.state} the 200-day average ${n.days ? `${n.days} trading ${n.days === 1 ? "day" : "days"} ago` : "today"}.`,
    }[n.id]());
    return html`<${Get} path="/market/trend/${enc(symbol)}">${(d) => html`<div class="stack" style="gap:12px;max-width:640px">
      <p class="verdict">${verdict[d.label]}</p>
      ${d.tests.length > 0 && html`<ul class="tests">${d.tests.map((t) => html`<li><span class=${t.pass ? "up" : "down"} aria-hidden="true">${t.pass ? "▲" : "▼"}</span><span>${test[t.id][t.pass ? 0 : 1]}</span><span class="num">${percent(t.value * 100, 1)}</span></li>`)}</ul>`}
      ${d.notes.map(say).filter(Boolean).map((t) => html`<p>${t}</p>`)}
      <p class="small soft">This describes past prices up to ${day(new Date(d.as_of * 1000).toISOString().slice(0, 10))}. It does not predict what comes next and is not advice. <button class="plain link" onClick=${() => open("GP", [symbol])}>See the chart</button></p></div>`}<//>`;
  },

  DES({ symbol, open }) {
    return html`<${Get} path="/market/quotes?symbols=${enc(symbol)}" every=${60000}>${({ quotes: [q] }) => html`<div class="stack" style="gap:10px">
      <div><p class="soft">${q.name}</p><p class="quote"><b>${price(q.price)}</b> <span>${q.currency}</span><${Change} value=${q.change} pct=${q.change_pct} /><span class="small soft">${clock(q.time)}${q.exchange ? `, ${q.exchange}` : ""}</span></p>
        ${q.year_low != null && html`<div class="row small" style="margin-top:6px"><span>${price(q.year_low)}</span><div style="flex:1"><${Range} low=${q.year_low} high=${q.year_high} value=${q.price} /></div><span>${price(q.year_high)}</span><span class="soft">52-week range</span></div>`}</div>
      <div class="row wrap" style="gap:6px"><button class="button tiny" onClick=${async () => { await api(`/market/watchlist/${enc(symbol)}`, null, "PUT"); changed(); toast(`${symbol} is on your watchlist`); }}>Watch</button>
        ${["GP", "FA", "CN", "TREND"].map((f) => html`<button class="button tiny" onClick=${() => open(f, [symbol])}>${FUNCTIONS[f][0]}</button>`)}</div>
      <${Get} path="/market/profile/${enc(symbol)}">${(p) => { const f = p.facts, pct = (v) => v == null ? null : percent(v * 100, 1, false); const fc = p.financial_currency && p.financial_currency !== p.currency ? ` ${p.financial_currency}` : "";
        const rows = [["Market value", f.market_cap && compact(f.market_cap)], ["Price to earnings", f.pe && number(f.pe, 1)], ["On next year’s earnings", f.forward_pe && number(f.forward_pe, 1)], ["Earnings per share", f.eps && number(f.eps)], ["Price to sales", f.price_to_sales && number(f.price_to_sales, 1)],
          ["Price to book", f.price_to_book && number(f.price_to_book, 1)], ["Dividend yield", f.dividend_rate && percent(f.dividend_rate / q.price * 100, 2, false)], ["Moves with the market (beta)", f.beta && number(f.beta)], ["Revenue", f.revenue && compact(f.revenue) + fc], ["Revenue growth", pct(f.revenue_growth)],
          ["Profit margin", pct(f.profit_margin)], ["Return on equity", pct(f.return_on_equity)], ["Free cash flow", f.free_cash_flow && compact(f.free_cash_flow) + fc], ["Cash", f.cash && compact(f.cash) + fc], ["Debt", f.debt && compact(f.debt) + fc], ["Yearly fund fee", f.expense_ratio && percent(f.expense_ratio, 2, false)], ["Employees", p.employees && number(p.employees, 0)]].filter(([, v]) => v);
        return html`<dl class="facts">${rows.map(([k, v]) => html`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>
          ${(p.sector || p.country) && html`<p class="soft">${[p.sector, p.industry !== p.sector && p.industry, p.country].filter(Boolean).join(", ")}</p>`}<p style="max-width:75ch">${p.summary}</p>`; }}<//></div>`}<//>`;
  },

  FA({ symbol }) {
    const [statement, setStatement] = useState("income");
    const [quarterly, setQuarterly] = useState(false);
    return html`<div class="tools" style="padding:0 0 6px">${[["income", "Income"], ["balance", "Balance sheet"], ["cash", "Cash flow"]].map(([k, l]) => html`<button class="icon" aria-pressed=${k === statement} onClick=${() => setStatement(k)}>${l}</button>`)}<span class="gap"></span>
        ${[[false, "Yearly"], [true, "Quarterly"]].map(([k, l]) => html`<button class="icon" aria-pressed=${k === quarterly} onClick=${() => setQuarterly(k)}>${l}</button>`)}</div>
      <${Get} path="/market/financials/${enc(symbol)}?statement=${statement}&quarterly=${quarterly}">${(d) => html`<table><thead><tr><th>Line</th>${d.periods.map((p) => html`<th class="num">${p.slice(0, 7)}</th>`)}</tr></thead><tbody>${d.rows.map((r) => html`<tr><td>${r.name}</td>${r.values.map((v) =>
        html`<td class="num ${v < 0 ? "down" : ""}">${v == null ? "–" : Math.abs(v) < 1000 ? number(v) : compact(v)}</td>`)}</tr>`)}</tbody></table>`}<//>`;
  },

  CN({ symbol }) {
    return html`<${Get} path="/market/news/${enc(symbol)}" every=${300000}>${({ rows }) => rows.length ? rows.map((n) => html`<article class="story">${n.url ? html`<a href=${n.url} target="_blank" rel="noopener noreferrer">${n.title}</a>` : html`<b>${n.title}</b>`}
      <span class="small soft">${[n.publisher, n.time && clock(n.time)].filter(Boolean).join(", ")}</span>${n.summary && html`<span class="small">${n.summary}</span>`}</article>`) : html`<p class="nothing">No recent headlines for ${symbol}.</p>`}<//>`;
  },

  ANR({ symbol }) {
    const names = [["strong_buy", "Strong buy", "var(--up)", 1], ["buy", "Buy", "var(--up)", .6], ["hold", "Hold", "var(--soft)", .6], ["sell", "Sell", "var(--down)", .6], ["strong_sell", "Strong sell", "var(--down)", 1]];
    return html`<${Get} path="/market/analysts/${enc(symbol)}">${({ targets: t, trend }) => { const now = trend[0]; const total = now ? names.reduce((s, [k]) => s + now[k], 0) : 0;
      return html`<div class="stack" style="gap:14px;max-width:640px">${t.mean != null && html`<div><p class="quote"><b>${price(t.mean)}</b><span>average target${t.current ? html`, <span class=${tone(t.mean - t.current)}>${percent((t.mean / t.current - 1) * 100, 1)}</span> from ${price(t.current)}` : ""}</span></p>
          ${t.low != null && html`<div class="row small" style="margin-top:8px"><span>${price(t.low)}</span><div style="flex:1"><${Range} low=${t.low} high=${t.high} value=${t.current} /></div><span>${price(t.high)}</span></div><p class="small soft">Lowest to highest target. The mark is today’s price.</p>`}</div>`}
        ${total > 0 && html`<table><tbody>${names.map(([k, l, c, o]) => html`<tr><td style="width:90px">${l}</td><td><div style="height:12px;border-radius:0 4px 4px 0;width:${now[k] / total * 100}%;background:${c};opacity:${o};min-width:${now[k] ? 3 : 0}px"></div></td><td class="num">${now[k]}</td></tr>`)}</tbody></table>`}
        <p class="small soft">These are opinions of outside analysts, not OpenBloom’s.</p></div>`; }}<//>`;
  },

  OMON({ symbol }) {
    const [expiry, setExpiry] = useState("");
    return html`<${Get} path="/market/options/${enc(symbol)}${expiry ? `?expiry=${expiry}` : ""}">${(d) => { const strikes = [...new Set([...d.calls, ...d.puts].map((o) => o.strike))].sort((a, b) => a - b);
      const near = d.underlying ? strikes.reduce((b, s, i) => Math.abs(s - d.underlying) < Math.abs(strikes[b] - d.underlying) ? i : b, 0) : 0;
      const shown = strikes.slice(Math.max(0, near - 15), near + 16), of = (side) => new Map(side.map((o) => [o.strike, o])), calls = of(d.calls), puts = of(d.puts);
      const cells = (o) => o ? html`<td class="num">${number(o.bid)}</td><td class="num">${number(o.ask)}</td><td class="num">${o.iv ? percent(o.iv * 100, 0, false) : "–"}</td><td class="num soft">${o.open_interest != null ? compact(o.open_interest) : "–"}</td>` : html`<td colspan="4"></td>`;
      return html`<div class="tools" style="padding:0 0 6px"><label>Expiry <select style="width:auto;min-height:30px;padding:2px 8px" value=${d.expiry} onChange=${(e) => setExpiry(e.target.value)}>${d.expiries.map((x) => html`<option value=${x} selected=${x === d.expiry}>${day(x)}</option>`)}</select></label>${d.underlying && html`<span class="soft">Share price ${price(d.underlying)}</span>`}</div>
        <table><thead><tr><th class="num">Call bid</th><th class="num">Ask</th><th class="num">Volatility</th><th class="num">Open</th><th class="num">Strike</th><th class="num">Put bid</th><th class="num">Ask</th><th class="num">Volatility</th><th class="num">Open</th></tr></thead>
        <tbody>${shown.map((s) => html`<tr style=${s === strikes[near] ? "background:var(--accent-wash)" : ""}>${cells(calls.get(s))}<td class="num"><b>${number(s)}</b></td>${cells(puts.get(s))}</tr>`)}</tbody></table>`; }}<//>`;
  },

  DVD({ symbol }) {
    return html`<${Get} path="/market/dividends/${enc(symbol)}">${({ payments, currency }) => { if (!payments.length) return html`<p class="nothing">${symbol} has not paid a dividend.</p>`;
      const years = {}; payments.forEach((p) => { years[p.date.slice(0, 4)] = (years[p.date.slice(0, 4)] ?? 0) + p.amount; }); const rows = Object.entries(years).slice(-10), top = Math.max(...rows.map((r) => r[1]));
      return html`<h3 style="margin-bottom:6px">Paid per share, by year, in ${currency}</h3><table><tbody>${rows.map(([y, v]) => html`<tr><td style="width:56px">${y}</td><td><div style="height:12px;border-radius:0 4px 4px 0;background:var(--accent);width:${v / top * 100}%"></div></td><td class="num">${number(v, 3)}</td></tr>`)}</tbody></table>
        <h3 style="margin:14px 0 4px">Latest payments</h3><table><tbody>${payments.slice(-12).reverse().map((p) => html`<tr><td>${day(p.date)}</td><td class="num">${number(p.amount, 3)}</td></tr>`)}</tbody></table>`; }}<//>`;
  },

  HDS({ symbol }) {
    return html`<${Get} path="/market/holders/${enc(symbol)}">${({ rows }) => html`<table><thead><tr><th>Institution</th><th class="num">Shares</th><th class="num">Owned</th><th class="num">Value</th><th class="num">Reported</th></tr></thead><tbody>${rows.map((r) => html`<tr><td>${r.name}</td><td class="num">${compact(r.shares)}</td><td class="num">${r.percent != null ? percent(r.percent * 100, 2, false) : "–"}</td><td class="num">${compact(r.value)}</td><td class="num soft">${r.date}</td></tr>`)}</tbody></table>`}<//>`;
  },

  HP({ symbol }) {
    return html`<${Get} path="/market/history/${enc(symbol)}?period=6mo">${({ bars }) => html`<table><thead><tr><th>Date</th><th class="num">Open</th><th class="num">High</th><th class="num">Low</th><th class="num">Close</th><th class="num">Change</th><th class="num">Volume</th></tr></thead><tbody>${bars.map((b, i) => { const c = i ? (b.close / bars[i - 1].close - 1) * 100 : null; return html`<tr><td class="nowrap">${day(new Date(b.time * 1000).toISOString().slice(0, 10))}</td><td class="num">${price(b.open)}</td><td class="num">${price(b.high)}</td><td class="num">${price(b.low)}</td><td class="num"><b>${price(b.close)}</b></td><td class="num ${tone(c)}">${percent(c)}</td><td class="num soft">${b.volume ? compact(b.volume) : "–"}</td></tr>`; }).reverse()}</tbody></table>`}<//>`;
  },

  COMP({ symbols, open }) {
    const [period, setPeriod] = useState("1y");
    return html`<div class="tools">${["3mo", "6mo", "1y", "2y"].map((p) => html`<button class="icon" aria-pressed=${p === period} onClick=${() => setPeriod(p)}>${p}</button>`)}<span class="gap"></span><button class="icon" onClick=${() => open("CORR", symbols)}>Correlation</button></div>
      <${Get} path="/market/compare?symbols=${enc(symbols.join())}&period=${period}">${(d) => html`<${Compared} d=${d} />`}<//>`;
  },

  CORR({ symbols }) {
    return html`<${Get} path="/market/compare?symbols=${enc(symbols.join())}&period=1y">${(d) => html`<table><thead><tr><th></th>${d.symbols.map((s) => html`<th class="num">${s}</th>`)}</tr></thead><tbody>${d.symbols.map((s, i) => html`<tr><td><b>${s}</b></td>${d.correlation[i].map((c) => html`<td class="num" style="background:color-mix(in oklab, ${c < 0 ? "#e76624" : "#338ced"} ${Math.abs(c ?? 0) * 62}%, var(--surface))">${number(c)}</td>`)}</tr>`)}</tbody></table>
      <p class="small soft" style="margin-top:10px;max-width:60ch">Daily moves over the past year. 1 means they rise and fall together, 0 means no link, and −1 means they move in opposite directions. Holdings close to 1 spread your risk less than they seem to.</p>`}<//>`;
  },

  WEI: (p) => html`<${Board} name="indices" ...${p} />`, CMDTY: (p) => html`<${Board} name="commodities" ...${p} />`, CRYP: (p) => html`<${Board} name="crypto" ...${p} />`,

  RATE({ open }) {
    return html`<${Get} path="/market/board/rates" every=${120000}>${({ rows }) => html`<table><thead><tr><th>${rows[0].group}</th><th class="num">Yield</th><th class="num">Change today</th></tr></thead><tbody>${rows.map((r) => html`<tr class="pick" onClick=${() => open("GP", [r.symbol])}><td>${r.name}</td><td class="num"><b>${percent(r.price, 2, false)}</b></td><td class="num">${r.change != null ? `${number(r.change * 100, 0, true)} hundredths` : "–"}</td></tr>`)}</tbody></table>
      ${rows[0].price && rows.at(-1).price && html`<p class="soft" style="margin-top:10px;max-width:60ch">${rows.at(-1).price > rows[0].price ? "Lending for longer pays more than lending for a short time, which is the usual pattern." : "Lending for a short time pays more than lending for longer. This is called an inverted curve and is unusual."}</p>`}`}<//>`;
  },

  SECT({ open }) {
    return html`<${Get} path="/market/board/sectors" every=${60000}>${({ rows }) => html`<div class="heat">${[...rows].sort((a, b) => (b.change_pct ?? 0) - (a.change_pct ?? 0)).map((r) => { const c = r.change_pct ?? 0; return html`<button style="background:color-mix(in oklab, var(${c >= 0 ? "--up" : "--down"}) ${12 + Math.min(Math.abs(c) / 3, 1) * 34}%, var(--surface));color:var(--ink)" onClick=${() => open("GP", [r.symbol])}><span>${r.name}</span><b>${percent(r.change_pct)}</b></button>`; })}</div>`}<//>`;
  },

  MOST({ open }) {
    const [kind, setKind] = useState("gainers");
    return html`<div class="tools" style="padding:0 0 6px">${[["gainers", "Gains"], ["losers", "Losses"], ["active", "Volume"]].map(([k, l]) => html`<button class="icon" aria-pressed=${k === kind} onClick=${() => setKind(k)}>${l}</button>`)}</div>
      <${Get} path="/market/movers/${kind}" every=${120000}>${({ rows }) => rows.length ? html`<table><thead><tr><th>Security</th><th class="num">Price</th><th class="num">Today</th><th class="num">Volume</th></tr></thead><tbody>${rows.map((r) => html`<tr class="pick" onClick=${() => open("GP", [r.symbol])}><td><b>${r.symbol}</b> <span class="soft">${r.name}</span></td><td class="num">${price(r.price)}</td><td class="num"><${Change} pct=${r.change_pct} /></td><td class="num soft">${compact(r.volume)}</td></tr>`)}</tbody></table>` : html`<p class="nothing">Nothing to list right now.</p>`}<//>`;
  },

  FXC({ status, open }) {
    const codes = [...new Set([status.currency, "USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "INR"])].slice(0, 9);
    return html`<${Get} path="/market/currencies?codes=${codes.join()}" every=${120000}>${(d) => html`<table><thead><tr><th>1 of</th>${d.codes.map((c) => html`<th class="num">${c}</th>`)}</tr></thead><tbody>${d.codes.map((a, i) => html`<tr><td><b>${a}</b></td>${d.codes.map((b, j) => i === j ? html`<td></td>` : html`<td class="num"><button class="plain num" title="Open chart" onClick=${() => open("GP", [`${a}${b}=X`])}>${number(d.rates[i][j], d.rates[i][j] < 10 ? 4 : 2)}<br /><span class="small ${tone(d.changes[i][j])}">${percent(d.changes[i][j])}</span></button></td>`)}</tr>`)}</tbody></table>`}<//>`;
  },

  W({ open }) {
    const [text, setText] = useState("");
    const add = useAction(async () => { await api(`/market/watchlist/${enc(text.trim())}`, null, "PUT"); setText(""); changed(); });
    return html`<form class="row" style="margin-bottom:8px;max-width:340px" onSubmit=${(e) => { e.preventDefault(); add.run(); }}><input required aria-label="Ticker to add" placeholder="Add a ticker" value=${text} onInput=${(e) => setText(e.target.value)} style="min-height:34px" /><button class="button tiny" style="min-height:34px">Add</button></form>${add.error && html`<p class="down">${add.error.message}</p>`}
      <${Get} path="/market/watchlist" every=${60000}>${(d) => d.symbols.length ? html`<table><thead><tr><th>Security</th><th class="num">Price</th><th class="num">Today</th><th class="num">Year range</th><th></th></tr></thead><tbody>${d.symbols.map((s) => { const q = d.quotes.find((x) => x.symbol === s); return html`<tr class="pick" onClick=${() => open("GP", [s])}><td><b>${s}</b> <span class="soft">${q?.name ?? d.failed[s]}</span></td><td class="num">${price(q?.price)}</td><td class="num"><${Change} pct=${q?.change_pct} /></td>
        <td style="min-width:80px">${q?.year_low != null && html`<${Range} low=${q.year_low} high=${q.year_high} value=${q.price} />`}</td><td class="num"><button class="icon" aria-label="Remove ${s}" onClick=${async (e) => { e.stopPropagation(); await api(`/market/watchlist/${enc(s)}`, null, "DELETE"); changed(); }}>✕</button></td></tr>`; })}</tbody></table>` : html`<p class="nothing">Add the securities you want to keep an eye on.</p>`}<//>`;
  },

  ALRT({ symbol }) {
    const [form, setForm] = useState({ symbol: symbol ?? "", direction: "above", level: "" });
    const add = useAction(async () => { await api("/market/alerts", form); setForm({ ...form, level: "" }); changed(); });
    return html`<form class="row wrap" style="margin-bottom:8px;gap:6px" onSubmit=${(e) => { e.preventDefault(); add.run(); }}><span>Tell me when</span><input required aria-label="Ticker" style="width:96px;min-height:34px" value=${form.symbol} onInput=${(e) => setForm({ ...form, symbol: e.target.value })} />
        <select aria-label="Direction" style="width:auto;min-height:34px" value=${form.direction} onChange=${(e) => setForm({ ...form, direction: e.target.value })}><option value="above">rises to</option><option value="below">falls to</option></select>
        <input required aria-label="Price" type="number" min="0" step="any" style="width:110px;min-height:34px" value=${form.level} onInput=${(e) => setForm({ ...form, level: e.target.value })} /><button class="button tiny" style="min-height:34px">Add alert</button></form>
      ${add.error && html`<p class="down">${add.error.message}</p>`}
      <${Get} path="/market/alerts" every=${60000}>${({ rows, problem }) => html`${problem && html`<p class="down">Alerts could not be checked. ${problem}</p>`}${rows.length ? html`<table><tbody>${rows.map((a) => html`<tr><td><b>${a.symbol}</b> ${a.direction === "above" ? "rises to" : "falls to"} ${price(a.level)}</td><td>${a.triggered_at ? html`<span class="up">Reached ${clock(Date.parse(a.triggered_at) / 1000)} at ${price(a.trigger_price)}</span>` : html`<span class="soft">now ${price(a.price)}</span>`}</td>
        <td class="num"><button class="icon" aria-label="Remove alert" onClick=${async () => { await api(`/market/alerts/${a.id}`, null, "DELETE"); changed(); }}>✕</button></td></tr>`)}</tbody></table>` : html`<p class="nothing">No alerts set.</p>`}<p class="small soft" style="margin-top:8px">Alerts are checked every minute while OpenBloom is open.</p>`}<//>`;
  },

  PORT({ open }) {
    const history = useApi("/reports/net-worth?months=24");
    return html`<${Get} path="/holdings">${(h) => h.rows.length ? html`<p class="quote" style="margin-bottom:8px"><b>${money(h.value, h.currency)}</b><span class=${tone(h.gain)}>${money(h.gain, h.currency, { sign: true })} on a cost of ${money(h.cost, h.currency)}</span></p>
      <table><thead><tr><th>Holding</th><th class="num">Price</th><th class="num">Value</th><th class="num">Gain</th><th class="num">Weight</th></tr></thead><tbody>${h.rows.map((r) => html`<tr class="pick" onClick=${() => open("GP", [r.symbol])}><td><b>${r.symbol}</b> <span class="soft">${r.name}</span></td><td class="num">${price(r.price)}</td><td class="num">${money(r.value, h.currency)}</td><td class="num ${tone(r.gain)}">${percent(r.gain_pct, 1)}</td><td class="num">${percent(r.weight, 0, false)}</td></tr>`)}</tbody></table>
      ${h.rows.filter((r) => r.shares).length > 1 && html`<p style="margin:10px 0"><button class="button tiny" onClick=${() => open("CORR", h.rows.filter((r) => r.shares).map((r) => r.symbol).slice(0, 6))}>Do my holdings move together?</button></p>`}
      ${history.data?.rows.length > 1 && html`<h3 style="margin:10px 0 4px">Net worth</h3><${Area} height=${130} label="Net worth" currency=${h.currency} rows=${history.data.rows.map((r) => ({ date: r.date, value: r.net }))} />`}`
      : html`<div class="nothing"><p>Holdings you record in Money appear here.</p><a class="button tiny" style="text-decoration:none" href="#/investments">Record an investment</a></div>`}<//>`;
  },

  HELP({ open }) {
    return html`<div class="stack" style="gap:12px"><p style="max-width:70ch">Type a ticker, then a function: <b>FERN DES</b>. A ticker alone keeps the current function, and a function alone keeps the current ticker. Write <b>$W</b> when a ticker shares its name with a function.</p>
      <table><tbody>${Object.entries(FUNCTIONS).map(([c, f]) => html`<tr class="pick" onClick=${() => open(c, [])}><td><b style="color:var(--accent)">${c}</b></td><td class="nowrap">${f[0]}</td><td class="soft">${f[1]}</td></tr>`)}</tbody></table>
      <p class="soft">Keys: / or Ctrl K starts a command, Alt 1 to 4 picks a panel, Tab completes, Esc closes.</p></div>`;
  },
};

function Compared({ d }) {
  const lines = useMemo(() => d.symbols.map((s) => ({ name: s, values: d.series[s] })), [d]);
  return html`<div style="display:grid;grid-template-rows:minmax(0,1fr) auto;min-height:0"><div class="chart"><${LinesChart} times=${d.times} lines=${lines} /></div>
    <div style="padding:0 10px 8px"><table><thead><tr><th>Change since the start</th><th class="num">Return</th><th class="num">Yearly swings</th><th class="num">Deepest fall</th></tr></thead><tbody>${d.symbols.map((s, i) => html`<tr><td><span class="key" style="background:${seriesColor(i)}"></span><b>${s}</b></td><td class="num ${tone(d.stats[s].return)}">${percent(d.stats[s].return * 100, 1)}</td><td class="num">${percent(d.stats[s].volatility * 100, 0, false)}</td><td class="num">${percent(d.stats[s].worst * 100, 1)}</td></tr>`)}</tbody></table></div></div>`;
}

function Board({ name, open }) {
  return html`<${Get} path="/market/board/${name}" every=${60000}>${({ rows }) => { const groups = [...new Set(rows.map((r) => r.group))];
    return html`<table><thead><tr><th>Name</th><th class="num">Price</th><th class="num">Today</th><th style="min-width:70px">Year range</th></tr></thead><tbody>${groups.map((g) => html`${groups.length > 1 && html`<tr class="group"><td colspan="4">${g}</td></tr>`}${rows.filter((r) => r.group === g).map((r) => html`<tr class="pick" onClick=${() => open("GP", [r.symbol])}><td>${r.name}</td><td class="num">${price(r.price)}</td><td class="num"><${Change} pct=${r.change_pct} /></td><td>${r.year_low != null && html`<${Range} low=${r.year_low} high=${r.year_high} value=${r.price} />`}</td></tr>`)}`)}</tbody></table>`; }}<//>`;
}

/** Checks alerts while any part of OpenBloom is open. */
export function AlertWatch() {
  const { data } = useApi("/market/alerts", { every: 60000 });
  useEffect(() => { data?.fired.forEach((id) => { const a = data.rows.find((r) => r.id === id); if (a) toast(`${a.symbol} has reached ${price(a.trigger_price)}`); }); }, [data]);
  return null;
}
