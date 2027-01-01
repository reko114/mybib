/** Expand a scanned UPC-E, preserving the number system and check digit. */
export function expandUpcE(code: string): string {
  if (!/^[01]\d{7}$/.test(code)) return code;
  const [system, a, b, c, d, e, last, check] = code;
  switch (last) {
    case '0':
    case '1':
    case '2':
      return `${system}${a}${b}${last}0000${c}${d}${e}${check}`;
    case '3':
      return `${system}${a}${b}${c}00000${d}${e}${check}`;
    case '4':
      return `${system}${a}${b}${c}${d}00000${e}${check}`;
    default:
      return `${system}${a}${b}${c}${d}${e}0000${last}${check}`;
  }
}

/** Normalize ISBN-10, UPC-A or EAN to the code used by buyback sites; '' if invalid. */
export function toEan(value: string): string {
  const code = value.replace(/[\s-]/g, '').toUpperCase();
  if (/^\d{9}[\dX]$/.test(code)) {
    const base = `978${code.slice(0, 9)}`;
    const sum = [...base].reduce((total, digit, i) => total + Number(digit) * (i % 2 ? 3 : 1), 0);
    return `${base}${(10 - (sum % 10)) % 10}`;
  }
  if (/^\d{12}$/.test(code)) return `0${code}`;
  return /^(\d{8}|\d{13})$/.test(code) ? code : '';
}

/** Pages for the user to open. mybib itself never requests the search or momox. */
export function rebuySearchUrl(identifier: string): string {
  const ean = toEan(identifier);
  return ean
    ? `https://www.rebuy.de/verkaufen/suche?query=${ean}`
    : 'https://www.rebuy.de/verkaufen';
}

export function momoxUrl(identifier: string): string {
  const ean = toEan(identifier);
  return ean ? `https://www.momox.at/offer/${ean}` : 'https://www.momox.at/';
}
