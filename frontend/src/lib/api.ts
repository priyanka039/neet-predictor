import type {
  ApiValidationError,
  CollegeHistoryResponse,
  DataCoverageResponse,
  PredictCollegesRequest,
  PredictCollegesResponse,
  PredictRankRequest,
  PredictRankResponse,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function formatValidationError(body: ApiValidationError): string {
  if (typeof body.detail === "string") return body.detail;
  return body.detail
    .map((e) => {
      const field = e.loc.filter((x) => x !== "body").join(".");
      return field ? `${field}: ${e.msg}` : e.msg;
    })
    .join("; ");
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as ApiValidationError;
      message = formatValidationError(body);
    } catch {
      /* keep default */
    }
    throw new ApiError(message, res.status);
  }

  return res.json() as Promise<T>;
}

export function predictRank(body: PredictRankRequest): Promise<PredictRankResponse> {
  return apiFetch<PredictRankResponse>("/predict/rank", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function predictColleges(
  body: PredictCollegesRequest,
): Promise<PredictCollegesResponse> {
  return apiFetch<PredictCollegesResponse>("/predict/colleges", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getCollegeHistory(
  collegeId: number,
): Promise<CollegeHistoryResponse> {
  return apiFetch<CollegeHistoryResponse>(`/colleges/${collegeId}/history`);
}

export function getDataCoverage(): Promise<DataCoverageResponse> {
  return apiFetch<DataCoverageResponse>("/meta/data-coverage");
}
