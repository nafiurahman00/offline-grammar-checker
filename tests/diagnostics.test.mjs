import assert from 'node:assert/strict';
import test from 'node:test';
import { replacementEdit } from '../offline_grammar_checker/static/diagnostics.js';

const source = '😀 They is ready.';
const issue = { offset: 8, length: 2, text: 'is', replacements: ['are'],
  start: { line: 0, ch: 8 }, end: { line: 0, ch: 10 } };

test('accepts a Unicode source range and an offered fix', () => {
  assert.deepEqual(replacementEdit(source, source, issue, 'are'), { from: issue.start, to: issue.end, text: 'are' });
});
test('rejects a fix after any source edit', () => {
  assert.equal(replacementEdit(source + ' Edited.', source, issue, 'are'), null);
});
test('rejects a mismatched range, unoffered fix, and invalid bounds', () => {
  assert.equal(replacementEdit(source, source, { ...issue, offset: 7 }, 'are'), null);
  assert.equal(replacementEdit(source, source, issue, 'was'), null);
  assert.equal(replacementEdit(source, source, { ...issue, length: 100 }, 'are'), null);
  assert.equal(replacementEdit(source, source, { ...issue, offset: -1 }, 'are'), null);
});
test('allows deletion suggestions', () => {
  const text = 'the the';
  const duplicate = { offset: 3, length: 4, text: ' the', replacements: [''], start: { line: 0, ch: 3 }, end: { line: 0, ch: 7 } };
  assert.equal(replacementEdit(text, text, duplicate, '').text, '');
});
