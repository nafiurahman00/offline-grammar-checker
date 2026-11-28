import { app, state, el, store, pkey } from '/static/util.js';
import { cm } from '/static/editor.js';
import { replacementEdit } from './diagnostics.js';

const panel = el('section', { className: 'grammar-panel', hidden: true });
panel.setAttribute('aria-label', 'Grammar checker');
const heading = el('strong', {}, 'Grammar');
const enabled = el('input', { type: 'checkbox', checked: store.get('grammar.enabled', false) });
const close = el('button', { type: 'button', title: 'Close grammar panel', onclick: () => { panel.hidden = true; } }, '×');
close.setAttribute('aria-label', 'Close grammar panel');
const status = el('p', { className: 'grammar-status', role: 'status' });
status.setAttribute('aria-live', 'polite');
const issues = el('div', { className: 'grammar-issues' });
const recheck = el('button', { type: 'button', onclick: () => schedule(0) }, 'Check now');
panel.append(el('header', {}, heading, close),
  el('label', { className: 'grammar-enable' }, enabled, ' Check as I write'),
  el('p', { className: 'grammar-note' }, 'English · Local checks · Suggestions only'), recheck, status, issues);
document.body.append(panel);
const toggle = el('button', { className: 'grammar-toggle', type: 'button', title: 'Open grammar checker',
  onclick: () => { panel.hidden = !panel.hidden; if (!panel.hidden) schedule(0); } }, 'Grammar');
toggle.setAttribute('aria-controls', 'grammar-panel');
panel.id = 'grammar-panel';
document.body.append(toggle);

let timer, controller, serial = 0, marks = [], snapshot = '', dismissed = new Set();
const supported = () => /\.(tex|ltx|txt)$/i.test(state.current || '');
const ignored = () => store.get(pkey('grammar.ignored'), []);
const fingerprint = issue => JSON.stringify([issue.rule_id, issue.offset, issue.text]);

function clearMarks() { marks.forEach(mark => mark.clear()); marks = []; }

function invalidate() {
  serial++;
  controller?.abort();
  clearTimeout(timer);
  clearMarks();
  issues.replaceChildren();
  status.textContent = supported() ? 'Ready to check.' : 'Open a .tex or .txt file to check its prose.';
}

function render(diagnostics, doc) {
  clearMarks();
  issues.replaceChildren();
  const visible = diagnostics.filter(issue => !dismissed.has(fingerprint(issue)));
  status.textContent = visible.length ? `${visible.length} suggestion${visible.length === 1 ? '' : 's'}` : 'No issues found by the built-in rules.';
  for (const issue of visible) {
    marks.push(doc.markText(issue.start, issue.end, { className: 'grammar-mark', title: issue.message }));
    const jump = el('button', { type: 'button', className: 'grammar-jump', onclick: () => {
      if (cm.getDoc() !== doc || doc.getValue() !== snapshot) return;
      cm.setSelection(issue.start, issue.end); cm.scrollIntoView(issue.start, 80); cm.focus();
    } }, `Line ${issue.start.line + 1}: ${issue.text.trim()}`);
    const actions = el('div', { className: 'grammar-actions' });
    for (const replacement of issue.replacements) actions.append(el('button', { type: 'button', onclick: () => {
      if (cm.getDoc() !== doc) return;
      const edit = replacementEdit(doc.getValue(), snapshot, issue, replacement);
      if (!edit) { schedule(0); return; }
      doc.replaceRange(edit.text, edit.from, edit.to, '+grammar');
      cm.focus();
      schedule(0);
    } }, replacement || 'Remove repetition'));
    actions.append(el('button', { type: 'button', onclick: () => {
      dismissed.add(fingerprint(issue)); render(diagnostics, doc);
    } }, 'Dismiss'));
    actions.append(el('button', { type: 'button', title: 'Disable this rule for this project', onclick: () => {
      store.set(pkey('grammar.ignored'), [...new Set([...ignored(), issue.rule_id])]); schedule(0);
    } }, 'Ignore rule'));
    issues.append(el('article', { className: 'grammar-issue' }, jump, el('p', {}, issue.message), actions));
  }
}

async function run() {
  if (!supported()) return;
  const token = ++serial, doc = cm.getDoc(), path = state.current, source = doc.getValue();
  controller?.abort();
  controller = new AbortController();
  status.textContent = 'Checking…';
  // The API wrapper reports fetch failures without throwing. AbortController is
  // used directly here so edits cancel in-flight work and never show old marks.
  try {
    const response = await fetch('/api/grammar/check', { method: 'POST', signal: controller.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: source, ignored_rules: ignored(), format: /\.txt$/i.test(path) ? 'plain' : 'latex' }) });
    const data = await response.json();
    if (token !== serial || cm.getDoc() !== doc || state.current !== path || doc.getValue() !== source) return;
    if (!response.ok) throw new Error(data.error || `Grammar check failed (${response.status})`);
    snapshot = source;
    render(data.diagnostics, doc);
  } catch (error) {
    if (error.name !== 'AbortError' && token === serial) status.textContent = error.message;
  }
}

function schedule(delay = 650) {
  invalidate();
  if (supported()) timer = setTimeout(run, delay);
}

cm.on('change', () => { dismissed.clear(); invalidate(); if (enabled.checked) schedule(); });
cm.on('swapDoc', () => { dismissed.clear(); invalidate(); if (enabled.checked || !panel.hidden) schedule(); });
enabled.onchange = () => {
  store.set('grammar.enabled', enabled.checked);
  invalidate();
  if (enabled.checked) schedule(0);
};
const reset = el('button', { type: 'button', onclick: () => {
  store.set(pkey('grammar.ignored'), []); dismissed.clear(); schedule(0);
} }, 'Reset ignored rules');
panel.append(reset);
invalidate();
// swapDoc fires just before the editor updates state.current.
const onFileOpened = app.onFileOpened;
app.onFileOpened = (...args) => {
  onFileOpened?.(...args);
  invalidate();
  if (enabled.checked || !panel.hidden) schedule();
};
