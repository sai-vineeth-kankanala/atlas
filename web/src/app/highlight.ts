export interface Segment {
  text: string;
  mark: boolean;
}

/**
 * Splits an email body into plain and highlighted pieces, marking each quote the AI relied on.
 * Returns text pieces (never HTML), so a malicious email can't inject code into the page.
 */
export function highlight(body: string, quotes: string[]): Segment[] {
  const lower = body.toLowerCase();
  const ranges: [number, number][] = [];
  for (const quote of quotes) {
    const q = quote.trim();
    if (!q) continue;
    const start = lower.indexOf(q.toLowerCase());
    if (start >= 0) ranges.push([start, start + q.length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);

  const merged: [number, number][] = []; // join quotes that overlap
  for (const [start, end] of ranges) {
    const last = merged[merged.length - 1];
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  }

  const segments: Segment[] = [];
  let pos = 0;
  for (const [start, end] of merged) {
    if (start > pos) segments.push({ text: body.slice(pos, start), mark: false });
    segments.push({ text: body.slice(start, end), mark: true });
    pos = end;
  }
  if (pos < body.length) segments.push({ text: body.slice(pos), mark: false });
  return segments;
}

/** The evidence quotes stored for an email, as a plain list of strings. */
export function quotesFrom(evidence: Record<string, unknown> | null | undefined): string[] {
  return Object.values(evidence ?? {}).filter((v): v is string => typeof v === 'string');
}
