"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { getCollegeHistory } from "@/lib/api";
import type { CollegeAdmissionResult, CollegeHistoryRow, TierLabel } from "@/lib/types";
import {
  parseCollegeDisplay,
  locationLine,
  latestClosingRank,
} from "@/lib/college-name";
import {
  COPY,
  TIER_DISPLAY,
  calibrationStatusLabel,
} from "@/lib/student-copy";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CollegeSparkline } from "@/components/college-sparkline";

const TIER_BADGE: Record<TierLabel, "good" | "possible" | "unlikely"> = {
  Safe: "good",
  Moderate: "possible",
  Reach: "unlikely",
};

interface CollegeCardProps {
  college: CollegeAdmissionResult;
  tier: TierLabel;
}

export function CollegeCard({ college, tier }: CollegeCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [history, setHistory] = useState<CollegeHistoryRow[] | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(true);

  const display = parseCollegeDisplay(college.college_name, college.college_state);
  const location = locationLine(display);
  const tierDisplay = TIER_DISPLAY[tier];

  useEffect(() => {
    let cancelled = false;
    setLoadingHistory(true);
    getCollegeHistory(college.college_id)
      .then((res) => {
        if (!cancelled) setHistory(res.history);
      })
      .catch(() => {
        if (!cancelled) setHistory([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingHistory(false);
      });
    return () => {
      cancelled = true;
    };
  }, [college.college_id]);

  const latest =
    history && history.length > 0
      ? latestClosingRank(history, college.category, college.round)
      : null;

  return (
    <Card className="overflow-hidden transition-shadow hover:shadow-card-hover">
      <CardHeader className="space-y-2 pb-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={TIER_BADGE[tier]}>{tierDisplay.primary}</Badge>
          <Badge variant="tag">{tierDisplay.secondary}</Badge>
          {college.matches_domicile && (
            <Badge variant="domicile">{COPY.college.yourState}</Badge>
          )}
          {college.disruption_flag && (
            <Badge variant="warning">{COPY.college.unusualYear}</Badge>
          )}
        </div>
        <CardTitle className="text-base">
          <Link
            href={`/college/${college.college_id}`}
            className="text-brand-700 hover:text-brand-600 hover:underline"
          >
            {display.shortName}
          </Link>
        </CardTitle>
        {location && (
          <p className="text-xs text-muted-foreground">{location}</p>
        )}
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <span className="font-medium">{college.course}</span>
          {latest && (
            <span className="text-muted-foreground">
              {COPY.college.lastSeatRank(latest.year, latest.closing_rank)}
            </span>
          )}
        </div>

        {loadingHistory ? (
          <Skeleton className="h-12 w-full rounded-xl bg-brand-100" />
        ) : history && history.length > 0 ? (
          <div>
            <p className="mb-1 text-xs text-muted-foreground">
              {COPY.college.trendLabel}
            </p>
            <CollegeSparkline
              history={history}
              category={college.category}
              round={college.round}
            />
          </div>
        ) : null}

        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          className="flex w-full min-h-[44px] items-center justify-between text-sm text-brand-600 hover:text-brand-700"
        >
          {COPY.college.howCalculated}
          <ChevronDown
            className={`h-4 w-4 transition-transform ${expanded ? "rotate-180" : ""}`}
          />
        </button>
        {expanded && (
          <div className="rounded-xl bg-brand-50 px-4 py-3 text-sm text-brand-900">
            <p className="mb-2">{COPY.college.howCalculatedSummary}</p>
            <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
              <dt className="text-muted-foreground">{COPY.college.advanced.chanceRaw}</dt>
              <dd className="tabular-nums">
                {college.p_admit_raw != null
                  ? `${(college.p_admit_raw * 100).toFixed(0)}%`
                  : "—"}
              </dd>
              <dt className="text-muted-foreground">
                {COPY.college.advanced.chanceAdjusted}
              </dt>
              <dd className="tabular-nums">
                {college.p_admit_calibrated != null
                  ? `${(college.p_admit_calibrated * 100).toFixed(0)}%`
                  : "—"}
              </dd>
              <dt className="text-muted-foreground">{COPY.college.advanced.range}</dt>
              <dd className="tabular-nums">
                {college.confidence_band_low != null
                  ? `${(college.confidence_band_low * 100).toFixed(0)}% – ${(college.confidence_band_high * 100).toFixed(0)}%`
                  : "—"}
              </dd>
              <dt className="text-muted-foreground">
                {COPY.college.advanced.dataQuality}
              </dt>
              <dd>{calibrationStatusLabel(college.calibration_status)}</dd>
            </dl>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

interface LowConfidenceCardProps {
  college: CollegeAdmissionResult;
}

export function LowConfidenceCard({ college }: LowConfidenceCardProps) {
  const display = parseCollegeDisplay(college.college_name, college.college_state);
  const location = locationLine(display);

  return (
    <Card className="border-dashed border-brand-200 bg-brand-50/30">
      <CardHeader className="pb-2">
        <Badge variant="muted">{COPY.college.notEnoughData}</Badge>
        <CardTitle className="text-base">
          <Link
            href={`/college/${college.college_id}`}
            className="text-brand-700 hover:underline"
          >
            {display.shortName}
          </Link>
        </CardTitle>
        {location && (
          <p className="text-xs text-muted-foreground">{location}</p>
        )}
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground">{college.course}</p>
      </CardContent>
    </Card>
  );
}
