// The everyday side: overview, accounts, budget, investments, goals, reports and imports.
import { html, useState, api, changed, toast, useApi, useAction, money, number, percent, shares, price, day, shortDay, monthName, shiftMonth, today, tone, Problem, AccountPicker, Field } from "/js/lib.js";
import { Bloom, Area, InOut } from "/js/charts.js";
import { EntryEditor, AccountForm, TradeForm, GoalForm } from "/js/entry.js";

const go = (path) => { location.hash = `#/${path}`; };
const PAGES = [["overview", "Overview"], ["accounts", "Accounts"], ["budget", "Budget"], ["investments", "Investments"], ["goals", "Goals"], ["reports", "Reports"], ["import", "Import"]];

export function Money({ route, accounts, status, add }) {
  const [page = "overview", arg] = route;
  const View = { overview: Overview, accounts: Accounts, budget: Budget, investments: Investments, goals: Goals, reports: Reports, import: Import }[page] ?? Overview;
  return html`<div class="money"><nav class="nav" aria-label="Money">${PAGES.map(([id, label]) =>
    html`<a href="#/${id}" aria-current=${id === page ? "page" : null}>${label}</a>`)}</nav>
    <main class="page"><${View} key=${page} arg=${arg} accounts=${accounts} status=${status} add=${add} /></main></div>`;
}

const Waiting = ({ loading, error, reload }) => error ? html`<div class="stack"><${Problem} error=${error} /><div><button class="button" onClick=${reload}>Try again</button></div></div>`
  : loading ? html`<p class="soft">Reading your book…</p>` : null;

const Unpriced = ({ list, status }) => list?.length ? html`<p class="problem">No price is known for ${list.join(", ")}, so ${list.length > 1 ? "they count" : "it counts"} as zero here.
  ${status.market.source === "off" ? html` <a href="#/settings">Turn on market data</a> to fetch prices.` : html` <a href="#/investments">Update prices</a> to fetch them.`}</p>` : null;

// Overview -------------------------------------------------------------------------------

const Mark = ({ kind }) => html`<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">${{
  good: html`<circle cx="9" cy="9" r="8" fill="var(--petal)" /><path d="M5 9.4l2.7 2.6L13 6.6" stroke="#fff" stroke-width="2" fill="none" />`,
  warn: html`<path d="M9 1l8.4 15.5H.6z" fill="var(--pollen)" /><path d="M9 6.5v5M9 13v1.6" stroke="#2a1f00" stroke-width="2" />`,
  info: html`<circle cx="9" cy="9" r="8" fill="none" stroke="var(--line-strong)" stroke-width="2" /><path d="M9 8v5M9 4.6v1.8" stroke="var(--soft)" stroke-width="2" />`,
}[kind]}</svg>`;

function noteText(n, cur) {
  const m = (v) => money(v, cur, { whole: true });
  switch (n.kind) {
    case "over_budget": return html`<b>${n.name} is over budget by ${m(n.amount)}.</b> The plan was ${m(n.planned)}.`;
    case "savings_rate": return n.percent >= 0
      ? html`<b>You keep ${number(n.percent, 0)}% of what you earn.</b> That is about ${m(n.amount)} a month over the last ${n.months} ${n.months > 1 ? "months" : "month"}.`
      : html`<b>You spend more than you earn.</b> The gap is about ${m(-n.amount)} a month over the last ${n.months} ${n.months > 1 ? "months" : "month"}.`;
    case "runway": return html`<b>Your cash would cover ${number(n.months, 1)} months.</b> That is ${m(n.amount)} at your usual spending.${n.months < 3 ? " Three months or more is a common safety target." : ""}`;
    case "category_up": return html`<b>${n.name} rose ${n.percent}% in ${monthName(n.month, "long").replace(/ \d+$/, "")}.</b> You spent ${m(n.amount)} more than usual.`;
    case "recurring": return html`<b>${n.count} regular payments add up to ${m(n.amount)} a year.</b> The next ones are listed under Coming up.`;
  }
}

