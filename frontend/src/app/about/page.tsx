import type { Metadata } from "next";
import Link from "next/link";
import { SiteHeader } from "@/components/site-header";
import { getDataCoverage } from "@/lib/api";
import { ACCURACY_CHECKS, DATA_SOURCES } from "@/lib/types";
import { COPY, humanizeLimitation } from "@/lib/student-copy";

export const metadata: Metadata = {
  title: "About | NEET College Finder",
  description: "What this tool is, what it is not, and how accurate it is",
};

export default async function AboutPage() {
  let coverage = null;
  try {
    coverage = await getDataCoverage();
  } catch {
    /* render static content if API unavailable at build time */
  }

  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-3xl px-4 py-6 pb-12">
        <article className="space-y-8">
          <header>
            <h1 className="text-2xl font-bold text-brand-950 sm:text-3xl">
              {COPY.about.title}
            </h1>
          </header>

          <section className="rounded-2xl border-2 border-brand-200 bg-white p-5 shadow-card">
            <h2 className="text-lg font-bold text-brand-950">What this is</h2>
            <p className="mt-2 text-sm leading-relaxed text-brand-900/80">
              {COPY.about.whatIs}
            </p>
          </section>

          <section className="rounded-2xl border-2 border-brand-200 bg-white p-5 shadow-card">
            <h2 className="text-lg font-bold text-brand-950">What this is not</h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-brand-900/80">
              {COPY.about.whatIsNot.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>

          <section className="rounded-2xl border-2 border-brand-200 bg-white p-5 shadow-card">
            <h2 className="text-lg font-bold text-brand-950">
              Things we&apos;re still working on
            </h2>
            {coverage ? (
              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-brand-900/80">
                {coverage.known_limitations.map((item) => (
                  <li key={item}>{humanizeLimitation(item)}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">
                Start the server to see the latest list.
              </p>
            )}
          </section>

          <section className="rounded-2xl border-2 border-brand-200 bg-white p-5 shadow-card">
            <h2 className="text-lg font-bold text-brand-950">
              {COPY.about.accuracyTitle}
            </h2>
            <p className="mt-2 text-sm text-brand-900/80">{COPY.about.accuracyIntro}</p>
            <div className="mt-4 overflow-x-auto rounded-xl border border-brand-200">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-brand-200 bg-brand-50 text-xs font-semibold uppercase text-brand-700">
                  <tr>
                    <th className="px-4 py-3">Check</th>
                    <th className="px-4 py-3">What it means</th>
                    <th className="px-4 py-3">Typical error</th>
                  </tr>
                </thead>
                <tbody>
                  {ACCURACY_CHECKS.map((row) => (
                    <tr key={row.check} className="border-b border-brand-100 last:border-0">
                      <td className="px-4 py-3 font-medium">{row.check}</td>
                      <td className="px-4 py-3 text-brand-900/80">{row.meaning}</td>
                      <td className="px-4 py-3">{row.error}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-muted-foreground">
              {COPY.about.accuracyFootnote}
            </p>
          </section>

          <section className="rounded-2xl border-2 border-brand-200 bg-white p-5 shadow-card">
            <h2 className="text-lg font-bold text-brand-950">
              {COPY.about.sourcesTitle}
            </h2>
            <ul className="mt-3 space-y-2 text-sm">
              {DATA_SOURCES.map((src) => (
                <li key={src.url}>
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-brand-600 hover:text-brand-700 hover:underline"
                  >
                    {src.name}
                  </a>
                  {"note" in src && (
                    <span className="text-brand-900/70"> — {src.note}</span>
                  )}
                </li>
              ))}
            </ul>
          </section>

          {coverage && (
            <section className="rounded-2xl border-2 border-brand-200 bg-brand-50 px-5 py-4 text-sm text-brand-900">
              <p>
                Covers {coverage.years_available.join(", ")} ·{" "}
                {coverage.total_colleges} colleges · {coverage.states_covered_count}{" "}
                states
              </p>
            </section>
          )}

          <p className="text-sm">
            <Link
              href="/predict"
              className="font-medium text-brand-600 hover:text-brand-700 hover:underline"
            >
              ← Back to college finder
            </Link>
          </p>
        </article>
      </main>
    </>
  );
}
