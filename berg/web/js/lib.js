// Shared helpers: requests, formatting, small components.
import { html, useState, useEffect, useRef, useCallback } from "/vendor/preact-htm.js";

export { html };

// Choices the browser remembered when the app was called OpenBloom.
try {
  for (const key of Object.keys(localStorage)) if (key.startsWith("openbloom.")) {
    const name = key.replace("openbloom.", "berg.");
    if (localStorage.getItem(name) == null) localStorage.setItem(name, localStorage.getItem(key));
    localStorage.removeItem(key);
  }
} catch { /* storage is optional */ }

export { render, useState, useEffect, useRef, useMemo, useCallback, useLayoutEffect, useErrorBoundary } from "/vendor/preact-htm.js";

export class ApiError extends Error {
  constructor(message, kind) { super(message); this.kind = kind; }
}

export async function api(path, body, method) {
  const form = body instanceof FormData;
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method: method ?? (body ? "POST" : "GET"),
      headers: { "X-Berg": "1", ...(body && !form ? { "Content-Type": "application/json" } : {}) },
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Berg has stopped. Start it again, then reload this page.", "stopped");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(data.error ?? "Something went wrong. Try again.", data.kind);
  return data;
}

// Any change to the book calls changed(); every open view then reads its figures again.
const listeners = new Set();
export const changed = () => listeners.forEach((f) => f());
export function useBookVersion() {
  const [version, set] = useState(0);
  useEffect(() => {
    const f = () => set((v) => v + 1);
    listeners.add(f);
    return () => listeners.delete(f);
  }, []);
  return version;
}

export function useApi(path, { every = 0 } = {}) {
  const [state, set] = useState({ loading: true });
  const [turn, setTurn] = useState(0);
  const version = useBookVersion();
  const last = useRef(null);
  useEffect(() => {
    if (!path) { set({ loading: false }); return; }
    let live = true;
    const fresh = last.current !== path;
    last.current = path;
    if (fresh) set({ loading: true });
    const load = () => api(path).then(
      (data) => live && set({ data, loading: false }),
      (error) => live && set((old) => ({ data: fresh ? undefined : old.data, error, loading: false })),
    );
    load();
    const timer = every && setInterval(() => document.visibilityState === "visible" && load(), every);
    return () => { live = false; clearInterval(timer); };
  }, [path, turn, version, every]);
  return { ...state, reload: useCallback(() => setTurn((t) => t + 1), []) };
}

// Formatting -------------------------------------------------------------------------

const cache = new Map();
const formatter = (key, make) => cache.get(key) ?? (cache.set(key, make()), cache.get(key));

export function money(value, currency, { whole = false, sign = false } = {}) {
  if (value == null) return "–";
  const f = formatter(`m${currency}${whole}${sign}`, () => {
    const options = { style: "currency", currency, currencyDisplay: "narrowSymbol", signDisplay: sign ? "exceptZero" : "negative" };
    return new Intl.NumberFormat(undefined, whole ? { ...options, maximumFractionDigits: 0 } : options);
  });
  return f.format(value).replace("-", "−");
}
export function number(value, digits = 2, sign = false) {
  if (value == null) return "–";
  return formatter(`n${digits}${sign}`, () => new Intl.NumberFormat(undefined, {
    minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: sign ? "exceptZero" : "negative",
  })).format(value).replace("-", "−");
}
export const shares = (v) => formatter("shares", () => new Intl.NumberFormat(undefined, { maximumFractionDigits: 8 })).format(v);
export const percent = (v, digits = 2, sign = true) => v == null ? "–" : `${number(v, digits, sign)}%`;
export const compact = (v) => v == null ? "–" : formatter("compact", () =>
  new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 })).format(v).replace("-", "−");
export const priceDigits = (v) => { const size = Math.abs(v ?? 0); return size >= 10 || !size ? 2 : size >= 0.01 ? 4 : 8; };
export const price = (v) => number(v, priceDigits(v));
export const tone = (v) => v > 0 ? "up" : v < 0 ? "down" : "";
export const arrow = (v) => v > 0 ? "▲" : v < 0 ? "▼" : "";