function Overview({ status, add, accounts }) {
  const view = useApi("/overview");
  const o = view.data;
  if (!o) return html`<${Waiting} ...${view} />`;
  const cur = o.currency;
  const history = o.history.map((h) => ({ date: h.date, value: h.net }));
  const before = o.history.at(-2)?.net;
  const active = o.budget.rows.map((r) => ({ ...r, plan: r.planned || r.average })).filter((r) => r.plan || r.spent);
  const petals = [...active].sort((a, b) => b.plan - a.plan).slice(0, 10);
  const plan = petals.reduce((s, r) => s + r.plan, 0), spent = petals.reduce((s, r) => s + r.spent, 0);
  const planned = o.budget.rows.some((r) => r.planned);
  const list = [...petals].sort((a, b) => (b.spent - b.plan) - (a.spent - a.plan));
  if (!history.length) return html`<${FirstSteps} accounts=${accounts} add=${add} currency=${cur} />`;
  return html`
    <div class="page-head"><h1>${monthName(o.month)}</h1></div>
    <${Unpriced} list=${o.unpriced} status=${status} />
    <div class="garden">
      <div class="stack" style="gap:20px"><section class="sheet bloom-sheet">
        <header><h2>Where your money is going</h2><p class="soft">${planned ? "Each petal is a category. One that reaches the ring has used its whole plan."
          : html`Each petal is a category. The ring is your average of the last three months. <a href="#/budget">Set a plan</a> to use your own limits.`}</p></header>
        ${petals.length ? html`<${Bloom} rows=${petals} currency=${cur} spent=${spent} planned=${plan} elapsed=${o.budget.elapsed} onPick=${(id) => go(`accounts/${id}`)} />
        <div><p class="small soft" style="padding:0 8px 6px">The dotted circle shows how far through the month you are.</p>
          <div class="bloom-list">${list.slice(0, 8).map((r) => { const left = r.plan - r.spent; return html`<button class="plain" onClick=${() => go(`accounts/${r.account_id}`)}>
            <span>${r.name}</span><b class="num">${money(r.spent, cur, { whole: true })}</b>
            <small style=${left < -.005 ? "color:var(--peony);font-weight:600" : ""}>${left < -.005 ? `${money(-left, cur, { whole: true })} over` : `${money(left, cur, { whole: true })} left`}</small>
            <small class="num">of ${money(r.plan, cur, { whole: true })}</small></button>`; })}</div></div>`
        : html`<p class="empty">Nothing spent yet this month.</p>`}
      </section>
      <section class="sheet"><div class="sheet-head"><h2>In and out</h2><a href="#/reports">Full report</a></div><${InOut} rows=${o.by_month} currency=${cur} /></section></div>
      <div class="stack" style="gap:20px">
        <section class="sheet"><h2 class="soft" style="font:500 15px var(--body);letter-spacing:0">What you’re worth</h2>
          <p class="figure-big">${money(o.net_worth.net, cur)}</p>
          ${before != null && html`<p class="small ${tone(o.net_worth.net - before)}" style="margin-bottom:10px">${money(o.net_worth.net - before, cur, { sign: true })} since ${day(o.history.at(-2).date)}</p>`}
          <${Area} rows=${history} currency=${cur} label="Net worth by month" />
          <p class="small soft" style="margin-top:8px">You own ${money(o.net_worth.assets, cur, { whole: true })} and owe ${money(o.net_worth.liabilities, cur, { whole: true })}.</p></section>
        ${o.insights.length > 0 && html`<section class="sheet"><h2 style="margin-bottom:14px">Worth knowing</h2><ul class="notes">${o.insights.map((n) =>
          html`<li><${Mark} kind=${n.tone} /><span>${noteText(n, cur)}</span></li>`)}</ul></section>`}
      </div>
    </div>
    <div class="trio">
      ${o.recurring.length > 0 && html`<section class="sheet"><h2 style="margin-bottom:8px">Coming up</h2><table><tbody>${o.recurring.map((r) =>
        html`<tr><td>${r.description}<br /><span class="small soft">${r.rhythm}</span></td><td class="num">${money(r.amount, cur)}<br /><span class="small soft">${r.next < o.today ? "due" : ""} ${shortDay(r.next)}</span></td></tr>`)}</tbody></table></section>`}
      ${o.goals.length > 0 && html`<section class="sheet"><div class="sheet-head"><h2>Goals</h2><a href="#/goals">All goals</a></div>${o.goals.map((g) => html`<${GoalLine} g=${g} cur=${cur} />`)}</section>`}
    </div>`;
}

function FirstSteps({ accounts, add, currency }) {
  const own = accounts.filter((a) => !a.placeholder && ["bank", "cash", "credit", "liability"].includes(a.type));
  const [amounts, set] = useState({});
  const save = useAction(async () => {
    const chosen = own.filter((a) => Number(amounts[a.id]));
    if (!chosen.length) throw new Error("Enter at least one balance, or add your first spending instead.");
    for (const a of chosen) await api(`/accounts/${a.id}/opening`, { amount: amounts[a.id], date: today() });
    changed(); toast("Balances saved");
  });
  return html`<div class="page-head"><div><h1>What do you have today?</h1><p class="soft">Copy the balances from your bank app. Leave out anything you don’t use.</p></div></div>
    <form class="sheet stack" style="max-width:620px" onSubmit=${(e) => { e.preventDefault(); save.run(); }}>
      ${own.map((a) => html`<label class="row"><span style="flex:1">${a.name}<br /><small class="soft">${["credit", "liability"].includes(a.type) ? "What you owe" : "What’s in it"}</small></span>
        <input style="width:190px;text-align:right" type="number" step="any" placeholder="0" aria-label="${a.name} balance in ${currency}" value=${amounts[a.id] ?? ""} onInput=${(e) => set({ ...amounts, [a.id]: e.target.value })} /></label>`)}
      <${Problem} error=${save.error} />
      <div class="row wrap"><button class="button main" disabled=${save.busy}>Save balances</button><button type="button" class="button" onClick=${() => add()}>Add spending instead</button>
        <a class="push" href="#/import">Import a bank file</a></div></form>`;
}

// Accounts -------------------------------------------------------------------------------

