import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { bookmarklet, parseCapture } from '../src/lib/momox.ts';

test('captured values are validated', () => {
  assert.deepEqual(parseCapture('#ean=0045496479770&price=10.36&title=Mario'), {
    ean: '0045496479770', price: 10.36, title: 'Mario'
  });
  for (const price of ['', '0.00', '-1.00', 'x', '1e3']) {
    assert.equal(parseCapture(`#ean=0045496479770&price=${price}`).price, undefined);
  }
  assert.equal(parseCapture('#ean=abc&price=1.00'), null);
  assert.equal(parseCapture(''), null);
});

// blocks: text of the h1, its parent, and so on up to the body.
function run(blocks, pathname = '/offer/0045496479770', hostname = 'www.momox.at') {
  const heading = blocks.reduceRight((parentElement, innerText) => ({ innerText, parentElement }), null);
  const location = { pathname, hostname, href: '' };
  const alerts = [];
  const code = decodeURIComponent(bookmarklet('https://bib.example').slice('javascript:'.length));
  vm.runInNewContext(code, {
    location, URLSearchParams, alert: (text) => alerts.push(text),
    document: { querySelector: () => heading }
  });
  return { ...location, alerts };
}
const priceOf = (blocks) => parseCapture(new URL(run(blocks).href).hash).price;

test('bookmarklet reads only the offer of the main product', () => {
  const top = '\nTop Ankäufe\nA\nDu erhältst\n€ 5,00\nB\nDu erhältst\n€ 6,00';
  const main = 'Mario\nDU ERHÄLTST\n€ 10,36';
  assert.equal(priceOf(['Mario', main, main + top]), 10.36);
  assert.equal(priceOf(['Mario', 'Mario\nDu erhältst: 10,36 €']), 10.36);
  assert.equal(priceOf(['Mario', 'Mario\nkein Ankauf', `Mario${top}`]), undefined);
  assert.equal(priceOf(['Mario', 'Mario']), undefined);
  assert.ok(run(['Mario', main]).href.startsWith('https://bib.example/momox#ean=0045496479770'));
});

test('bookmarklet refuses other pages', () => {
  for (const args of [['/'], ['/offer/0045496479770', 'momox.at.example.com']]) {
    const result = run(['Mario'], ...args);
    assert.equal(result.href, '');
    assert.equal(result.alerts.length, 1);
  }
});