const asDate = (iso) => new Date(`${iso.length === 7 ? `${iso}-01` : iso}T12:00:00`);
export const day = (iso) => iso ? asDate(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "";
export const shortDay = (iso) => asDate(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
export const monthName = (iso, style = "long") => asDate(iso).toLocaleDateString(undefined, { month: style, ...(style === "long" ? { year: "numeric" } : {}) });
export const clock = (seconds) => new Date(seconds * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
export function shiftMonth(month, by) {
  const [y, m] = month.split("-").map(Number);
  const i = y * 12 + m - 1 + by;
  return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
}

// Pieces -----------------------------------------------------------------------------

export function Dialog({ title, onClose, wide, children }) {
  const ref = useRef();
  useEffect(() => { ref.current.showModal(); }, []);
  return html`<dialog ref=${ref} class=${wide ? "wide" : ""} aria-label=${title}
      onCancel=${(e) => { e.preventDefault(); onClose(); }}
      onMouseDown=${(e) => { if (e.target === ref.current) ref.current.pressed = true; }}
      onMouseUp=${(e) => { if (e.target === ref.current && ref.current.pressed) onClose(); ref.current.pressed = false; }}>
    <div class="dialog"><div class="row"><h2>${title}</h2>
      <button class="icon push" aria-label="Close" onClick=${onClose}>✕</button></div>${children}</div></dialog>`;
}

export const Field = ({ label, hint, children, class: c = "" }) =>
  html`<label class="field ${c}"><span>${label}</span>${children}${hint && html`<small>${hint}</small>`}</label>`;

export const Problem = ({ error }) => error ? html`<p class="problem" role="alert">${error.message ?? error}</p>` : null;

let showToast = () => {};
export const toast = (text) => showToast(text);
export function Toasts() {
  const [text, set] = useState("");
  useEffect(() => {
    let timer;
    showToast = (t) => { set(t); clearTimeout(timer); timer = setTimeout(() => set(""), 3800); };
  }, []);
  return html`<div role="status" aria-live="polite">${text && html`<div class="toast">${text}</div>`}</div>`;
}

// Runs an action once at a time and keeps its error for display.
export function useAction(action) {
  const [state, set] = useState({ busy: false });
  const run = async (...args) => {
    if (state.busy) return;
    set({ busy: true });
    try { await action(...args); set({ busy: false }); } catch (error) { set({ busy: false, error }); }
  };
  return { ...state, run };
}

const GROUP_NAMES = { money: "Accounts", debt: "Debts", income: "Income", expense: "Spending", equity: "Equity", stock: "Investments" };
export const groupOf = (type) => ["asset", "bank", "cash"].includes(type) ? "money" : ["liability", "credit"].includes(type) ? "debt" : type;

export function AccountPicker({ accounts, groups, value, onChange, placeholder = "Choose", required = true, ...rest }) {
  const open = accounts.filter((a) => !a.placeholder && (!a.hidden || a.id === value));
  return html`<select value=${value ?? ""} required=${required} ...${rest}
      onChange=${(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
    <option value="" disabled=${required}>${placeholder}</option>
    ${groups.map((g) => {
      const rows = open.filter((a) => groupOf(a.type) === g);
      return rows.length ? html`<optgroup label=${GROUP_NAMES[g]}>${rows.map((a) =>
        html`<option value=${a.id} selected=${a.id === value}>${a.path.includes(" › ") ? a.path.split(" › ").slice(1).join(" › ") : a.name}</option>`)}</optgroup>` : null;
    })}</select>`;
}

export const CURRENCIES = ["USD", "EUR", "GBP", "INR", "JPY", "CNY", "CAD", "AUD", "CHF", "AED", "BRL", "CZK", "DKK", "HKD", "HUF", "IDR", "ILS",
  "KRW", "MXN", "MYR", "NGN", "NOK", "NZD", "PHP", "PKR", "PLN", "RON", "SAR", "SEK", "SGD", "THB", "TRY", "TWD", "UAH", "VND", "ZAR"];
export function currencyName(code) {
  try { return new Intl.DisplayNames(undefined, { type: "currency" }).of(code); } catch { return code; }
}
export const CurrencyPicker = ({ value, onChange }) => {
  const all = [...new Set([value, ...CURRENCIES, ...(Intl.supportedValuesOf?.("currency") ?? [])])].filter(Boolean);
  return html`<select value=${value} onChange=${(e) => onChange(e.target.value)}>
    ${all.map((c) => html`<option value=${c} selected=${c === value}>${c}, ${currencyName(c)}</option>`)}</select>`;
};
export function localCurrency() {
  const region = new Intl.Locale(navigator.language).maximize().region;
  const map = { US: "USD", GB: "GBP", IN: "INR", JP: "JPY", CN: "CNY", CA: "CAD", AU: "AUD", CH: "CHF", AE: "AED", BR: "BRL", CZ: "CZK", DK: "DKK",
    HK: "HKD", HU: "HUF", ID: "IDR", IL: "ILS", KR: "KRW", MX: "MXN", MY: "MYR", NG: "NGN", NO: "NOK", NZ: "NZD", PH: "PHP", PK: "PKR", PL: "PLN",
    RO: "RON", SA: "SAR", SE: "SEK", SG: "SGD", TH: "THB", TR: "TRY", TW: "TWD", UA: "UAH", VN: "VND", ZA: "ZAR" };
  const euro = ["DE", "FR", "ES", "IT", "NL", "BE", "AT", "IE", "PT", "FI", "GR", "SK", "SI", "LT", "LV", "EE", "LU", "MT", "CY", "HR"];
  return map[region] ?? (euro.includes(region) ? "EUR" : "USD");
}

export const YahooNotice = () => html`<span>Prices come from Yahoo Finance through yfinance, an unofficial library. Yahoo’s terms restrict
  automated access and yfinance describes the data as for personal use only. Berg sends ticker symbols and currency pairs, never your balances or transactions.</span>`;