function Accounts({ arg, accounts, status, add }) {
  const [showHidden, setShowHidden] = useState(false);
  const [form, setForm] = useState(null);
  const chosen = accounts.find((a) => a.id === Number(arg)) ?? accounts.find((a) => a.type === "bank" && !a.placeholder);
  const base = accounts.length ? status.currency : "USD";
  const hidden = accounts.some((a) => a.hidden);
  return html`<div class="page-head"><h1>Accounts</h1><button class="button push" onClick=${() => setForm({})}>Add account</button></div>
    <div class="books">
      <nav class="sheet tree" aria-label="Accounts">${accounts.filter((a) => showHidden || !a.hidden).map((a) => html`<a key=${a.id} class=${a.depth ? "" : "head"} style="padding-left:${12 + a.depth * 16}px"
        href="#/accounts/${a.id}" aria-current=${a.id === chosen?.id ? "true" : null}><span title=${a.name}>${a.name}</span><span class="num ${a.total < 0 ? "down" : a.depth ? "soft" : ""}">${a.total || !a.placeholder ? money(a.total, base, { whole: Math.abs(a.total) >= 100000 }) : ""}</span></a>`)}
        ${hidden && html`<button class="plain link small" style="margin:10px 12px" onClick=${() => setShowHidden(!showHidden)}>${showHidden ? "Leave out hidden accounts" : "Show hidden accounts"}</button>`}</nav>
      ${chosen && html`<${Register} key=${chosen.id} account=${chosen} accounts=${accounts} add=${add} edit=${() => setForm({ account: chosen })} />`}
    </div>
    ${form && html`<${AccountForm} accounts=${accounts} ...${form} onClose=${() => setForm(null)} />`}`;
}

function Register({ account, accounts, add, edit }) {
  const [limit, setLimit] = useState(100);
  const view = useApi(`/accounts/${account.id}/register?limit=${limit}`);
  const [open, setOpen] = useState(null);
  const [matching, setMatching] = useState(false);
  const [statement, setStatement] = useState("");
  const r = view.data;
  const unit = (v, o) => account.commodity_kind === "security" ? `${shares(v)} ${account.commodity}` : money(v, account.commodity, o);
  const lock = useAction(async () => {
    const { locked } = await api(`/accounts/${account.id}/reconcile`, { balance: statement });
    changed(); setMatching(false); toast(`${locked} ${locked === 1 ? "entry" : "entries"} matched to your statement`);
  });
  const tick = useAction(async (row) => { await api(`/transactions/${row.id}/cleared`, { account_id: account.id, state: row.state === "n" ? "c" : "n" }); view.reload(); });
  const others = (row) => [...new Set(row.splits.filter((s) => s.account_id !== account.id).map((s) => s.account))];
  const flow = ["income", "expense"].includes(account.type);
  return html`<section class="sheet">
    <div class="sheet-head"><div><h2>${account.name}</h2><p class="small soft">${account.placeholder ? "A heading for the accounts inside it" : account.notes || account.path}</p></div>
      <div class="num"><p class="figure-big" style="font-size:26px">${r ? unit(account.placeholder ? account.total : r.balance) : ""}</p></div></div>
    <div class="row wrap" style="margin-bottom:14px">${!account.placeholder && html`<button class="button main" onClick=${() => add({ startKind: account.type === "income" ? "receive" : "spend", startAccount: account.id })}>Add entry</button>`}
      ${r?.count > 0 && !flow && html`<button class="button" aria-pressed=${matching} onClick=${() => setMatching(!matching)}>${matching ? "Stop matching" : "Match to a statement"}</button>`}
      <button class="button" onClick=${edit}>Edit account</button></div>
    ${matching && r && html`<form class="row wrap" style="background:var(--sunk);padding:14px;border-radius:10px;margin-bottom:14px;align-items:flex-end" onSubmit=${(e) => { e.preventDefault(); lock.run(); }}>
      <${Field} label="Balance on your statement"><input required type="number" step="any" value=${statement} onInput=${(e) => setStatement(e.target.value)} /><//>
      <p style="flex:1;min-width:210px">Tick every entry that is on the statement. Ticked so far: <b>${unit(r.cleared)}</b>${statement !== "" && html`, <b class=${Math.abs(r.cleared - statement) < .005 ? "up" : "down"}>${Math.abs(r.cleared - statement) < .005 ? "it matches" : `${unit(Math.abs(r.cleared - statement))} to go`}</b>`}</p>
      <button class="button main" disabled=${lock.busy}>Finish</button><div style="flex-basis:100%"><${Problem} error=${lock.error ?? tick.error} /></div></form>`}
    ${!r ? html`<${Waiting} ...${view} />` : !r.rows.length ? html`<div class="empty"><p>${account.placeholder ? "Choose an account inside this heading to see its entries." : "No entries yet. Add one, or import a file from your bank."}</p></div>`
      : html`<div class="scroll"><table><thead><tr>${!flow && html`<th><span class="hide">On statement</span></th>`}<th>Date</th><th>Description</th><th>${flow ? "Account" : "Category"}</th><th class="num">Change</th><th class="num">Balance</th></tr></thead>
        <tbody>${r.rows.map((row) => html`<tr class="pick" key=${row.id} onClick=${() => setOpen(row)}>
          ${!flow && html`<td style="width:36px"><button class="tick ${row.state}" disabled=${row.state === "y"} aria-pressed=${row.state !== "n"} aria-label=${row.state === "y" ? "Matched to a statement" : "Tick as on the statement"}
            title=${{ n: "Not on a statement yet", c: "Ticked", y: "Matched to a statement" }[row.state]} onClick=${(e) => { e.stopPropagation(); tick.run(row); }}>${row.state === "n" ? "" : "✓"}</button></td>`}
          <td class="nowrap">${day(row.date)}</td><td><button class="plain" onClick=${(e) => { e.stopPropagation(); setOpen(row); }}>${row.description || "No description"}</button></td>
          <td class="soft">${others(row).length > 1 ? `${others(row).length} accounts` : others(row)[0] ?? ""}</td>
          <td class="num ${flow || ["credit", "liability"].includes(account.type) ? "" : row.change > 0 ? "up" : ""}">${unit(row.change, { sign: !flow })}</td><td class="num soft">${unit(row.balance)}</td></tr>`)}</tbody></table></div>
        ${r.count > r.rows.length && html`<p style="margin-top:12px"><button class="button" onClick=${() => setLimit(Math.min(limit + 300, 1000))}>Show older entries</button></p>`}`}
    ${open && html`<${EntryEditor} accounts=${accounts} transaction=${open} onClose=${() => setOpen(null)} />`}</section>`;
}

