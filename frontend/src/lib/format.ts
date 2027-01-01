export function parseUtc(value: string | null | undefined): Date | null {
  if (!value) return null;
  const iso = value.endsWith('Z') || value.includes('+') ? value : `${value}Z`;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(value: string | null | undefined, locale: string): string {
  const date = parseUtc(value);
  if (!date) return '—';
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short'
  }).format(date);
}

export function formatDate(value: string | null | undefined, locale: string): string {
  if (!value) return '—';
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium' }).format(date);
}

export function formatPrice(
  price: number | null | undefined,
  currency: string,
  locale: string
): string {
  if (price === null || price === undefined) return '—';
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: currency || 'EUR'
  }).format(price);
}

export function localeFor(lang: string): string {
  return lang === 'de' ? 'de-DE' : 'en-GB';
}
