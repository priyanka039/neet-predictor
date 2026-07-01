"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Loader2,
  ChevronRight,
  Sparkles,
  ClipboardList,
  SlidersHorizontal,
} from "lucide-react";
import {
  ApiError,
  getDataCoverage,
  predictColleges,
  predictRank,
} from "@/lib/api";
import type {
  Category,
  DataCoverageResponse,
  PredictCollegesResponse,
  PredictRankResponse,
  QuotaPreference,
  TargetRound,
} from "@/lib/types";
import {
  CATEGORIES,
  QUOTA_OPTIONS,
  ROUND_OPTIONS,
  YEAR_OPTIONS,
} from "@/lib/types";
import {
  COPY,
  humanizeMetadataNote,
} from "@/lib/student-copy";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  CollapsibleChevron,
} from "@/components/ui/collapsible";
import { LimitationsPanel } from "@/components/limitations-panel";
import { RankDisplay } from "@/components/rank-display";
import { LowConfidenceCard } from "@/components/college-card";
import { ResultsSkeleton, TierSection } from "@/components/tier-section";

function FormSection({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-5">
      <div className="form-section-title">
        <Icon className="h-4 w-4 shrink-0" />
        {title}
      </div>
      {children}
    </div>
  );
}

export function PredictPageClient() {
  const [coverage, setCoverage] = useState<DataCoverageResponse | null>(null);

  const [score, setScore] = useState("");
  const [rank, setRank] = useState("");
  const [category, setCategory] = useState<Category>("UR");
  const [domicileState, setDomicileState] = useState("");
  const [quota, setQuota] = useState<QuotaPreference>("AIQ");
  const [targetRound, setTargetRound] = useState<TargetRound>("R1");
  const [year, setYear] = useState<number>(2026);

  const [rankResult, setRankResult] = useState<PredictRankResponse | null>(null);
  const [collegeResult, setCollegeResult] =
    useState<PredictCollegesResponse | null>(null);

  const [rankLoading, setRankLoading] = useState(false);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [coverageError, setCoverageError] = useState<string | null>(null);
  const [howGroupOpen, setHowGroupOpen] = useState(false);

  useEffect(() => {
    getDataCoverage()
      .then((data) => {
        setCoverage(data);
        setCoverageError(null);
        if (data.states_covered.length > 0) {
          setDomicileState((prev) => prev || data.states_covered[0]);
        }
      })
      .catch(() => {
        setCoverageError(
          "Could not reach the prediction server. Make sure the API is running at http://127.0.0.1:8000",
        );
      });
  }, []);

  const fetchRankFromScore = useCallback(async () => {
    const scoreNum = parseInt(score, 10);
    if (Number.isNaN(scoreNum) || score.trim() === "") {
      setRankResult(null);
      return;
    }
    setRankLoading(true);
    setError(null);
    try {
      const result = await predictRank({
        score: scoreNum,
        category,
        year,
      });
      setRankResult(result);
      setRank(String(result.predicted_rank));
    } catch (e) {
      setRankResult(null);
      setError(
        e instanceof ApiError ? e.message : "Could not estimate your rank from that score",
      );
    } finally {
      setRankLoading(false);
    }
  }, [score, category, year]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (score.trim()) fetchRankFromScore();
      else setRankResult(null);
    }, 400);
    return () => clearTimeout(t);
  }, [score, category, year, fetchRankFromScore]);

  const stateQuotaSelected = quota === "state" || quota === "both";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setCollegeResult(null);

    const rankNum = parseInt(rank, 10);
    if (Number.isNaN(rankNum) || rankNum < 1) {
      setError("Please enter your rank, or enter your score so we can estimate it");
      return;
    }
    if (!domicileState) {
      setError("Please select your home state");
      return;
    }

    if (stateQuotaSelected) return;

    setSubmitLoading(true);
    try {
      const result = await predictColleges({
        rank: rankNum,
        category,
        domicile_state: domicileState,
        quota_preference: quota,
        target_round: targetRound,
        year,
      });
      setCollegeResult(result);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Something went wrong. Please try again.",
      );
    } finally {
      setSubmitLoading(false);
    }
  }

  const states = coverage?.states_covered ?? [];

  return (
    <div className="space-y-8">
      {/* Hero */}
      <section className="hero-panel">
        <div className="relative z-10 space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-brand-200/60 bg-brand-50/80 px-3 py-1.5 text-xs font-semibold text-brand-700">
            <Sparkles className="h-3.5 w-3.5" />
            Based on MCC counselling data 2021–2024
          </div>

          <div className="space-y-3">
            <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-brand-950 sm:text-4xl">
              {COPY.hero.title}
            </h1>
            <p className="max-w-2xl text-base leading-relaxed text-brand-900/75">
              {COPY.hero.subtitle}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {COPY.hero.steps.map((step, i) => (
              <div key={step} className="step-pill">
                <span className="step-number">{i + 1}</span>
                <span>{step}</span>
                {i < COPY.hero.steps.length - 1 && (
                  <ChevronRight className="hidden h-4 w-4 text-brand-300 sm:inline" />
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Form */}
      <form onSubmit={handleSubmit} className="form-card space-y-8">
        <FormSection title={COPY.form.examDetails} icon={ClipboardList}>
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="score">{COPY.form.scoreLabel}</Label>
              <Input
                id="score"
                type="number"
                min={0}
                max={720}
                placeholder="e.g. 650"
                value={score}
                onChange={(e) => setScore(e.target.value)}
              />
              <p className="text-xs leading-relaxed text-brand-900/50">
                {COPY.form.scoreHelper}
              </p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="rank">{COPY.form.rankLabel}</Label>
              <Input
                id="rank"
                type="number"
                min={1}
                required
                placeholder="e.g. 5000"
                value={rank}
                onChange={(e) => setRank(e.target.value)}
              />
              <p className="text-xs leading-relaxed text-brand-900/50">
                {COPY.form.rankHelper}
              </p>
            </div>
          </div>
          <div className="space-y-2">
            <Label>{COPY.form.categoryLabel}</Label>
            <Select
              value={category}
              onValueChange={(v) => setCategory(v as Category)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {CATEGORIES.map((c) => (
                  <SelectItem key={c.value} value={c.value}>
                    {c.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </FormSection>

        <div className="h-px bg-gradient-to-r from-transparent via-brand-200 to-transparent" />

        <FormSection title={COPY.form.preferences} icon={SlidersHorizontal}>
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="space-y-2">
              <Label>{COPY.form.homeStateLabel}</Label>
              <Select
                value={domicileState || undefined}
                onValueChange={setDomicileState}
                disabled={states.length === 0}
              >
                <SelectTrigger>
                  <SelectValue
                    placeholder={
                      states.length === 0
                        ? "Loading states…"
                        : "Select state"
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {states.map((s) => (
                    <SelectItem key={s} value={s}>
                      {s}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>{COPY.form.quotaLabel}</Label>
              <Select
                value={quota}
                onValueChange={(v) => setQuota(v as QuotaPreference)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {QUOTA_OPTIONS.map((q) => (
                    <SelectItem key={q.value} value={q.value}>
                      {q.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>{COPY.form.roundLabel}</Label>
              <Select
                value={targetRound}
                onValueChange={(v) => setTargetRound(v as TargetRound)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ROUND_OPTIONS.map((r) => (
                    <SelectItem key={r.value} value={r.value}>
                      {r.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>{COPY.form.yearLabel}</Label>
              <Select
                value={String(year)}
                onValueChange={(v) => setYear(parseInt(v, 10))}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {YEAR_OPTIONS.map((y) => (
                    <SelectItem key={y} value={String(y)}>
                      {y}
                      {y === 2026 ? " (estimate)" : ""}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </FormSection>

        {stateQuotaSelected && (
          <div
            role="alert"
            className="flex gap-3 rounded-2xl border-2 border-amber-300/80 bg-amber-50 px-5 py-4 text-sm text-amber-950"
          >
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            <div>
              <p className="font-bold">{COPY.form.stateQuotaWarning.title}</p>
              <p className="mt-1 leading-relaxed">{COPY.form.stateQuotaWarning.body}</p>
            </div>
          </div>
        )}

        <Button
          type="submit"
          size="lg"
          className="w-full text-base"
          disabled={submitLoading || stateQuotaSelected}
        >
          {submitLoading && <Loader2 className="mr-2 h-5 w-5 animate-spin" />}
          {COPY.form.submit}
        </Button>
      </form>

      <LimitationsPanel coverage={coverage} />

      {coverageError && (
        <div
          role="alert"
          className="rounded-2xl border-2 border-red-200 bg-red-50 px-5 py-4 text-sm font-medium text-red-900"
        >
          {coverageError}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-2xl border-2 border-red-200 bg-red-50 px-5 py-4 text-sm font-medium text-red-900"
        >
          {error}
        </div>
      )}

      {rankLoading && score.trim() && (
        <p className="text-center text-sm text-brand-700/70">
          Estimating your rank…
        </p>
      )}

      {rankResult && !rankLoading && score.trim() && (
        <RankDisplay rank={rankResult} year={year} />
      )}

      {submitLoading && <ResultsSkeleton />}

      {collegeResult && !submitLoading && (
        <div className="space-y-10">
          {collegeResult.metadata.extrapolated && collegeResult.metadata.note && (
            <div className="rounded-2xl border border-brand-200 bg-brand-50/60 px-5 py-4 text-sm leading-relaxed text-brand-900">
              {humanizeMetadataNote(collegeResult.metadata.note)}
            </div>
          )}

          <TierSection tier="Safe" colleges={collegeResult.tiers.safe} />
          <TierSection tier="Moderate" colleges={collegeResult.tiers.moderate} />
          <TierSection tier="Reach" colleges={collegeResult.tiers.reach} />

          {collegeResult.tiers.low_confidence.length > 0 && (
            <section className="space-y-4">
              <div>
                <h2 className="text-2xl font-bold text-brand-950">
                  {COPY.tiers.limitedDataTitle}
                </h2>
                <p className="mt-1 text-sm text-brand-900/60">
                  {COPY.tiers.limitedDataBody}
                  {collegeResult.tiers.low_confidence.length > 30 &&
                    ` Showing first 30 of ${collegeResult.tiers.low_confidence.length}.`}
                </p>
              </div>
              <div className="space-y-3">
                {collegeResult.tiers.low_confidence.slice(0, 30).map((c) => (
                  <LowConfidenceCard key={`${c.college_id}-${c.course}`} college={c} />
                ))}
              </div>
            </section>
          )}

          <Collapsible open={howGroupOpen} onOpenChange={setHowGroupOpen}>
            <CollapsibleTrigger className="flex w-full items-center justify-between rounded-2xl border border-brand-200 bg-white px-5 py-4 text-left text-sm font-semibold text-brand-950 shadow-sm hover:bg-brand-50/50">
              <span>{COPY.tiers.howWeGroup}</span>
              <CollapsibleChevron open={howGroupOpen} />
            </CollapsibleTrigger>
            <CollapsibleContent className="mt-2 rounded-2xl border border-brand-200 bg-white px-5 py-4 text-sm leading-relaxed text-brand-900/80">
              {COPY.tiers.howWeGroupBody}
            </CollapsibleContent>
          </Collapsible>
        </div>
      )}
    </div>
  );
}
