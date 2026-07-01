import type { TierLabel } from "./types";

/** Primary student-facing tier label + secondary API tag. */
export interface TierDisplay {
  primary: string;
  secondary: TierLabel;
  description: string;
}

export const TIER_DISPLAY: Record<TierLabel, TierDisplay> = {
  Safe: {
    primary: "Good chance",
    secondary: "Safe",
    description: "Students with a rank like yours often got a seat here",
  },
  Moderate: {
    primary: "Possible",
    secondary: "Moderate",
    description: "Could happen — treat as a maybe, not a promise",
  },
  Reach: {
    primary: "Unlikely",
    secondary: "Reach",
    description: "Past cutoffs were usually better than your rank",
  },
};

const LIMITATION_MAP: Record<string, string> = {
  "2025 R1 data not yet available on MCC":
    "2025 Round 1 counselling data is not available yet.",
  "State quota data not yet ingested (AIQ only)":
    "State seat predictions are not ready yet — only All-India seats for now.",
  "PwD categories flagged low_confidence due to small n":
    "Predictions for PwD categories are less reliable because fewer past records exist.",
  "50-60% probability bin underconfident by ~0.25 — treat mid-range probabilities as directional only":
    "For 'Possible' colleges, treat the result as a rough guide — not an exact yes or no.",
  "2024 and 2026 are disruption-flagged years":
    "2024 and 2026 had unusual exam situations — predictions for those years are less certain.",
};

export function humanizeLimitation(raw: string): string {
  return LIMITATION_MAP[raw] ?? raw;
}

export function humanizeDataNote(note: string): string {
  if (note.includes("2026 result not yet available")) {
    return "2026 results aren't out yet. We're using patterns from 2021–2024 to estimate.";
  }
  if (note.includes("not in database")) {
    return "We don't have official data for this year yet, so we're using the most recent year's patterns.";
  }
  if (note.includes("disruption-flagged")) {
    return "This was an unusual exam year — treat the estimate with extra caution.";
  }
  if (note.includes("percentile space only")) {
    return "Your rank estimate could be higher or lower than shown — the exam year had some unusual changes.";
  }
  if (note.includes("Based on NTA")) {
    return "Estimated using official NEET score-to-rank data from previous years.";
  }
  return note
    .replace(/NEET UG/g, "NEET")
    .replace(/isotonic regression/gi, "past score patterns")
    .replace(/score-rank distribution/gi, "how scores matched ranks")
    .replace(/model trained on/gi, "based on data from");
}

export function humanizeMetadataNote(note: string): string {
  if (note.includes("2026 result not yet available")) {
    return "2026 results aren't out yet. These college suggestions are based on 2021–2024 counselling records.";
  }
  if (note.includes("not available")) {
    return "This year's official counselling data isn't available yet. Suggestions use past years as a guide.";
  }
  return humanizeDataNote(note);
}

export function formatStandingMessage(
  percentile: number,
  interval: number,
): string {
  return `Better than about ${percentile.toFixed(1)}% of all students who appeared`;
}

export function formatStandingRange(low: number, high: number): string {
  return `Likely between ${low.toFixed(1)}% and ${high.toFixed(1)}% nationally`;
}

export function formatShiftMessage(interval: number): string {
  const rounded = Math.round(interval * 10) / 10;
  return `Could shift by about ${rounded} points either way`;
}

export const COPY = {
  hero: {
    title: "Find colleges that match your NEET rank",
    subtitle:
      "Based on past All-India counselling records (2021–2024). Helpful estimates — not a guarantee of admission.",
    steps: ["Enter your details", "See your rank", "Browse colleges"],
  },
  form: {
    examDetails: "Your exam details",
    preferences: "Your preferences",
    scoreLabel: "NEET score (out of 720)",
    scoreHelper: "Don't know your rank yet? Enter your score and we'll estimate it.",
    rankLabel: "Your rank (AIR)",
    rankHelper: "Rank given by NTA — a lower number means a better rank",
    categoryLabel: "Your category",
    homeStateLabel: "Your home state",
    quotaLabel: "Seat type",
    roundLabel: "Counselling round",
    yearLabel: "Exam year",
    submit: "Show my colleges",
    stateQuotaWarning: {
      title: "State seat predictions coming soon",
      body: "We don't have state counselling data yet. Switch to All-India seats to see suggestions.",
    },
  },
  rank: {
    label: "Your estimated rank",
    disruptionTitle: "2026 had a re-exam — predictions are less certain this year",
    disruptionBody: "Take extra time to compare colleges and check official counselling updates.",
  },
  limitations: {
    title: "Good to know before you decide",
    coverage: (colleges: number, states: number, years: number[]) =>
      `Covers ${colleges} colleges across ${states} states, years ${years[0]}–${years[years.length - 1]}`,
  },
  tiers: {
    howWeGroup: "How we group colleges",
    howWeGroupBody:
      "We compare your rank to past closing ranks for each college. 'Good chance' means students with similar ranks often got in. 'Possible' and 'Unlikely' are rougher guides — especially for colleges in the middle group.",
    limitedDataTitle: "Colleges we couldn't estimate",
    limitedDataBody:
      "These colleges exist in past records, but there isn't enough history to give you a reliable suggestion.",
    showingTop: (n: number) => `Showing top ${n} matches`,
  },
  college: {
    yourState: "Your state",
    unusualYear: "Unusual exam year",
    notEnoughData: "Not enough past records to estimate",
    howCalculated: "How we calculated this",
    howCalculatedSummary:
      "Based on how your rank compared to past closing ranks for this college.",
    lastSeatRank: (year: number, rank: number) =>
      `${year} last seat: rank ${rank.toLocaleString("en-IN")}`,
    trendLabel: "How the last seat rank changed each year",
    advanced: {
      chanceRaw: "Raw chance",
      chanceAdjusted: "Adjusted chance",
      range: "Likely range",
      dataQuality: "Data quality",
    },
  },
  detail: {
    dataNote:
      "Showing All-India Round 1 seats only (2021–2024). State seats and later rounds not included yet.",
    chartTitle: "How the last seat rank changed each year",
    table: {
      year: "Year",
      round: "Round",
      category: "Category",
      lastSeat: "Last seat rank",
      standing: "National standing",
      unusual: "Unusual year?",
    },
  },
  about: {
    title: "About this tool",
    whatIs:
      "A free tool to help NEET students explore which medical and dental colleges might match their rank. It uses past All-India counselling records from 2021–2024 and groups colleges into Good chance, Possible, and Unlikely — not exact promises.",
    whatIsNot: [
      "Not a guarantee you'll get a seat",
      "Not the official MCC or NTA website",
      "Not for state quota seats (85% of seats) — coming later",
      "Not live data — uses archived counselling records",
    ],
    accuracyTitle: "How accurate is it?",
    accuracyIntro:
      "We tested our method by pretending past years hadn't happened yet, then comparing our guesses to what actually happened:",
    accuracyFootnote:
      "General (UR) category can vary more — up to about 2 points off in the 2024 test.",
    sourcesTitle: "Where the data comes from",
  },
} as const;

export function calibrationStatusLabel(status: string): string {
  switch (status) {
    case "calibrated":
      return "Good quality data";
    case "uncalibrated_directional_only":
      return "Rough guide only";
    case "insufficient_data":
      return "Not enough data";
    default:
      return status;
  }
}
