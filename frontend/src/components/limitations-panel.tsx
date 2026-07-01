"use client";

import { useState } from "react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  CollapsibleChevron,
} from "@/components/ui/collapsible";
import type { DataCoverageResponse } from "@/lib/types";
import { COPY, humanizeLimitation } from "@/lib/student-copy";

interface LimitationsPanelProps {
  coverage: DataCoverageResponse | null;
  defaultOpen?: boolean;
}

export function LimitationsPanel({
  coverage,
  defaultOpen = false,
}: LimitationsPanelProps) {
  const [open, setOpen] = useState(defaultOpen);

  if (!coverage) return null;

  const years = coverage.years_available;
  const yearRange =
    years.length > 0 ? `${years[0]}–${years[years.length - 1]}` : "2021–2024";

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="rounded-2xl border-2 border-brand-200 bg-white shadow-card"
    >
      <CollapsibleTrigger className="flex w-full items-center justify-between px-5 py-4 text-left text-sm font-semibold text-brand-950 hover:bg-brand-50/50 rounded-2xl">
        <span>{COPY.limitations.title}</span>
        <CollapsibleChevron open={open} />
      </CollapsibleTrigger>
      <CollapsibleContent className="border-t border-brand-200 px-5 py-4 text-sm text-brand-900/80">
        <p className="mb-3 text-brand-700">
          {COPY.limitations.coverage(
            coverage.total_colleges,
            coverage.states_covered_count,
            years,
          )}
        </p>
        <ul className="list-disc space-y-2 pl-5">
          {coverage.known_limitations.map((item) => (
            <li key={item}>{humanizeLimitation(item)}</li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}
