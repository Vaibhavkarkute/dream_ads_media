/**
 * The API serialises naive UTC datetimes (``2026-12-02T08:15:05``, no ``Z``). ``new Date()`` would read those as
 * the browser's local time, shifting every timestamp by the UTC offset (5h30m in India). Parse them as UTC and
 * display them in Indian Standard Time.
 */
const OFFSET = /(Z|[+-]\d{2}:?\d{2})$/i;

export function parseServerTime(value: string | null | undefined): Date | null {
  if (!value) return null;
  const text = value.trim();
  const date = new Date(/T\d{2}:\d{2}/.test(text) && !OFFSET.test(text) ? `${text}Z` : text);
  return Number.isNaN(date.getTime()) ? null : date;
}

const DATE_TIME = new Intl.DateTimeFormat('en-IN', {
  day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata',
});
const TIME = new Intl.DateTimeFormat('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
const DATE = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' });

/** "02 Dec 2026, 01:45 pm" in IST, or the fallback when the value is missing or invalid. */
export function formatServerDateTime(value: string | null | undefined, fallback = ''): string {
  const date = parseServerTime(value);
  return date ? DATE_TIME.format(date) : fallback;
}

/** "01:45 pm" in IST. */
export function formatServerTimeOfDay(value: string | null | undefined, fallback = ''): string {
  const date = parseServerTime(value);
  return date ? TIME.format(date) : fallback;
}

/** "02 Dec 2026" in IST. */
export function formatServerDate(value: string | null | undefined, fallback = ''): string {
  const date = parseServerTime(value);
  return date ? DATE.format(date) : fallback;
}
