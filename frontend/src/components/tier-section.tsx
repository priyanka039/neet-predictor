import type { CollegeAdmissionResult, TierLabel } from "@/lib/types";
import { TIER_DISPLAY, COPY } from "@/lib/student-copy";
import { CollegeCard } from "@/components/college-card";
import { Skeleton } from "@/components/ui/skeleton";

const TIER_BORDER: Record<TierLabel, string> = {
  Safe: "border-l-tier-good",
  Moderate: "border-l-tier-possible",
  Reach: "border-l-tier-unlikely",
};

const TIER_HEADING: Record<TierLabel, string> = {
  Safe: "text-tier-good",
  Moderate: "text-tier-possible",
  Reach: "text-tier-unlikely",
};

const DISPLAY_LIMIT = 30;

interface TierSectionProps {
  tier: TierLabel;
  colleges: CollegeAdmissionResult[];
}

export function TierSection({ tier, colleges }: TierSectionProps) {
  if (colleges.length === 0) return null;
  const display = TIER_DISPLAY[tier];
  const shown = colleges.slice(0, DISPLAY_LIMIT);
  const hidden = colleges.length - shown.length;

  return (
    <section className={`space-y-4 border-l-4 pl-4 ${TIER_BORDER[tier]}`}>
      <div>
        <div className="flex flex-wrap items-baseline gap-2">
          <h2 className={`text-xl font-bold ${TIER_HEADING[tier]}`}>
            {display.primary}
          </h2>
          <span className="rounded-full border border-brand-200 bg-white px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-brand-600">
            {display.secondary}
          </span>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">{display.description}</p>
        <p className="text-xs text-muted-foreground">
          {colleges.length} college{colleges.length !== 1 ? "s" : ""}
          {hidden > 0 ? ` · ${COPY.tiers.showingTop(DISPLAY_LIMIT)}` : ""}
        </p>
      </div>
      <div className="space-y-3">
        {shown.map((c) => (
          <CollegeCard key={`${c.college_id}-${c.course}`} college={c} tier={tier} />
        ))}
      </div>
    </section>
  );
}

export function ResultsSkeleton() {
  return (
    <div className="space-y-4">
      {[1, 2, 3].map((i) => (
        <Skeleton key={i} className="h-40 w-full rounded-2xl bg-brand-100" />
      ))}
    </div>
  );
}
