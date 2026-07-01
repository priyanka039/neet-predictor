import type { Metadata } from "next";
import { SiteHeader } from "@/components/site-header";
import { PredictPageClient } from "@/components/predict-page-client";

export const metadata: Metadata = {
  title: "Find colleges | NEET College Finder",
  description: "Find colleges that match your NEET rank",
};

export default function PredictPage() {
  return (
    <>
      <SiteHeader />
      <main className="page-container pb-16 pt-6 sm:pt-8">
        <PredictPageClient />
      </main>
    </>
  );
}
