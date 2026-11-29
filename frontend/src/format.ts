/** "20.000" → "20", "1.500" → "1.5" */
export const formatQuantity = (value: string) => String(Number(value));

export const label = (value: string) => {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** Today in the user's own timezone, formatted for <input type="date">. */
export function todayInput(): string {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

/** Estimates are shown to one decimal place at most: "168.333" → "168.3" */
export const formatAmount = (value: string | number) =>
  Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 });

/** A moment in the user's own timezone, formatted for <input type="datetime-local">. */
export function toLocalInput(moment: Date): string {
  const local = new Date(moment.getTime() - moment.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

const PLURALS: Record<string, string> = { unit: "units", pack: "packs", litre: "litres" };

/** "1 unit", "6 units", "2.5 kg" */
export function formatUnit(quantity: string | number, unit: string): string {
  const word = Number(quantity) === 1 ? unit : (PLURALS[unit] ?? unit);
  const amount = Number(quantity).toLocaleString(undefined, { maximumFractionDigits: 3 });
  return `${amount} ${word}`;
}

/** Totals in different units are listed side by side, never added. */
export const formatTotals = (totals: { unit: string; quantity: string }[]) =>
  totals.map((total) => formatUnit(total.quantity, total.unit)).join(" · ") || "0";

/** No currency symbol: the application does not know the shop's currency. */
export const formatMoney = (value: string | number) =>
  Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** "2026-11-23" → "23 Nov", without shifting the date across timezones. */
export const formatDay = (value: string) =>
  new Date(`${value}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });
