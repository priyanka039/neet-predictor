"use client";

import {
  LineChart,
  Line,
  ResponsiveContainer,
  YAxis,
  Tooltip,
} from "recharts";
import type { CollegeHistoryRow } from "@/lib/types";
import { historyTrendPoints } from "@/lib/college-name";

interface CollegeSparklineProps {
  history: CollegeHistoryRow[];
  category: string;
  round?: string;
}

export function CollegeSparkline({
  history,
  category,
  round = "R1",
}: CollegeSparklineProps) {
  const data = historyTrendPoints(history, category, round);
  if (data.length < 2) {
    return (
      <p className="text-xs text-muted-foreground">Not enough past records to show a trend</p>
    );
  }

  return (
    <div className="h-12 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
          <YAxis hide domain={["dataMin", "dataMax"]} reversed />
          <Tooltip
            contentStyle={{ fontSize: 11, borderRadius: 8, border: "1px solid #E0AAFF" }}
            formatter={(v: number) => [`Rank ${v.toLocaleString("en-IN")}`, "Last seat"]}
            labelFormatter={(y) => String(y)}
          />
          <Line
            type="monotone"
            dataKey="closing_rank"
            stroke="#7B2CBF"
            strokeWidth={2}
            dot={{ r: 2, fill: "#7B2CBF" }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