// Budget ---------------------------------------------------------------------------------

function Budget() {
  const [month, setMonth] = useState(today().slice(0, 7));
  const view = useApi(`/budget/${month}`);
  const b = view.data;
  const save = useAction(async (lines) => { await api(`/budget/${month}`, lines, "PUT"); changed(); toast("Plan saved"); });
  const usual = b?.rows.filter((r) => !r.planned && r.average) ?? [];
  const Row = ({ r }) => { const ratio = r.planned ? r.spent / r.planned : 0; const left = r.planned - r.spent; return html`<tr>
    <td><a href="#/accounts/${r.account_id}" style="color:inherit">${r.path}</a></td>
    <td style="width:34%;min-width:130px">${r.planned > 0 && html`<div class="meter" title="${number(ratio * 100, 0)}% used"><i class=${ratio > 1.0001 ? "over" : ""} style="width:${Math.min(ratio, 1) * 100}%"></i>${b.elapsed > 0 && b.elapsed < 1 && html`<b style="left:${b.elapsed * 100}%"></b>`}</div>`}</td>
    <td class="num">${money(r.spent, b.currency)}</td>
    <td style="width:130px"><input type="number" min="0" step="any" aria-label="Plan for ${r.name}" key="${month}${r.planned}" defaultValue=${r.planned || ""} placeholder=${r.average ? `usually ${number(r.average, 0)}` : "0"}
      onChange=${(e) => save.run([{ account_id: r.account_id, amount: e.target.value || 0 }])} /></td>
    <td class="num" style=${left < -.005 && r.planned ? "color:var(--peony);font-weight:600" : ""}>${r.planned ? (left < -.005 ? `${money(-left, b.currency)} over` : `${money(left, b.currency)} left`) : ""}</td></tr>`; };
  return html`<div class="page-head"><div><h1>Budget</h1><p class="soft">Decide what each category may cost in a month. A plan stays in place until you change it.</p></div>
      <div class="row push"><button class="button" aria-label="Previous month" onClick=${() => setMonth(shiftMonth(month, -1))}>‹</button><b style="min-width:130px;text-align:center">${monthName(month)}</b>
        <button class="button" aria-label="Next month" onClick=${() => setMonth(shiftMonth(month, 1))}>›</button></div></div>
    <${Problem} error=${save.error} />
    ${!b ? html`<${Waiting} ...${view} />` : html`
      <section class="sheet"><div class="sheet-head"><p><span class="figure-big">${money(b.planned - b.spent_in_plan, b.currency, { whole: true })}</span> ${b.planned >= b.spent_in_plan ? "left" : "beyond the plan"} of ${money(b.planned, b.currency, { whole: true })} planned</p>
        ${usual.length > 0 && html`<button class="button" onClick=${() => save.run(usual.map((r) => ({ account_id: r.account_id, amount: Math.ceil(r.average) })))}>Fill empty plans with my usual spending</button>`}</div>
        <div class="scroll"><table><thead><tr><th>Category</th><th>${b.elapsed > 0 && b.elapsed < 1 ? "Used so far (line marks today)" : "Used"}</th><th class="num">Spent</th><th class="num">Plan for the month</th><th class="num">Left</th></tr></thead>
          <tbody>${b.rows.map((r) => html`<${Row} key=${r.account_id} r=${r} />`)}</tbody>
          <tfoot><tr><td>All spending</td><td></td><td class="num">${money(b.spent, b.currency)}</td><td class="num">${money(b.planned, b.currency)}</td><td></td></tr></tfoot></table></div></section>`}`;
}

// Investments ----------------------------------------------------------------------------

