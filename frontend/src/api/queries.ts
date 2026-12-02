import { useQuery, type QueryClient } from "@tanstack/react-query";
import { api, call } from "./client";
import type { DocName, DocSave, DraftChange, DraftOut, LeadPatch, QuoteBuild, QuoteDetail, QuoteTarget } from "./types";

/** How often the page re-reads the server while it is visible (the agent works in the background). */
export const POLL_MS = 8000;

export const keys = {
  meta: ["meta"] as const,
  campaigns: ["campaigns"] as const,
  campaign: (c: string) => ["c", c] as const,
  overview: (c: string) => ["c", c, "overview"] as const,
  drafts: (c: string) => ["c", c, "drafts"] as const,
  leads: (c: string) => ["c", c, "leads"] as const,
  lead: (c: string, code: string) => ["c", c, "lead", code] as const,
  doc: (c: string, name: DocName) => ["c", c, "doc", name] as const,
  quotes: ["quotes"] as const,
  quote: (name: string) => ["quotes", name] as const,
};

const inCampaign = (campaign: string) => ({ params: { path: { campaign } } });

// ---- reads ---------------------------------------------------------------------------------

export const fetchDrafts = (c: string) => call(api.GET("/api/campaigns/{campaign}/drafts", inCampaign(c)));
export const fetchDoc = (c: string, name: DocName) =>
  call(api.GET("/api/campaigns/{campaign}/docs/{doc}", { params: { path: { campaign: c, doc: name } } }));

export const useMeta = () =>
  useQuery({ queryKey: keys.meta, queryFn: () => call(api.GET("/api/meta")), staleTime: Infinity });

export const useCampaigns = () =>
  useQuery({ queryKey: keys.campaigns, queryFn: () => call(api.GET("/api/campaigns")), refetchInterval: POLL_MS });

export const useOverview = (c: string) =>
  useQuery({
    queryKey: keys.overview(c),
    queryFn: () => call(api.GET("/api/campaigns/{campaign}/overview", inCampaign(c))),
    refetchInterval: POLL_MS,
    enabled: c !== "",
  });

// The shell asks for these with "" when there is no campaign (only 报价单 is open).
export const useDrafts = (c: string) =>
  useQuery({ queryKey: keys.drafts(c), queryFn: () => fetchDrafts(c), refetchInterval: POLL_MS, enabled: c !== "" });

export const useLeads = (c: string) =>
  useQuery({
    queryKey: keys.leads(c),
    queryFn: () => call(api.GET("/api/campaigns/{campaign}/leads", inCampaign(c))),
    refetchInterval: POLL_MS,
    enabled: c !== "",
  });

export const useLead = (c: string, code: string) =>
  useQuery({
    queryKey: keys.lead(c, code),
    queryFn: () =>
      call(api.GET("/api/campaigns/{campaign}/leads/{code}", { params: { path: { campaign: c, code } } })),
    refetchInterval: POLL_MS,
  });

export const useDoc = (c: string, name: DocName) =>
  useQuery({ queryKey: keys.doc(c, name), queryFn: () => fetchDoc(c, name), refetchInterval: POLL_MS });

export const useQuotes = () =>
  useQuery({ queryKey: keys.quotes, queryFn: () => call(api.GET("/api/quotes")), refetchInterval: POLL_MS });

export const useQuote = (name: string) =>
  useQuery({
    queryKey: keys.quote(name),
    queryFn: () => call(api.GET("/api/quotes/{name}", { params: { path: { name } } })),
    refetchInterval: POLL_MS,
  });

// ---- writes --------------------------------------------------------------------------------

const draftPath = (campaign: string, code: string) => ({ params: { path: { campaign, code } } });

export const draftActions = {
  approve: (c: string, code: string, body: DraftChange) =>
    call(api.POST("/api/campaigns/{campaign}/drafts/{code}/approve", { ...draftPath(c, code), body })),
  save: (c: string, code: string, body: DraftChange) =>
    call(api.POST("/api/campaigns/{campaign}/drafts/{code}/save", { ...draftPath(c, code), body })),
  unapprove: (c: string, code: string) =>
    call(api.POST("/api/campaigns/{campaign}/drafts/{code}/unapprove", { ...draftPath(c, code), body: {} })),
  skip: (c: string, code: string, reason: string) =>
    call(api.POST("/api/campaigns/{campaign}/drafts/{code}/skip", { ...draftPath(c, code), body: { reason } })),
  restore: (c: string, code: string) =>
    call(api.POST("/api/campaigns/{campaign}/drafts/{code}/restore", { ...draftPath(c, code), body: {} })),
};

export const patchLead = (c: string, code: string, body: LeadPatch) =>
  call(api.PATCH("/api/campaigns/{campaign}/leads/{code}", { ...draftPath(c, code), body }));

export const saveDoc = (c: string, name: DocName, body: DocSave) =>
  call(api.PUT("/api/campaigns/{campaign}/docs/{doc}", { params: { path: { campaign: c, doc: name } }, body }));

export const quoteActions = {
  exclude: (name: string, offerId: string, excluded: boolean) =>
    call(api.PATCH("/api/quotes/{name}/items/{offer_id}", { params: { path: { name, offer_id: offerId } }, body: { excluded } })),
  build: (name: string, body: QuoteBuild) =>
    call(api.POST("/api/quotes/{name}/build", { params: { path: { name } }, body })),
  open: (name: string, target: QuoteTarget) =>
    call(api.POST("/api/quotes/{name}/open", { params: { path: { name } }, body: { target } })),
};

/** Show a quote the server just returned, and refresh the list's counts. */
export function putQuote(qc: QueryClient, d: QuoteDetail): Promise<void> {
  qc.setQueryData(keys.quote(d.name), d);
  return qc.invalidateQueries({ queryKey: keys.quotes, exact: true });
}

/** Put a draft the server just returned into the cached list, so its card updates at once. */
export function putDraft(qc: QueryClient, c: string, d: DraftOut): void {
  qc.setQueryData<DraftOut[]>(keys.drafts(c), (old) => old?.map((x) => (x.id === d.id ? d : x)));
}

/** Re-read everything about a campaign after a change (counts, badges, the lead drawer...). */
export function refreshCampaign(qc: QueryClient, c: string): Promise<unknown> {
  return Promise.all([
    qc.invalidateQueries({ queryKey: keys.campaign(c) }),
    qc.invalidateQueries({ queryKey: keys.campaigns }),
  ]);
}
