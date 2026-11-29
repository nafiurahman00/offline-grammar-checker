// Validate both the source snapshot and the UTF-16 range before applying a fix.
export function replacementEdit(source, snapshot, issue, replacement) {
  if (source !== snapshot || typeof replacement !== 'string' || !issue.replacements.includes(replacement)) return null;
  if (!Number.isInteger(issue.offset) || !Number.isInteger(issue.length) || issue.offset < 0 || issue.length < 1) return null;
  const end = issue.offset + issue.length;
  if (end > source.length || source.slice(issue.offset, end) !== issue.text) return null;
  return { from: issue.start, to: issue.end, text: replacement };
}