function Investments({ accounts, status }) {
  const view = useApi("/holdings");
  const [form, setForm] = useState(null);
  const h = view.data;
  const update = useAction(async () => {
    const r = await api("/prices/refresh", {});
    changed(); toast(r.failed.length ? `No price for ${r.failed.map((f) => f.symbol).join(", ")}` : status.demo ? "The demo’s prices are already in place" : "Prices updated");
  });
  return html`<div class="page-head"><div><h1>Investments</h1><p class="soft">What you hold, what it cost and what it is worth at the latest known price.</p></div>
      <div class="row push"><button class="button" disabled=${update.busy} onClick=${() => update.run()}>${update.busy ? "Updating…" : "Update prices"}</button><button class="button main" onClick=${() => setForm({})}>Record a trade</button></div></div>
    ${update.error && html`<p class="problem">${update.error.message} ${update.error.kind === "off" && html`<a href="#/settings">Open settings</a>`}</p>`}
    ${!h ? html`<${Waiting} ...${view} />` : !h.rows.length ? html`<section class="sheet empty"><h2>Nothing here yet</h2><p>Record something you bought and OpenBloom will follow its value alongside the rest of your money.</p><button class="button main" onClick=${() => setForm({})}>Record a trade</button></section>` : html`
      <section class="sheet"><div class="sheet-head"><div><p class="figure-big">${money(h.value, h.currency)}</p>
          <p class=${tone(h.gain)}>${money(h.gain, h.currency, { sign: true })} against a cost of ${money(h.cost, h.currency)}</p></div><a href="#/terminal">Study these in the Terminal</a></div>
        <div class="scroll"><table><thead><tr><th>Holding</th><th class="num">Shares</th><th class="num">Price</th><th class="num">Value</th><th class="num">Cost</th><th class="num">Gain</th><th class="num">Share of total</th><th></th></tr></thead>
        <tbody>${h.rows.map((r) => html`<tr><td><a href="#/accounts/${r.account_id}" style="color:inherit;font-weight:600">${r.symbol}</a><br /><span class="small soft">${r.name}</span></td>
          <td class="num">${shares(r.shares)}</td><td class="num">${r.price != null ? html`${price(r.price)} <span class="soft small">${r.currency}</span><br /><span class="small soft">${day(r.price_date)}</span>` : "No price"}</td>
          <td class="num">${money(r.value, h.currency)}</td><td class="num">${money(r.cost, h.currency)}</td>
          <td class="num ${tone(r.gain)}">${money(r.gain, h.currency, { sign: true })}<br /><span class="small">${percent(r.gain_pct, 1)}</span></td><td class="num">${percent(r.weight, 1, false)}</td>
          <td class="num"><button class="button tiny" onClick=${() => setForm({ start: { symbol: r.symbol, currency: r.currency } })}>Trade</button></td></tr>`)}</tbody></table></div>
        <p class="small soft" style="margin-top:12px">Gains use average cost.${h.realised ? ` Gains already taken from sales: ${money(h.realised, h.currency)}.` : ""}</p></section>`}
    ${form && html`<${TradeForm} accounts=${accounts} market=${status.market} ...${form} onClose=${() => setForm(null)} />`}`;
}

// Goals ----------------------------------------------------------------------------------

function GoalLine({ g, cur, onDelete }) {
  const ratio = Math.max(0, Math.min(1, g.saved / g.target));
  return html`<div class="stack" style="gap:7px;padding:8px 0"><div class="row"><b>${g.name}</b><span class="push num">${money(g.saved, cur, { whole: true })} of ${money(g.target, cur, { whole: true })}</span></div>
    <div class="meter" style="height:10px" role="img" aria-label="${number(ratio * 100, 0)}% saved"><i style="width:${ratio * 100}%"></i></div>
    <p class="small soft row"><span>${ratio >= 1 ? "Reached." : g.monthly_needed != null ? `Save ${money(g.monthly_needed, cur, { whole: true })} a month to get there by ${day(g.target_date)}.` : `${money(g.target - g.saved, cur, { whole: true })} to go.`}</span>
      ${onDelete && html`<button class="plain link push" onClick=${onDelete}>Remove goal</button>`}</p></div>`;
}

function Goals({ accounts, status }) {
  const view = useApi("/goals");
  const [form, setForm] = useState(false);
  const g = view.data;
  return html`<div class="page-head"><div><h1>Goals</h1><p class="soft">Name what you’re saving for and see how much to put aside each month.</p></div><button class="button main push" onClick=${() => setForm(true)}>Add goal</button></div>
    ${!g ? html`<${Waiting} ...${view} />` : !g.rows.length ? html`<section class="sheet empty"><h2>No goals yet</h2><p>A safety net of three months’ spending is a good first one.</p></section>`
      : html`<section class="sheet" style="max-width:760px">${g.rows.map((x) => html`<${GoalLine} g=${x} cur=${g.currency} onDelete=${async () => { await api(`/goals/${x.id}`, null, "DELETE"); changed(); }} />`)}</section>`}
    ${form && html`<${GoalForm} accounts=${accounts} currency=${status.currency} onClose=${() => setForm(false)} />`}`;
}

// Reports --------------------------------------------------------------------------------

