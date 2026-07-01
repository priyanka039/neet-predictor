"use client";

import { AlertTriangle } from "lucide-react";
import type { PredictRankResponse } from "@/lib/types";
import { formatNumber } from "@/lib/utils";
import {
  COPY,
  formatShiftMessage,
  formatStandingMessage,
  formatStandingRange,
  humanizeDataNote,
} from "@/lib/student-copy";
import { Card, CardContent } from "@/components/ui/card";

interface RankDisplayProps {
  rank: PredictRankResponse;
  year: number;
}

export function RankDisplay({ rank, year }: RankDisplayProps) {
  return (
    <div className="space-y-3">
      {rank.year_disruption_flag && (
        <div
          role="alert"
          className="flex gap-3 rounded-2xl border-2 border-amber-400 bg-amber-50 px-4 py-4 text-amber-950"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">{COPY.rank.disruptionTitle}</p>
            <p className="mt-1 text-sm">{COPY.rank.disruptionBody}</p>
          </div>
        </div>
      )}

      <Card>
        <CardContent className="space-y-3 pt-5">
          <p className="text-sm font-medium text-muted-foreground">
            {COPY.rank.label}
          </p>
          <p className="text-4xl font-bold tabular-nums text-brand-950">
            {formatNumber(rank.predicted_rank)}
          </p>
          <div className="space-y-1 text-sm text-brand-900">
            <p>
              {formatStandingMessage(
                rank.predicted_percentile,
                rank.confidence_interval_pp,
              )}
            </p>
            <p className="text-muted-foreground">
              {formatShiftMessage(rank.confidence_interval_pp)}
            </p>
            <p className="text-xs text-muted-foreground">
              {formatStandingRange(
                rank.predicted_percentile_low,
                rank.predicted_percentile_high,
              )}
            </p>
          </div>

          {(year === 2026 || rank.data_note) && (
            <p className="mt-2 rounded-xl bg-brand-50 px-4 py-3 text-sm leading-relaxed text-brand-900">
              {humanizeDataNote(rank.data_note)}
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
