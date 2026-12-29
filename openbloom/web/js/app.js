// Start-up, navigation, first run and settings.
import { html, render, useState, useEffect, useErrorBoundary, api, changed, toast, useApi, useAction, Dialog, Field, Problem, Toasts, CurrencyPicker, localCurrency, YahooNotice, clock } from "/js/lib.js";
import { Money } from "/js/money.js";
import { Terminal, Brand, AlertWatch } from "/js/terminal.js";
import { QuickEntry, useAccounts } from "/js/entry.js";

const readRoute = () => location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
function useRoute() {
  const [route, set] = useState(readRoute);
  useEffect(() => { const f = () => set(readRoute()); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  return route;
}

function App() {
  const status = useApi("/status");
  const accounts = useAccounts();
  const route = useRoute();
  const [entry, setEntry] = useState(null);
  const [failure] = useErrorBoundary((e) => console.error(e));
  const s = status.data;
  const terminal = route[0] === "terminal";
  useEffect(() => { document.documentElement.classList.toggle("blue-orange", s?.gain_colors === "blue-orange"); }, [s?.gain_colors]);
  useEffect(() => { if (route[0] && !["terminal", "settings"].includes(route[0])) sessionStorage.setItem("openbloom.money", location.hash); if (!terminal) scrollTo(0, 0); }, [route.join("/")]);
  if (failure) return html`<div class="shell"><div class="nothing" style="padding:15vh 24px;margin:auto"><h1>This page stopped working</h1><p>Your book is safe. Reload to carry on, and please report this: ${String(failure.message ?? failure)}</p><button class="button main" onClick=${() => location.reload()}>Reload</button></div></div>`;
  if (!s) return html`<div class="shell"><p class="starting">${status.error?.message ?? "Opening your book…"}</p></div>`;
  if (!s.ready) return html`<${Welcome} status=${s} /><${Toasts} />`;
  const settings = route[0] === "settings";
  const back = () => { location.hash = sessionStorage.getItem("openbloom.money") ?? "#/overview"; };
  const switcher = html`<div class="segments" role="group" aria-label="View"><button aria-pressed=${!terminal} onClick=${back}>Money</button><button aria-pressed=${terminal} onClick=${() => { location.hash = "#/terminal"; }}>Terminal</button></div>`;
  const end = html`<button class="button" onClick=${() => { location.hash = "#/settings"; }}>Settings</button>`;
  const add = (options = {}) => setEntry(options);
  const list = accounts.data?.accounts;
  return html`${s.demo && html`<div class="shell" style="min-height:0"><div class="demo-note"><span>You’re looking at an invented household and market. Your own book is untouched.</span><button class="plain" onClick=${async () => { await api("/demo", { on: false }); location.hash = ""; changed(); }}>Leave the demo</button></div></div>`}
    ${terminal ? html`<div class=${s.demo ? "with-note" : ""}><${Terminal} status=${s} switcher=${switcher} end=${end} /></div>`
    : html`<div class="shell"><header class="top"><${Brand} />${switcher}<span class="push"></span>${end}<button class="button main" disabled=${!list} onClick=${() => add()}>Add</button></header>
        ${settings ? html`<${Settings} status=${s} back=${back} />` : list ? html`<${Money} route=${route} accounts=${list} status=${s} add=${add} />` : html`<p class="starting">${accounts.error?.message ?? "Reading your book…"}</p>`}</div>`}
    ${entry && list && html`<div class="shell" style="min-height:0"><${QuickEntry} accounts=${list} ...${entry} onClose=${() => setEntry(null)} /></div>`}
    ${s.market.source !== "off" && html`<${AlertWatch} />`}<${Toasts} />`;
}

function Welcome({ status }) {
  const [currency, setCurrency] = useState(localCurrency());
  const [market, setMarket] = useState(false);
  const start = useAction(async () => { await api("/setup", { currency, market }); location.hash = "#/overview"; changed(); });
  const demo = useAction(async () => { await api("/demo", { on: true }); location.hash = "#/overview"; changed(); });
  const gnucash = useAction(async (f) => {
    await api("/setup", { currency, market });
    const form = new FormData(); form.append("file", f);
    try { const r = await api("/import/gnucash", form); toast(`Brought in ${r.accounts} accounts and ${r.transactions} entries`); location.hash = "#/overview"; } catch (e) { toast(e.message); location.hash = "#/import"; }
    changed();
  });
  const petals = Array.from({ length: 12 }, (_, i) => i);
  return html`<div class="shell welcome"><div class="welcome-art"><h1>Your money and the markets, on your own computer</h1>
      <svg viewBox="0 0 500 500" aria-hidden="true">${petals.map((i) => html`<path d="M250 205C${222 - i % 3 * 4} 160 ${205 - i % 3 * 6} 110 250 ${20 + (i * 47) % 70}C${295 + i % 3 * 6} 110 ${278 + i % 3 * 4} 160 250 205Z" transform="rotate(${i * 30} 250 250)" fill=${i === 2 || i === 7 ? "#f0659a" : "#4db389"} fill-opacity=${.55 + (i % 4) * .13} />`)}<circle cx="250" cy="250" r="38" fill="#f2b632" /></svg>
      <p>Free and open source. Your book is one file in ${status.folder}</p></div>
    <main class="welcome-main"><div><h2 style="font-size:28px">Start your book</h2><p class="soft" style="margin-top:6px">There is no account to make and nothing to sign in to.</p></div>
      <${Field} label="The currency you use most"><${CurrencyPicker} value=${currency} onChange=${setCurrency} /><//>
      <label class="check"><input type="checkbox" checked=${market} onChange=${(e) => setMarket(e.target.checked)} /><span><b>Turn on market data</b><br /><span class="small soft"><${YahooNotice} /> You can change this later in Settings.</span></span></label>
      <${Problem} error=${start.error ?? demo.error ?? gnucash.error} />
      <div class="row wrap"><button class="button main" disabled=${start.busy} onClick=${() => start.run()}>Create my book</button><button class="button" disabled=${demo.busy} onClick=${() => demo.run()}>${demo.busy ? "Setting up…" : "Look around with a demo"}</button></div>
      <p class="small">Coming from GnuCash? <label class="plain link" style="cursor:pointer;color:var(--accent);text-decoration:underline">Open your GnuCash book<input class="hide" type="file" onChange=${(e) => e.target.files[0] && gnucash.run(e.target.files[0])} /></label></p></main></div>`;
}

function Settings({ status, back }) {
  const backups = useApi("/backups");
  const save = useAction(async (change) => { await api("/settings", change); changed(); toast("Saved"); });
  const copy = useAction(async () => { await api("/backups", {}); backups.reload(); toast("Backup made"); });
  const [sure, setSure] = useState(null);
  const quit = useAction(async () => { await api("/quit", {}); render(html`<p class="starting">OpenBloom has stopped. You can close this tab.</p>`, document.getElementById("app")); });
  const restore = useAction(async (action) => { await action(); setSure(null); changed(); toast("Backup restored"); });
  const upload = (f) => () => { const form = new FormData(); form.append("file", f); return api("/backups/upload", form); };
  return html`<main class="money" style="grid-template-columns:minmax(0,760px);justify-content:center"><div class="page"><div class="page-head"><h1>Settings</h1><button class="button push" onClick=${back}>Done</button></div>
    <section class="sheet stack"><h2>Market data</h2>${status.demo ? html`<p>The demo uses its own invented market.</p>` : html`<label class="check"><input type="checkbox" checked=${status.market.source === "yahoo"} onChange=${(e) => save.run({ market_source: e.target.checked ? "yahoo" : "off" })} /><span><b>Get prices from Yahoo Finance</b><br /><span class="soft"><${YahooNotice} /></span></span></label>`}<${Problem} error=${save.error} /></section>
    <section class="sheet stack"><h2>Colours for gains and losses</h2>${[["green-red", "Green and red"], ["blue-orange", "Blue and orange, easier to tell apart with colour blindness"]].map(([v, l]) => html`<label class="check"><input type="radio" name="colors" checked=${status.gain_colors === v} onChange=${() => save.run({ gain_colors: v })} /><span>${l}</span></label>`)}</section>
    ${!status.demo && html`<section class="sheet stack"><div class="row"><h2>Backups</h2><button class="button push" disabled=${copy.busy} onClick=${() => copy.run()}>Back up now</button></div>
      <p class="soft">OpenBloom also makes one each time it starts and before every import, and keeps the latest 20. They are stored in ${backups.data?.folder}. Copy one to a USB stick now and then, because backups on the same computer won’t survive its loss.</p>
      ${backups.data?.files.length > 0 && html`<div style="max-height:260px;overflow:auto"><table><tbody>${backups.data.files.map((f) => html`<tr><td>${clock(f.time)}</td><td class="num soft">${Math.ceil(f.size / 1024)} KB</td><td class="num"><button class="button tiny" onClick=${() => setSure({ label: clock(f.time), action: () => api("/backups/restore", { name: f.name }) })}>Restore</button></td></tr>`)}</tbody></table></div>`}
      <${Field} label="Restore from a file"><input type="file" accept=".db" onChange=${(e) => e.target.files[0] && setSure({ label: e.target.files[0].name, action: upload(e.target.files[0]) })} /><//></section>`}
    <section class="sheet stack"><h2>Take your data out</h2><p class="soft">Your records belong to you, in formats other programs can read.</p><div class="row wrap"><a class="button" style="text-decoration:none" href="/api/export/transactions.csv" download>Entries as CSV</a><a class="button" style="text-decoration:none" href="/api/export/book.json" download>Whole book as JSON</a></div></section>
    <section class="sheet stack"><h2>About</h2><p>OpenBloom ${status.version}, free software under the MIT licence. Your book is stored in ${status.folder}. The file is not encrypted, so protect your computer with a password.</p>
      ${status.can_quit && html`<div class="row"><button class="button" disabled=${quit.busy} onClick=${() => quit.run()}>Quit OpenBloom</button><span class="soft">Closing the browser tab leaves it running.</span></div><${Problem} error=${quit.error} />`}
      <p class="soft">OpenBloom explains and records; it does not give financial advice. It is not connected with Bloomberg, Yahoo, OpenBB or GnuCash. Price charts use TradingView Lightweight Charts™, © TradingView, Inc. <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">tradingview.com</a></p></section></div>
    ${sure && html`<${Dialog} title="Restore this backup?" onClose=${() => setSure(null)}><p>Everything in your book will go back to ${sure.label}. A backup of how it is now will be made first.</p><${Problem} error=${restore.error} /><div class="row"><button class="button main" disabled=${restore.busy} onClick=${() => restore.run(sure.action)}>Restore</button><button class="button" onClick=${() => setSure(null)}>Cancel</button></div><//>`}</main>`;
}

document.getElementById("app").replaceChildren();
render(html`<${App} />`, document.getElementById("app"));
