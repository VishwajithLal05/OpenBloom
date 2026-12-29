// Forms that write to the book.
import { html, useState, useEffect, api, changed, toast, today, money, Dialog, Field, Problem, AccountPicker, CurrencyPicker, useAction, useApi, groupOf } from "/js/lib.js";

const KINDS = {
  spend: { tab: "Spent", what: "What was it for?", other: ["expense", "debt"], otherLabel: "Category", from: "Paid from", done: "Spending added" },
  receive: { tab: "Received", what: "Who paid you?", other: ["income"], otherLabel: "Kind of income", from: "Paid into", done: "Income added" },
  move: { tab: "Moved", what: "Note", other: ["money", "debt"], otherLabel: "To", from: "From", done: "Transfer added" },
};
const remember = (key, value) => { try { value == null ? 0 : localStorage.setItem(`openbloom.${key}`, value); return localStorage.getItem(`openbloom.${key}`); } catch { return null; } };

export function QuickEntry({ onClose, accounts, startKind = "spend", startAccount }) {
  const [kind, setKind] = useState(startKind);
  const [detail, setDetail] = useState(false);
  const usable = accounts.filter((a) => !a.placeholder && !a.hidden && ["money", "debt"].includes(groupOf(a.type)));
  const last = Number(remember("account"));
  const [form, setForm] = useState({
    amount: "", date: today(), description: "", other: null, otherAmount: "",
    account: usable.find((a) => a.id === (startAccount ?? last))?.id ?? usable.find((a) => a.type === "bank")?.id ?? usable[0]?.id ?? null,
  });
  const put = (key) => (value) => setForm((f) => ({ ...f, [key]: value?.target ? value.target.value : value }));
  const k = KINDS[kind];
  const account = accounts.find((a) => a.id === form.account), other = accounts.find((a) => a.id === form.other);
  const mixed = account && other && account.commodity !== other.commodity;
  const save = useAction(async (again) => {
    await api("/quick", { kind, amount: form.amount, account_id: form.account, other_id: form.other, date: form.date,
      description: form.description, other_amount: mixed ? form.otherAmount : null });
    remember("account", form.account);
    changed(); toast(k.done);
    if (again) { setForm((f) => ({ ...f, amount: "", description: "", otherAmount: "" })); document.getElementById("entry-amount")?.focus(); } else onClose();
  });
  if (detail) return html`<${EntryEditor} accounts=${accounts} onClose=${onClose} />`;
  return html`<${Dialog} title="Add money in or out" onClose=${onClose}>
    <div class="segments" style="justify-self:start">${Object.entries(KINDS).map(([id, v]) => html`<button type="button" aria-pressed=${id === kind}
      onClick=${() => { setKind(id); put("other")(null); }}>${v.tab}</button>`)}</div>
    <form onSubmit=${(e) => { e.preventDefault(); save.run(e.submitter?.value === "again"); }}>
      <div class="pair">
        <${Field} label="Amount in ${account?.commodity ?? ""}" class="amount-field"><input id="entry-amount" autofocus required type="number" min="0" step="any" inputmode="decimal" placeholder="0" value=${form.amount} onInput=${put("amount")} /><//>
        <${Field} label="Date"><input type="date" required value=${form.date} onInput=${put("date")} style="height:60px" /><//>
      </div>
      <${Field} label=${k.what}><input value=${form.description} onInput=${put("description")} autocomplete="off" /><//>
      <div class="pair">
        <${Field} label=${k.from}><${AccountPicker} accounts=${accounts} groups=${["money", "debt"]} value=${form.account} onChange=${put("account")} /><//>
        <${Field} label=${k.otherLabel}><${AccountPicker} accounts=${accounts.filter((a) => a.id !== form.account)} groups=${k.other} value=${form.other} onChange=${put("other")} /><//>
      </div>
      ${mixed && html`<${Field} label="Amount in ${other.commodity}" hint="The two accounts use different currencies."><input required type="number" min="0" step="any" value=${form.otherAmount} onInput=${put("otherAmount")} /><//>`}
      <${Problem} error=${save.error} />
      <div class="row wrap"><button class="button main" disabled=${save.busy}>Add</button><button class="button" value="again" disabled=${save.busy}>Add another</button>
        <button type="button" class="plain link push small" onClick=${() => setDetail(true)}>Split across categories</button></div>
    </form><//>`;
}

