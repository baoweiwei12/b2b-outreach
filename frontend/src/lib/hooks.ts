import { useCallback, useMemo } from "react";
import { useParams } from "react-router";
import { useMeta } from "../api/queries";
import type { Limits } from "../api/types";
import { DEFAULT_LIMITS } from "./drafts";
import { CLOSED_FALLBACK, ST_FALLBACK } from "./labels";

/** The campaign named in the URL (/c/:campaign/...). */
export function useCampaign(): string {
  return useParams().campaign ?? "";
}

/** Builds paths inside the current campaign: to("approve") -> /c/<campaign>/approve */
export function useCampaignPath(): (page: string) => string {
  const c = useCampaign();
  return useCallback((page: string) => `/c/${encodeURIComponent(c)}/${page}`, [c]);
}

export function useLimits(): Limits {
  return useMeta().data?.limits ?? DEFAULT_LIMITS;
}

export function useStatusLabels(): Record<string, string> {
  const statuses = useMeta().data?.statuses;
  return useMemo(
    () => ({ ...ST_FALLBACK, ...Object.fromEntries((statuses ?? []).map((s) => [s.value, s.label])) }),
    [statuses],
  );
}

export function useClosedStatuses(): string[] {
  return useMeta().data?.closed ?? CLOSED_FALLBACK;
}