function Reports({ status, accounts }) {
  const [tab, setTab] = useState("flow");
  const [range, setRange] = useState("6");
  const this_ = today().slice(0, 7);
  const start = range === "year" ? `${this_.slice(0, 4)}-01-01` : `${shiftMonth(this_, 1 - Number(range))}-01`;
  const flow = useApi(tab === "flow" ? `/reports/statement?start=${start}` : null);
  const worth = useApi(tab === "worth" ? "/reports/net-worth?months=36" : null);
  const s = flow.data, cur = status.currency;
  const Lines = ({ title, rows, total }) => html`<tr class="group"><td colspan=${s.months.length + 2} style="font-weight:600;padding-top:18px">${title}</td></tr>
    ${rows.map((r) => html`<tr><td><a href="#/accounts/${r.account_id}" style="color:inherit">${r.path}</a></td>${r.months.map((m) => html`<td class="num soft">${m ? money(m, cur, { whole: true }) : "–"}</td>`)}<td class="num"><b>${money(r.total, cur)}</b></td></tr>`)}
    <tr><td><b>Total</b></td>${s.by_month.map((m) => html`<td class="num"><b>${money(m[title === "Income" ? "income" : "expense"], cur, { whole: true })}</b></td>`)}<td class="num"><b>${money(total, cur)}</b></td></tr>`;
  const sheetRows = accounts.filter((a) => ["asset", "bank", "cash", "stock", "liability", "credit"].includes(a.type) && (a.total || !a.placeholder) && !a.hidden);
  return html`<div class="page-head"><h1>Reports</h1><div class="segments push">${[["flow", "Income and spending"], ["worth", "What you own and owe"]].map(([id, l]) => html`<button aria-pressed=${tab === id} onClick=${() => setTab(id)}>${l}</button>`)}</div></div>
    ${tab === "flow" ? html`<div class="row wrap"><label class="row">Period <select style="width:auto" value=${range} onChange=${(e) => setRange(e.target.value)}><option value="3">3 months</option><option value="6">6 months</option><option value="12">12 months</option><option value="year">This year</option></select></label>
        <span class="push row"><button class="button" onClick=${() => print()}>Print</button><a class="button" style="text-decoration:none" href="/api/export/transactions.csv" download>Download all entries (CSV)</a></span></div>
      ${!s ? html`<${Waiting} ...${flow} />` : html`<section class="sheet"><p style="margin-bottom:12px"><span class="figure-big">${money(s.totals.saved, cur)}</span> ${s.totals.saved >= 0 ? "kept" : "overspent"} from ${day(s.start)} to ${day(s.end)}</p>
        <${InOut} rows=${s.by_month} currency=${cur} /></section>
        <section class="sheet"><div class="scroll"><table><thead><tr><th>Category</th>${s.months.map((m) => html`<th class="num">${monthName(m, "short")}</th>`)}<th class="num">Total</th></tr></thead>
          <tbody><${Lines} title="Income" rows=${s.income} total=${s.totals.income} /><${Lines} title="Spending" rows=${s.expense} total=${s.totals.expense} /></tbody></table></div></section>`}`
    : !worth.data ? html`<${Waiting} ...${worth} />` : html`<${Unpriced} list=${worth.data.unpriced} status=${status} />
      ${worth.data.rows.length > 1 && html`<section class="sheet"><h2 style="margin-bottom:12px">Net worth over time</h2><${Area} height=${230} rows=${worth.data.rows.map((r) => ({ date: r.date, value: r.net }))} currency=${cur} label="Net worth" /></section>`}
      <section class="sheet" style="max-width:760px"><h2 style="margin-bottom:8px">Today</h2><table><tbody>${sheetRows.map((a) => html`<tr><td style="padding-left:${10 + a.depth * 20}px;font-weight:${a.depth ? 400 : 600}">${a.name}</td><td class="num" style="font-weight:${a.depth ? 400 : 600}">${money(a.total, cur)}</td></tr>`)}</tbody>
        <tfoot><tr><td>Net worth</td><td class="num">${money(worth.data.rows.at(-1)?.net ?? 0, cur)}</td></tr></tfoot></table></section>`}`;
}

// Import ---------------------------------------------------------------------------------

const ROLES = { date: "Date", description: "Description", amount: "Amount", debit: "Money out", credit: "Money in" };

// A PDF is read from the positions of its letters, so everything in it can be corrected before it is saved.
function PdfNotes({ view, doubts, onUnsigned, onSwap }) {
  const n = view.rows.length;
  return html`<div class="stack" style="gap:10px">
    <p><b>Check these lines against your PDF before you add them.</b> ${view.verified === n ? "Every amount agrees with the balance printed on the statement."
      : view.verified ? `${view.verified} of ${n} amounts agree with the balance printed on the statement.`
      : "OpenBloom found no running balance to test the amounts against, so mistakes are possible."} You can change any date, description or amount here. Money out has a minus.</p>
    ${view.pictures.length > 0 && html`<p class="problem">${view.pictures.length === 1 ? "A page of this PDF is a picture" : `${view.pictures.length} pages of this PDF are pictures`}, so OpenBloom recognised the text in ${view.pictures.length === 1 ? "it" : "them"}. The balance can’t prove dates and descriptions, so compare those with your statement.</p>`}
    ${view.pictures_unread.length > 0 && html`<p class="problem">Page ${view.pictures_unread.join(", ")} ${view.pictures_unread.length === 1 ? "is a picture" : "are pictures"} and couldn’t be read here. Any entries there are missing below.</p>`}
    ${doubts > 0 && html`<p class="problem">${doubts} ${doubts === 1 ? "line needs" : "lines need"} a look, marked <b>Check</b> below. ${doubts === 1 ? "It is" : "They are"} left out until you tick ${doubts === 1 ? "it" : "them"}.</p>`}
    ${view.guessed_year && html`<p class="problem">The statement doesn’t print a year, so OpenBloom used the most recent one that fits. Check the dates.</p>`}
    <div class="row wrap">${view.no_direction && html`<label class="row">Amounts without a sign are <select style="width:auto" value=${view.unsigned} onChange=${(e) => onUnsigned(e.target.value)}><option value="">not known</option><option value="out">money out</option><option value="in">money in</option></select></label>`}
      <button class="button tiny" onClick=${onSwap}>Swap money in and money out</button></div>
    ${view.left_out.length > 0 && html`<details><summary>${view.left_out.length} ${view.left_out.length === 1 ? "line with an amount was" : "lines with amounts were"} not used</summary><ul class="small" style="padding-top:8px">${view.left_out.map((l) => html`<li>Page ${l.page}: ${l.text}</li>`)}</ul></details>`}</div>`;
}

