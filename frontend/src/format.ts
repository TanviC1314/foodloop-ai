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