/** Full double-entry editor for new or existing transactions. */
export function EntryEditor({ accounts, transaction, onClose }) {
  const t = transaction;
  const base = accounts.find((a) => a.type === "bank")?.commodity ?? "USD";
  const blank = { account_id: null, memo: "", value: "", quantity: "", reconciled: "n" };
  const [form, setForm] = useState({ date: t?.date ?? today(), description: t?.description ?? "", num: t?.num ?? "", notes: t?.notes ?? "", currency: t?.currency ?? base });
  const [splits, setSplits] = useState(t ? t.splits.map((s) => ({ ...s, value: String(s.value), quantity: String(s.quantity) })) : [{ ...blank }, { ...blank }]);
  const byId = new Map(accounts.map((a) => [a.id, a]));
  const put = (key) => (e) => setForm({ ...form, [key]: e.target?.value ?? e });
  const edit = (i, change) => setSplits(splits.map((s, j) => j === i ? { ...s, ...change } : s));
  const foreign = (s) => s.account_id && byId.get(s.account_id)?.commodity !== form.currency;
  const off = splits.reduce((sum, s) => sum + (Number(s.value) || 0), 0);
  const balanced = Math.abs(off) < 1e-6;
  const save = useAction(async () => {
    const body = { ...form, splits: splits.filter((s) => s.account_id).map((s) => ({ account_id: s.account_id, memo: s.memo, reconciled: s.reconciled,
      value: s.value || "0", quantity: foreign(s) ? s.quantity || null : null })) };
    await api(t ? `/transactions/${t.id}` : "/transactions", body, t ? "PUT" : "POST");
    changed(); toast(t ? "Changes saved" : "Entry added"); onClose();
  });
  const remove = useAction(async () => { await api(`/transactions/${t.id}`, null, "DELETE"); changed(); toast("Entry deleted"); onClose(); });
  const [sure, setSure] = useState(false);
  return html`<${Dialog} title=${t ? "Edit entry" : "Add a split entry"} onClose=${onClose} wide>
    <form onSubmit=${(e) => { e.preventDefault(); save.run(); }}>
      <div class="pair" style="grid-template-columns:150px 1fr 90px"><${Field} label="Date"><input type="date" required value=${form.date} onInput=${put("date")} /><//>
        <${Field} label="Description"><input value=${form.description} onInput=${put("description")} /><//>
        <${Field} label="Currency"><input value=${form.currency} maxlength="3" onInput=${(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })} /><//></div>
      <div class="stack" style="gap:8px">
        <p class="small soft">Money arriving in an account is positive and money leaving is negative. The lines must add up to zero.</p>
        ${splits.map((s, i) => html`<div class="split" key=${i}>
          <${AccountPicker} aria-label="Account ${i + 1}" accounts=${accounts} groups=${["money", "debt", "expense", "income", "stock", "equity"]} value=${s.account_id} onChange=${(v) => edit(i, { account_id: v })} />
          <input aria-label="Memo ${i + 1}" placeholder="Memo" value=${s.memo} onInput=${(e) => edit(i, { memo: e.target.value })} />
          <input aria-label="Amount ${i + 1}" type="number" step="any" placeholder=${balanced ? "Amount" : String(Number((-off).toFixed(3)))} value=${s.value} onInput=${(e) => edit(i, { value: e.target.value })} class="num" />
          ${foreign(s) ? html`<input aria-label="${byId.get(s.account_id).commodity} ${i + 1}" type="number" step="any" required placeholder=${byId.get(s.account_id).commodity} title="Amount in ${byId.get(s.account_id).commodity}" value=${s.quantity} onInput=${(e) => edit(i, { quantity: e.target.value })} class="num" />` : html`<span></span>`}
          <button type="button" class="icon" aria-label="Remove line ${i + 1}" disabled=${splits.length < 3} onClick=${() => setSplits(splits.filter((_, j) => j !== i))}>✕</button></div>`)}
        <div class="row"><button type="button" class="button tiny" onClick=${() => setSplits([...splits, { ...blank, value: balanced ? "" : String(Number((-off).toFixed(3))) }])}>Add line</button>
          <span class="push small ${balanced ? "soft" : "down"}">${balanced ? "Both sides match" : `Still to assign: ${Number((-off).toFixed(3))} ${form.currency}`}</span></div>
      </div>
      <${Field} label="Notes"><input value=${form.notes} onInput=${put("notes")} /><//>
      <${Problem} error=${save.error ?? remove.error} />
      <div class="row"><button class="button main" disabled=${save.busy || !balanced}>${t ? "Save changes" : "Add entry"}</button>
        ${t && html`<button type="button" class="button danger push" onClick=${() => sure ? remove.run() : setSure(true)}>${sure ? "Yes, delete this entry" : "Delete entry"}</button>`}</div>
    </form><//>`;
}

const TYPES = { bank: "Bank account", cash: "Cash", credit: "Credit card", liability: "Loan or other debt", asset: "Something you own", expense: "Spending category", income: "Income category", stock: "Investment", equity: "Equity" };

export function AccountForm({ accounts, account, onClose, startType = "bank" }) {
  const a = account;
  const [form, setForm] = useState({ name: a?.name ?? "", type: a?.type ?? startType, parent_id: a?.parent_id ?? null,
    currency: a?.currency ?? accounts[0]?.currency ?? "USD", symbol: "", opening: "", opening_date: today(), placeholder: false, notes: a?.notes ?? "" });
  const put = (key) => (e) => setForm({ ...form, [key]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });
  const group = groupOf(form.type) === "stock" ? "money" : groupOf(form.type);
  const inside = new Set();
  if (a) accounts.forEach((x) => { if (x.id === a.id || inside.has(x.parent_id)) inside.add(x.id); });
  const parents = accounts.filter((x) => (groupOf(x.type) === "stock" ? "money" : groupOf(x.type)) === group && !inside.has(x.id) && x.type !== "stock");
  const parent = parents.some((p) => p.id === form.parent_id) ? form.parent_id : a ? null : parents.find((p) => p.depth === 0)?.id ?? null;
  const save = useAction(async () => {
    if (a) await api(`/accounts/${a.id}`, { name: form.name, parent_id: parent, notes: form.notes }, "PATCH");
    else await api("/accounts", { ...form, parent_id: parent, opening: form.opening || null, symbol: form.symbol || null });
    changed(); toast(a ? "Changes saved" : "Account added"); onClose();
  });
  const hide = useAction(async () => { await api(`/accounts/${a.id}`, { hidden: !a.hidden }, "PATCH"); changed(); toast(a.hidden ? "Account shown again" : "Account hidden"); onClose(); });
  const remove = useAction(async () => { await api(`/accounts/${a.id}`, null, "DELETE"); changed(); toast("Account deleted"); location.hash = "#/accounts"; onClose(); });
  return html`<${Dialog} title=${a ? "Edit account" : "Add an account"} onClose=${onClose}>
    <form onSubmit=${(e) => { e.preventDefault(); save.run(); }}>
      <${Field} label="Name"><input autofocus required value=${form.name} onInput=${put("name")} /><//>
      <div class="pair">
        ${!a && html`<${Field} label="Kind"><select value=${form.type} onChange=${put("type")}>${Object.entries(TYPES).filter(([k]) => k !== "stock").map(([k, v]) => html`<option value=${k} selected=${k === form.type}>${v}</option>`)}</select><//>`}
        <${Field} label="Inside"><select value=${parent ?? ""} onChange=${(e) => put("parent_id")(Number(e.target.value) || null)}>
          ${!parents.some((p) => p.depth === 0) && html`<option value="">Top level</option>`}
          ${a && parent == null && html`<option value="">Top level</option>`}
          ${parents.map((p) => html`<option value=${p.id} selected=${p.id === parent}>${p.path}</option>`)}</select><//>
      </div>
      ${!a && html`<${Field} label="Currency"><${CurrencyPicker} value=${form.currency} onChange=${put("currency")} /><//>`}
      ${!a && !form.placeholder && ["money", "debt"].includes(group) && html`<div class="pair">
        <${Field} label=${group === "debt" ? "What you owe now" : "Balance now"}><input type="number" step="any" placeholder="0" value=${form.opening} onInput=${put("opening")} /><//>
        <${Field} label="As of"><input type="date" value=${form.opening_date} onInput=${put("opening_date")} /><//></div>`}
      ${!a && html`<label class="check"><input type="checkbox" checked=${form.placeholder} onChange=${put("placeholder")} /><span>Use only as a heading for other accounts</span></label>`}
      <${Field} label="Notes"><input value=${form.notes} onInput=${put("notes")} /><//>
      <${Problem} error=${save.error ?? hide.error ?? remove.error} />
      <div class="row wrap"><button class="button main" disabled=${save.busy}>${a ? "Save changes" : "Add account"}</button>
        ${a && html`<span class="push row"><button type="button" class="button" onClick=${() => hide.run()}>${a.hidden ? "Show again" : "Hide"}</button>
          <button type="button" class="button danger" onClick=${() => remove.run()}>Delete</button></span>`}</div>
    </form><//>`;
}