function Unread({ view }) {
  const copy = async () => {
    try { await navigator.clipboard.writeText(view.report); toast("Report copied"); } catch { toast("Select the text and copy it yourself"); }
  };
  return html`<p class="problem" role="alert">${view.unread}</p>
    <details><summary>Help get this kind of PDF read</summary><div class="stack" style="padding-top:10px">
      <p class="soft" style="max-width:70ch">This report says how the PDF is built. Every letter is replaced with x and every digit with 9, except in column headings such as Date and Balance. Nothing is sent. Look through it, then paste it wherever you ask for help.</p>
      <textarea readonly rows="10" aria-label="Report" class="small" style="font-family:monospace;white-space:pre;overflow:auto">${view.report}</textarea>
      <div><button class="button" onClick=${copy}>Copy the report</button></div></div></details>`;
}

function PdfRow({ row: r, skip, accounts, onChange }) {
  return html`<tr class="pdf-row"><td><input type="checkbox" aria-label="Add ${r.description || "this line"}" checked=${!skip} onChange=${(e) => onChange({ skip: !e.target.checked })} /></td>
    <td><input type="date" aria-label="Date" value=${r.date} onInput=${(e) => onChange({ date: e.target.value })} /></td>
    <td><input aria-label="Description" value=${r.description} onInput=${(e) => onChange({ description: e.target.value })} />
      ${r.duplicate && html`<p class="small soft">already in your book</p>`}${r.check && html`<p class="small"><b>Check${r.page ? `, page ${r.page}` : ""}.</b> ${r.check}</p>`}</td>
    <td class="num"><input type="number" step="any" aria-label="Amount" value=${r.amount} onInput=${(e) => onChange({ amount: e.target.value })} /></td>
    <td><${AccountPicker} required=${false} placeholder="Uncategorised" aria-label="Category" accounts=${accounts} groups=${Number(r.amount) < 0 ? ["expense", "money", "debt", "income"] : ["income", "money", "debt", "expense"]} value=${r.category ?? r.category_id} onChange=${(v) => onChange({ category: v })} /></td></tr>`;
}

