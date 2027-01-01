/**
 * Runs as a bookmarklet on the momox page the user has open, so it must be self-contained.
 * It reads that page only, sends no request and hands the result to mybib in the URL fragment.
 */
function readOffer(target: string): void {
  // momox also uses hyphenated addresses such as /offer/978-0066620732.
  const ean = /^\/offer\/([\d-]+)/.exec(location.pathname)?.[1].replace(/-/g, '') ?? '';
  if (!/(^|\.)momox\.(at|de)$/.test(location.hostname) || !/^\d{8,13}$/.test(ean)) {
    alert('mybib: momox.at/offer/…?');
    return;
  }
  const heading = document.querySelector('h1');
  let price = '';
  // Smallest block around the title with an offer. Several offers would include the
  // "Top Ankäufe" of other products: then leave the price empty instead of guessing.
  for (let box: HTMLElement | null = heading; box; box = box.parentElement) {
    const parts = box.innerText.split(/du\s+erhältst/i);
    if (parts.length < 2) continue;
    if (parts.length === 2) {
      price = /^[\s:]*(?:€\s*)?(\d{1,4}[.,]\d{2})(?!\d)/.exec(parts[1])?.[1] ?? '';
    }
    break;
  }
  const data = new URLSearchParams({
    ean,
    price: price.replace(',', '.'),
    title: (heading?.innerText ?? '').trim().slice(0, 200)
  });
  location.href = `${target}/momox#${data}`;
}

export function bookmarklet(origin: string): string {
  return `javascript:${encodeURIComponent(`(${readOffer})(${JSON.stringify(origin)})`)}`;
}

export interface Capture {
  ean: string;
  price: number | undefined;
  title: string;
}

/** Any site can link here with a fragment: validate it and let the user confirm. */
export function parseCapture(hash: string): Capture | null {
  const data = new URLSearchParams(hash.replace(/^#/, ''));
  const ean = data.get('ean') ?? '';
  if (!/^(\d{8}|\d{10}|\d{12,13})$/.test(ean)) return null;
  const text = data.get('price') ?? '';
  const price = /^\d{1,4}\.\d{2}$/.test(text) && Number(text) > 0 ? Number(text) : undefined;
  return { ean, price, title: (data.get('title') ?? '').slice(0, 200) };
}
