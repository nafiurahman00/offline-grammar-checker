// Grammar markers belong to checked source snapshots. Keep them across sidebar
// navigation and tree redraws, and discard them as soon as that source changes.
import { app, el } from '/static/util.js';

const suggestions = new Map();
const files = document.getElementById('files');
const SVG = 'http://www.w3.org/2000/svg';

function stopWatching(entry) {
  if (entry?.doc) entry.doc.off('change', entry.onChange);
}

function watch(path, entry, doc) {
  if (entry.doc === doc) return;
  stopWatching(entry);
  entry.doc = doc;
  entry.onChange = () => forgetFileSuggestions(path);
  doc?.on('change', entry.onChange);
}

function marker(path) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', 'ic');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const drawing = document.createElementNS(SVG, 'path');
  drawing.setAttribute('d', 'm3 17 5-13 5 13M5 12h6M15 17l3 3 5-6');
  svg.append(drawing);
  return el('button', { type: 'button', className: 'grammar-file-badge', onclick: async event => {
    event.stopPropagation();
    if (await app.openFile(path)) app.showTab('grammar');
  } }, svg);
}

function updateRows() {
  for (const row of files.querySelectorAll('.f[data-path]')) {
    const path = row.dataset.path;
    const count = suggestions.get(path)?.diagnostics.length || 0;
    let badge = row.querySelector('.grammar-file-badge');
    if (!count) { badge?.remove(); continue; }
    if (!badge) {
      badge = marker(path);
      row.querySelector('.nm').after(badge);
    }
    const label = `${count} grammar or spelling suggestion${count === 1 ? '' : 's'} in ${path}. Click to review.`;
    badge.title = label;
    badge.setAttribute('aria-label', label);
    badge.dataset.count = String(count);
  }
}

export function forgetFileSuggestions(path) {
  stopWatching(suggestions.get(path));
  suggestions.delete(path);
  updateRows();
}

export function refreshFileSuggestions(path) {
  const entry = suggestions.get(path);
  if (!entry) return;
  const doc = app.docOf?.(path);
  if (doc && doc.getValue() !== entry.source) return forgetFileSuggestions(path);
  watch(path, entry, doc);
  updateRows();
}

export function recordFileSuggestions(path, source, diagnostics) {
  forgetFileSuggestions(path);
  if (!diagnostics.length) return;
  const doc = app.docOf?.(path);
  if (doc && doc.getValue() !== source) return;
  const entry = { source, diagnostics };
  suggestions.set(path, entry);
  watch(path, entry, doc);
  updateRows();
}

export function ignoreFileRule(ruleId) {
  for (const [path, entry] of suggestions) {
    entry.diagnostics = entry.diagnostics.filter(issue => issue.rule_id !== ruleId);
    if (!entry.diagnostics.length) {
      stopWatching(entry);
      suggestions.delete(path);
    }
  }
  updateRows();
}

export function clearFileSuggestions() {
  for (const entry of suggestions.values()) stopWatching(entry);
  suggestions.clear();
  updateRows();
}

// The editor rebuilds rows when filtering or expanding a folder. Observing only
// direct children avoids a loop when markers are added inside an existing row.
new MutationObserver(() => {
  const listed = new Set(app.project.files);
  for (const [path, entry] of suggestions) {
    if (!listed.has(path)) {
      stopWatching(entry);
      suggestions.delete(path);
    }
  }
  updateRows();
}).observe(files, { childList: true });

const filesChanged = app.filesChanged;
app.filesChanged = (...args) => {
  clearFileSuggestions();
  return filesChanged?.(...args);
};
