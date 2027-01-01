import assert from 'node:assert/strict';
import test from 'node:test';
import { expandUpcE, momoxUrl, rebuySearchUrl, toEan } from '../src/lib/barcode.ts';

test('UPC-E expansion retains the number system and check digit', () => {
  assert.equal(expandUpcE('04252614'), '042100005264');
  assert.equal(expandUpcE('01234530'), '012300000450');
  assert.equal(expandUpcE('01234540'), '012340000050');
  assert.equal(expandUpcE('11234567'), '112345000067');
});

test('buyback links use a normalized EAN', () => {
  assert.equal(toEan('3-446-23489-6'), '9783446234895');
  assert.equal(toEan('045496479770'), '0045496479770');
  assert.equal(toEan('abc'), '');
  assert.equal(momoxUrl('0045496479770'), 'https://www.momox.at/offer/0045496479770');
  assert.equal(momoxUrl(''), 'https://www.momox.at/');
  assert.equal(rebuySearchUrl('3446234896'), 'https://www.rebuy.de/verkaufen/suche?query=9783446234895');
});
