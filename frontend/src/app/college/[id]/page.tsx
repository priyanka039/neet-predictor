import type { Metadata } from "next";
import { CollegeDetailClient } from "@/components/college-detail-client";

export const metadata: Metadata = {
  title: "College history | NEET UG Predictor",
};

export default function CollegePage({
  params,
}: {
  params: { id: string };
}) {
  const collegeId = parseInt(params.id, 10);
  return <CollegeDetailClient collegeId={collegeId} />;
}
