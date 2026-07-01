/** Parse MCC institute strings into display-friendly name + location. */

export interface CollegeDisplay {
  shortName: string;
  city: string | null;
  state: string | null;
}

export function parseCollegeDisplay(
  fullName: string,
  collegeState?: string | null,
): CollegeDisplay {
  const segments = fullName.split(",").map((s) => s.trim()).filter(Boolean);
  const shortName = segments[0] ?? fullName;

  let city: string | null = null;
  if (segments.length > 1) {
    const candidate = segments[1];
    if (!/\d{5,6}/.test(candidate) && candidate.length < 80) {
      city = candidate;
    }
  }

  return {
    shortName,
    city,
    state: collegeState ?? null,
  };
}

export function locationLine(display: CollegeDisplay): string {
  const parts: string[] = [];
  if (display.city) parts.push(display.city);
  if (display.state) parts.push(display.state);
  return parts.join(", ");
}

/** Sparkline / table data: closing rank by year for one category+round. */
export function historyTrendPoints(
  history: {
    year: number;
    round: string;
    category: string;
    closing_rank: number | null;
  }[],
  category: string,
  round = "R1",
): { year: number; closing_rank: number }[] {
  const byYear = new Map<number, number>();
  for (const row of history) {
    if (row.category !== category || row.round !== round) continue;
    if (row.closing_rank == null) continue;
    byYear.set(row.year, row.closing_rank);
  }
  return [...byYear.entries()]
    .sort(([a], [b]) => a - b)
    .map(([year, closing_rank]) => ({ year, closing_rank }));
}

export function latestClosingRank(
  history: { year: number; category: string; round: string; closing_rank: number | null }[],
  category: string,
  round = "R1",
): { year: number; closing_rank: number } | null {
  const points = historyTrendPoints(history, category, round);
  if (points.length === 0) return null;
  return points[points.length - 1];
}
