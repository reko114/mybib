import assert from 'node:assert/strict';
import test from 'node:test';
import { expandUpcE } from '../src/lib/barcode.ts';

test('UPC-E expansion retains the number system and check digit', () => {
  assert.equal(expandUpcE('04252614'), '042100005264');
  assert.equal(expandUpcE('01234530'), '012300000450');
  assert.equal(expandUpcE('01234540'), '012340000050');
  assert.equal(expandUpcE('11234567'), '112345000067');
});