export function TradeForm({ accounts, onClose, market, start = {} }) {
  const cash = accounts.filter((a) => !a.placeholder && !a.hidden && ["bank", "cash", "asset"].includes(a.type));
  const [form, setForm] = useState({ action: "buy", symbol: "", name: "", currency: accounts[0]?.currency ?? "USD", shares: "", price: "", fee: "", amount: "", date: today(),
    cash_account_id: cash[0]?.id ?? null, ...start });
  const put = (key) => (e) => setForm((f) => ({ ...f, [key]: e?.target ? e.target.value : e }));
  const [hint, setHint] = useState("");
  const look = async () => {
    if (!form.symbol || market.source === "off") return;
    try {
      const q = (await api(`/market/quotes?symbols=${encodeURIComponent(form.symbol)}`)).quotes[0];
      setForm((f) => ({ ...f, name: f.name || q.name, currency: q.currency || f.currency, price: f.price || String(Number(q.price.toFixed(4))) }));
      setHint(`${q.name}, latest price ${money(q.price, q.currency || form.currency)}`);
    } catch (error) { setHint(error.message); }
  };
  useEffect(() => { if (start.symbol) look(); }, []);
  const save = useAction(async () => {
    await api("/trades", { ...form, shares: form.shares || 0, price: form.price || 0, fee: form.fee || 0, amount: form.amount || 0 });
    changed(); toast({ buy: "Purchase added", sell: "Sale added", dividend: "Dividend added" }[form.action]); onClose();
  });
  const total = (Number(form.shares) || 0) * (Number(form.price) || 0) + (form.action === "buy" ? 1 : -1) * (Number(form.fee) || 0);
  return html`<${Dialog} title="Record an investment" onClose=${onClose}>
    <div class="segments" style="justify-self:start">${[["buy", "Bought"], ["sell", "Sold"], ["dividend", "Dividend"]].map(([id, label]) =>
      html`<button type="button" aria-pressed=${form.action === id} onClick=${() => put("action")(id)}>${label}</button>`)}</div>
    <form onSubmit=${(e) => { e.preventDefault(); save.run(); }}>
      <div class="pair"><${Field} label="Ticker symbol" hint=${hint}><input autofocus required value=${form.symbol} onInput=${put("symbol")} onBlur=${look} autocapitalize="characters" /><//>
        <${Field} label="Date"><input type="date" required value=${form.date} onInput=${put("date")} /><//></div>
      ${form.action === "dividend" ? html`<${Field} label="Amount received"><input type="number" min="0" step="any" required value=${form.amount} onInput=${put("amount")} /><//>` : html`
        <div class="pair" style="grid-template-columns:repeat(3,1fr)"><${Field} label="Shares"><input type="number" min="0" step="any" required value=${form.shares} onInput=${put("shares")} /><//>
          <${Field} label="Price each"><input type="number" min="0" step="any" required value=${form.price} onInput=${put("price")} /><//>
          <${Field} label="Fee"><input type="number" min="0" step="any" value=${form.fee} onInput=${put("fee")} placeholder="0" /><//></div>`}
      <div class="pair"><${Field} label=${form.action === "buy" ? "Paid from" : "Paid into"}><${AccountPicker} accounts=${cash} groups=${["money"]} value=${form.cash_account_id} onChange=${put("cash_account_id")} /><//>
        <${Field} label="Currency"><${CurrencyPicker} value=${form.currency} onChange=${put("currency")} /><//></div>
      ${form.action !== "dividend" && total > 0 && html`<p>${form.action === "buy" ? "Total cost" : "You receive"}: <b>${money(total, form.currency)}</b></p>`}
      <${Problem} error=${save.error} />
      <div><button class="button main" disabled=${save.busy}>${{ buy: "Add purchase", sell: "Add sale", dividend: "Add dividend" }[form.action]}</button></div>
    </form><//>`;
}

export function GoalForm({ accounts, currency, onClose }) {
  const [form, setForm] = useState({ name: "", target: "", target_date: "", account_id: accounts.find((a) => a.name === "Savings")?.id ?? null });
  const put = (key) => (e) => setForm({ ...form, [key]: e?.target ? e.target.value : e });
  const save = useAction(async () => { await api("/goals", { ...form, target_date: form.target_date || null }); changed(); toast("Goal added"); onClose(); });
  return html`<${Dialog} title="Add a savings goal" onClose=${onClose}><form onSubmit=${(e) => { e.preventDefault(); save.run(); }}>
    <${Field} label="What are you saving for?"><input autofocus required value=${form.name} onInput=${put("name")} /><//>
    <div class="pair"><${Field} label="Amount in ${currency}"><input required type="number" min="0" step="any" value=${form.target} onInput=${put("target")} /><//>
      <${Field} label="By (optional)"><input type="date" min=${today()} value=${form.target_date} onInput=${put("target_date")} /><//></div>
    <${Field} label="Account that holds it" hint="The account’s whole balance counts towards the goal."><${AccountPicker} accounts=${accounts} groups=${["money", "stock"]} value=${form.account_id} onChange=${put("account_id")} /><//>
    <${Problem} error=${save.error} /><div><button class="button main" disabled=${save.busy}>Add goal</button></div></form><//>`;
}

export const useAccounts = () => useApi("/accounts");