function Import({ accounts, status }) {
  const [account, setAccount] = useState(accounts.find((a) => a.type === "bank" && !a.placeholder)?.id ?? null);
  const [file, setFile] = useState(null);
  const [view, setView] = useState(null);
  const [picked, setPicked] = useState({});
  const [secret, setSecret] = useState("");
  const read = useAction(async (f, target = account, changes = {}) => {
    const options = f === file ? { password: secret, unsigned: view?.unsigned, ...changes } : changes;
    const form = new FormData();
    form.append("file", f); form.append("account_id", target);
    if (options.columns) form.append("columns", JSON.stringify(options.columns));
    for (const name of ["order", "password", "unsigned"]) if (options[name]) form.append(name, options[name]);
    if (f !== file) { setSecret(""); setView(null); }
    setFile(f); setPicked({});
    setView(await api("/import/preview", form));
  });
  // Lines OpenBloom isn't sure about stay out until the person has looked at them.
  const skips = (r, i) => picked[i]?.skip ?? (r.duplicate || Boolean(r.check));
  const save = useAction(async () => {
    const rows = view.rows.map((r, i) => ({ ...r, ...picked[i], category_id: picked[i]?.category ?? r.category_id, skip: skips(r, i) })).filter((r) => !r.skip);
    const done = await api("/import/commit", { account_id: account, rows });
    changed(); toast(`${done.added} ${done.added === 1 ? "entry" : "entries"} added`); setView(null); setFile(null); location.hash = `#/accounts/${account}`;
  });
  const book = useAction(async (f) => {
    const form = new FormData(); form.append("file", f);
    const r = await api("/import/gnucash", form);
    changed(); toast(`Brought in ${r.accounts} accounts and ${r.transactions} entries${r.skipped ? `. ${r.skipped} could not be read` : ""}`); go("overview");
  });
  const mark = (i, change) => setPicked({ ...picked, [i]: { ...picked[i], ...change } });
  const chosen = view ? view.rows.map((r, i) => ({ ...r, ...picked[i], skip: skips(r, i) })).filter((r) => !r.skip) : [];
  const count = chosen.length;
  const pdf = view?.format === "pdf" && !view.locked && !view.unread;
  const doubts = pdf ? view.rows.filter((r, i) => r.check && skips(r, i)).length : 0;
  const incomplete = pdf && chosen.some((r) => !r.date || r.amount === "" || !Number(r.amount));
  const sum = (sign) => chosen.reduce((t, r) => t + (Math.sign(Number(r.amount)) === sign ? Number(r.amount) : 0), 0);
  const addRow = () => {
    setPicked({ ...picked, [view.rows.length]: { skip: false } });
    setView({ ...view, rows: [...view.rows, { date: view.rows.at(-1)?.date ?? today(), amount: "", description: "", added: true }] });
  };
  const swap = () => setPicked(Object.fromEntries(view.rows.map((r, i) => {
    const amount = String(picked[i]?.amount ?? r.amount);
    return [i, { ...picked[i], amount: !amount ? "" : amount.startsWith("-") ? amount.slice(1) : `-${amount}` }];
  })));
  const cur = accounts.find((a) => a.id === account)?.commodity ?? status.currency;
  return html`<div class="page-head"><div><h1>Import</h1><p class="soft">Files are read on this computer. Nothing is uploaded anywhere.</p></div></div>
    <section class="sheet stack"><h2>From your bank</h2><p class="soft">Download a CSV, OFX, QFX or QIF file from your bank, then choose it here. If your bank only gives you a PDF statement, choose that.</p>
      <div class="pair"><${Field} label="Which account is it for?"><${AccountPicker} accounts=${accounts} groups=${["money", "debt"]} value=${account} onChange=${(v) => { setAccount(v); if (file) read.run(file, v); }} /><//>
        <${Field} label="File"><input type="file" accept=".csv,.txt,.tsv,.ofx,.qfx,.qif,.pdf" onChange=${(e) => e.target.files[0] && read.run(e.target.files[0])} /><//></div>
      ${read.busy && html`<p class="soft" role="status">Reading the file… A PDF made of pictures takes a few seconds for each page.</p>`}
      <${Problem} error=${read.error ?? save.error} />
      ${view?.locked && html`<form class="row wrap" style="align-items:flex-end" onSubmit=${(e) => { e.preventDefault(); read.run(file); }}>
        <${Field} label="This PDF needs a password" hint="Your bank tells you what it is, often in the email the statement came with. OpenBloom doesn’t keep it."><input type="password" autocomplete="off" value=${secret} onInput=${(e) => setSecret(e.target.value)} /><//>
        <button class="button main" disabled=${!secret || read.busy}>Open</button>${view.wrong_password && html`<p class="problem" role="alert">That password didn’t open it.</p>`}</form>`}
      ${view?.unread && html`<${Unread} view=${view} />`}
      ${view && !view.locked && !view.unread && html`${view.format === "csv" && html`<details open=${!view.rows.length}><summary>Columns</summary><div class="row wrap" style="padding-top:10px;align-items:flex-end">${Object.entries(ROLES).map(([role, label]) => html`<${Field} label=${label}><select value=${view.columns[role] ?? ""}
          onChange=${(e) => read.run(file, account, { order: view.order, columns: { ...view.columns, [role]: e.target.value === "" ? null : Number(e.target.value) } })}><option value="">None</option>${view.header.map((h, i) => html`<option value=${i} selected=${view.columns[role] === i}>${h || `Column ${i + 1}`}</option>`)}</select><//>`)}</div></details>`}
        ${view.order && html`<label class="row wrap">${view.ambiguous_dates && html`<b>Check the dates.</b>`} Dates are written as <select style="width:auto" value=${view.order} onChange=${(e) => read.run(file, account, { order: e.target.value, columns: view.columns })}>
          <option value="dmy">day / month / year</option><option value="mdy">month / day / year</option><option value="ymd">year / month / day</option></select></label>`}
        ${pdf && html`<${PdfNotes} view=${view} doubts=${doubts} onUnsigned=${(v) => read.run(file, account, { unsigned: v, order: view.order })} onSwap=${swap} />`}
        ${view.skipped > 0 && html`<p class="soft">${view.skipped} ${view.skipped === 1 ? "line has" : "lines have"} no date or amount and will be left out.</p>`}
        ${view.rows.length > 0 && html`<div class="scroll" style="max-height:460px;overflow:auto"><table><thead><tr><th>Add</th><th>Date</th><th>Description</th><th class="num">Amount</th><th>Category</th></tr></thead><tbody>${view.rows.map((r, i) => {
          const skip = skips(r, i);
          if (pdf) return html`<${PdfRow} key=${r.key ?? `added${i}`} row=${{ ...r, ...picked[i] }} skip=${skip} accounts=${accounts.filter((a) => a.id !== account)} onChange=${(change) => mark(i, change)} />`;
          return html`<tr key=${r.key} style=${skip ? "opacity:.5" : ""}><td><input type="checkbox" aria-label="Add ${r.description}" checked=${!skip} onChange=${(e) => mark(i, { skip: !e.target.checked })} /></td>
            <td class="nowrap">${day(r.date)}</td><td>${r.description}${r.duplicate && html` <span class="small soft">already in your book</span>`}</td><td class="num ${Number(r.amount) > 0 ? "up" : ""}">${money(Number(r.amount), cur, { sign: true })}</td>
            <td style="min-width:200px"><${AccountPicker} required=${false} placeholder="Uncategorised" accounts=${accounts.filter((a) => a.id !== account)} groups=${Number(r.amount) < 0 ? ["expense", "money", "debt", "income"] : ["income", "money", "debt", "expense"]} value=${picked[i]?.category ?? r.category_id} onChange=${(v) => mark(i, { category: v })} /></td></tr>`; })}</tbody></table></div>
        ${pdf && html`<p>Ticked: <b class="up">${money(sum(1), cur)}</b> in, <b>${money(-sum(-1), cur)}</b> out. <span class="soft">Compare these with the totals on your statement.</span></p>
          ${incomplete && html`<p class="problem">Every ticked line needs a date and an amount.</p>`}`}
        <div class="row wrap">${pdf && html`<button class="button" onClick=${addRow}>Add a missing line</button>`}<button class="button main" disabled=${!count || save.busy || incomplete} onClick=${() => save.run()}>Add ${count} ${count === 1 ? "entry" : "entries"}</button></div>`}`}
    </section>
    <section class="sheet stack"><h2>From GnuCash</h2><p class="soft" style="max-width:70ch">Bring over a whole book: accounts, entries, splits and prices. It works with books saved as XML or SQLite, and only into an OpenBloom book that has no entries yet. Your GnuCash file is not changed.</p>
      <input type="file" aria-label="GnuCash book" disabled=${book.busy} onChange=${(e) => e.target.files[0] && book.run(e.target.files[0])} /><${Problem} error=${book.error} /></section>`;
}
