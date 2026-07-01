"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { ArrowLeft } from "lucide-react";
import { ApiError, getCollegeHistory } from "@/lib/api";
import type { CollegeHistoryResponse } from "@/lib/types";
import { parseCollegeDisplay, locationLine } from "@/lib/college-name";
import { COPY } from "@/lib/student-copy";
import { formatNumber } from "@/lib/utils";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const CHART_CATEGORIES = ["UR", "OBC", "EWS", "SC", "ST"] as const;
const LINE_COLORS: Record<string, string> = {
  UR: "#7B2CBF",
  OBC: "#16a34a",
  EWS: "#d97706",
  SC: "#9D4EDD",
  ST: "#dc2626",
};

interface CollegeDetailClientProps {
  collegeId: number;
}

export function CollegeDetailClient({ collegeId }: CollegeDetailClientProps) {
  const [data, setData] = useState<CollegeHistoryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [visibleCats, setVisibleCats] = useState<Set<string>>(
    () => new Set(CHART_CATEGORIES),
  );

  useEffect(() => {
    getCollegeHistory(collegeId)
      .then(setData)
      .catch((e) =>
        setError(e instanceof ApiError ? e.message : "Could not load college history"),
      )
      .finally(() => setLoading(false));
  }, [collegeId]);

  const display = data
    ? parseCollegeDisplay(data.college_name)
    : { shortName: "", city: null, state: null };

  const chartData = useMemo(() => {
    if (!data) return [];
    const years = Array.from(new Set(data.history.map((h) => h.year))).sort(
      (a, b) => a - b,
    );
    return years.map((year) => {
      const row: Record<string, number | string> = { year };
      for (const cat of CHART_CATEGORIES) {
        const match = data.history.find(
          (h) =>
            h.year === year &&
            h.category === cat &&
            h.round === "R1" &&
            h.closing_rank != null,
        );
        if (match?.closing_rank != null) row[cat] = match.closing_rank;
      }
      return row;
    });
  }, [data]);

  function toggleCat(cat: string) {
    setVisibleCats((prev) => {
      const next = new Set(prev);
      if (next.has(cat)) next.delete(cat);
      else next.add(cat);
      return next;
    });
  }

  const r1History = data?.history.filter((h) => h.round === "R1") ?? [];

  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-3xl px-4 py-6 pb-12">
        <Link
          href="/predict"
          className="mb-4 inline-flex min-h-[44px] items-center gap-1 text-sm font-medium text-brand-600 hover:text-brand-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to college finder
        </Link>

        {loading && (
          <div className="space-y-4">
            <Skeleton className="h-8 w-2/3 rounded-xl bg-brand-100" />
            <Skeleton className="h-64 w-full rounded-2xl bg-brand-100" />
          </div>
        )}

        {error && (
          <div className="rounded-2xl border-2 border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
            {error}
          </div>
        )}

        {data && (
          <div className="space-y-6">
            <div>
              <h1 className="text-2xl font-bold text-brand-950">{display.shortName}</h1>
              {locationLine(display) && (
                <p className="text-sm text-muted-foreground">{locationLine(display)}</p>
              )}
            </div>

            <p className="rounded-2xl border-2 border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-900">
              {COPY.detail.dataNote}
            </p>

            <section>
              <h2 className="mb-3 text-lg font-bold text-brand-950">
                {COPY.detail.chartTitle}
              </h2>
              <div className="mb-3 flex flex-wrap gap-2">
                {CHART_CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => toggleCat(cat)}
                    className={cn(
                      "min-h-[36px] rounded-full border-2 px-3 py-1 text-xs font-semibold transition-all",
                      visibleCats.has(cat)
                        ? "border-brand-600 bg-brand-50 text-brand-700"
                        : "border-brand-200 bg-white text-brand-400 opacity-60",
                    )}
                  >
                    {cat}
                  </button>
                ))}
              </div>
              <div className="h-64 w-full rounded-2xl border-2 border-brand-200 bg-white p-3 shadow-card">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E0AAFF" />
                    <XAxis dataKey="year" tick={{ fontSize: 12, fill: "#240046" }} />
                    <YAxis
                      reversed
                      tick={{ fontSize: 11, fill: "#240046" }}
                      tickFormatter={(v) =>
                        typeof v === "number" ? v.toLocaleString("en-IN") : v
                      }
                    />
                    <Tooltip
                      formatter={(v: number) => [
                        `Rank ${v.toLocaleString("en-IN")}`,
                        "",
                      ]}
                    />
                    <Legend />
                    {CHART_CATEGORIES.filter((c) => visibleCats.has(c)).map(
                      (cat) => (
                        <Line
                          key={cat}
                          type="monotone"
                          dataKey={cat}
                          stroke={LINE_COLORS[cat]}
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls
                          isAnimationActive={false}
                        />
                      ),
                    )}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section>
              <h2 className="mb-3 text-lg font-bold text-brand-950">
                Past seat records
              </h2>
              <div className="overflow-x-auto rounded-2xl border-2 border-brand-200 bg-white shadow-card">
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead className="border-b border-brand-200 bg-brand-50 text-xs font-semibold uppercase text-brand-700">
                    <tr>
                      <th className="px-4 py-3">{COPY.detail.table.year}</th>
                      <th className="px-4 py-3">{COPY.detail.table.round}</th>
                      <th className="px-4 py-3">{COPY.detail.table.category}</th>
                      <th className="px-4 py-3">{COPY.detail.table.lastSeat}</th>
                      <th className="px-4 py-3">{COPY.detail.table.standing}</th>
                      <th className="px-4 py-3">{COPY.detail.table.unusual}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r1History.map((row, i) => (
                      <tr key={i} className="border-b border-brand-100 last:border-0">
                        <td className="px-4 py-3 tabular-nums">{row.year}</td>
                        <td className="px-4 py-3">{row.round}</td>
                        <td className="px-4 py-3">{row.category}</td>
                        <td className="px-4 py-3 tabular-nums">
                          {row.closing_rank != null
                            ? formatNumber(row.closing_rank)
                            : "—"}
                        </td>
                        <td className="px-4 py-3 tabular-nums">
                          {row.normalized_percentile?.toFixed(1) ?? "—"}%
                        </td>
                        <td className="px-4 py-3">
                          {row.disruption_flag ? (
                            <Badge variant="warning">Yes</Badge>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}
      </main>
    </>
  );
}
