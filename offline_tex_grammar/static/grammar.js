import { app, state, el, store, pkey } from '/static/util.js';
import { cm } from '/static/editor.js';
import { replacementEdit } from './diagnostics.js';
import { recordFileSuggestions, forgetFileSuggestions, refreshFileSuggestions, ignoreFileRule, clearFileSuggestions } from './filemarks.js';

const panel = document.getElementById('grammarPane');
panel.classList.add('grammar-panel');
const heading = el('h2', {}, 'Grammar');
const scope = el('p', { className: 'grammar-note' });
const enabled = el('input', { type: 'checkbox', checked: store.get('grammar.enabled', false) });
const status = el('p', { className: 'grammar-status', role: 'status' });
status.setAttribute('aria-live', 'polite');
const issues = el('div', { className: 'grammar-issues scroll' });
const recheck = el('button', { type: 'button', className: 'primary', onclick: () => schedule(0) }, 'Check now');
const projectCheck = el('button', { type: 'button', onclick: () => { invalidate(); runProject(); } }, 'Check project');
panel.append(el('div', { className: 'paneHead' }, heading),
  el('label', { className: 'grammar-enable' }, enabled, ' Check as I write'),
  scope, el('div', { className: 'grammar-actions' }, recheck, projectCheck), status, issues);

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
  scope.textContent = state.current ? `Current file: ${state.current}` : 'Current file only';
  status.textContent = supported() ? 'Ready to check.' : 'Open a .tex or .txt file to check its prose.';
}

let lastSummary = '';
function render(diagnostics, doc) {
  clearMarks();
  issues.replaceChildren();
  const visible = diagnostics.filter(issue => !dismissed.has(fingerprint(issue)));
  recordFileSuggestions(state.current, snapshot, visible);
  status.textContent = visible.length ? `${visible.length} suggestion${visible.length === 1 ? '' : 's'}` : `No issues found. ${lastSummary}`;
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
      store.set(pkey('grammar.ignored'), [...new Set([...ignored(), issue.rule_id])]);
      ignoreFileRule(issue.rule_id); schedule(0);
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
    recordFileSuggestions(path, source, data.diagnostics);
    const full = data.engine === 'languagetool';
    scope.textContent = `${path} · ${data.checked_words ?? '?'} words · ${full ? 'LanguageTool (offline)' : '14 starter rules'}`;
    lastSummary = full ? 'This file was checked; included section files are checked when opened.' :
      'Only the 14 starter rules were checked. Broader grammar checking needs local LanguageTool.';
    // A manuscript's main file often contains only package setup and inputs.
    // Review its section files rather than presenting an empty wrapper result.
    if (!data.diagnostics.length && path === app.project.main && /\\(?:input|include)\s*\{/.test(source)) {
      await runProject();
      return;
    }
    snapshot = source;
    render(data.diagnostics, doc);
  } catch (error) {
    if (error.name !== 'AbortError' && token === serial) status.textContent = error.message;
  }
}

async function runProject() {
  const token = ++serial, activePath = state.current, activeDoc = cm.getDoc(), activeSource = activeDoc.getValue();
  controller?.abort();
  clearTimeout(timer);
  clearMarks();
  issues.replaceChildren();
  controller = new AbortController();
  const signal = controller.signal;
  status.textContent = 'Finding project files…';
  const request = async (url, options = {}) => {
    const response = await fetch(url, { ...options, signal });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Check failed (${response.status})`);
    return data;
  };
  try {
    const project = await request('/api/files');
    const paths = project.files.filter(path => /\.(tex|ltx)$/i.test(path));
    const results = [];
    for (const [index, path] of paths.entries()) {
      if (token !== serial) return;
      status.textContent = `Checking ${index + 1}/${paths.length}: ${path}`;
      const source = path === activePath ? activeSource :
        (await request('/api/file?path=' + encodeURIComponent(path))).content;
      const data = await request('/api/grammar/check', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: source, ignored_rules: ignored(), format: 'latex' }) });
      if (token !== serial) return;
      recordFileSuggestions(path, source, data.diagnostics);
      results.push({ path, ...data });
    }
    if (token !== serial || cm.getDoc() !== activeDoc || activeDoc.getValue() !== activeSource) return;
    const total = results.reduce((sum, result) => sum + result.diagnostics.length, 0);
    const words = results.reduce((sum, result) => sum + (result.checked_words || 0), 0);
    const full = results.length && results.every(result => result.engine === 'languagetool');
    scope.textContent = `Project · ${results.length} files · ${words} words · ${full ? 'LanguageTool (offline)' : '14 starter rules'}`;
    status.textContent = total ? `${total} suggestions across ${results.length} files. Open a result to review fixes.` :
      `No issues found across ${results.length} files${full ? '.' : ' with the 14 starter rules. Broader checking needs local LanguageTool.'}`;
    const note = el('p', { className: 'grammar-note' }, 'Uses saved section files and the current buffer. Other unsaved tabs are checked when opened.');
    issues.append(note);
    for (const result of results.filter(result => result.diagnostics.length)) {
      const open = el('button', { type: 'button', className: 'grammar-jump', onclick: async () => {
        const opened = await app.openFile(result.path, result.diagnostics[0].start.line + 1);
        if (opened) schedule(0);
      } }, `${result.path} · ${result.diagnostics.length}`);
      issues.append(el('article', { className: 'grammar-issue' }, open,
        ...result.diagnostics.slice(0, 3).map(issue => el('p', {}, `Line ${issue.start.line + 1}: ${issue.message}`))));
    }
  } catch (error) {
    if (error.name !== 'AbortError' && token === serial) status.textContent = error.message;
  }
}

function schedule(delay = 650) {
  invalidate();
  if (supported()) timer = setTimeout(run, delay);
}

cm.on('change', () => { forgetFileSuggestions(state.current); dismissed.clear(); invalidate(); if (enabled.checked) schedule(); });
cm.on('swapDoc', () => { dismissed.clear(); invalidate(); if (enabled.checked || !panel.hidden) schedule(); });
enabled.onchange = () => {
  store.set('grammar.enabled', enabled.checked);
  invalidate();
  if (enabled.checked) schedule(0);
};
const reset = el('button', { type: 'button', onclick: () => {
  store.set(pkey('grammar.ignored'), []); clearFileSuggestions(); dismissed.clear(); schedule(0);
} }, 'Reset ignored rules');
panel.append(reset);
invalidate();
// swapDoc fires just before the editor updates state.current.
const onFileOpened = app.onFileOpened;
app.onFileOpened = (...args) => {
  onFileOpened?.(...args);
  refreshFileSuggestions(state.current);
  invalidate();
  if (enabled.checked || !panel.hidden) schedule();
};
// The editor owns tab selection, persistence and active icon styling. Check the
// buffer whenever its standard sidebar navigation reveals this panel.
new MutationObserver(() => { if (!panel.hidden) schedule(0); })
  .observe(panel, { attributes: true, attributeFilter: ['hidden'] });
if (!panel.hidden) schedule(0);
