import type { components } from "./schema";

type Schemas = components["schemas"];

export type Meta = Schemas["Meta"];
export type Limits = Schemas["Limits"];
export type CampaignList = Schemas["CampaignList"];
export type Overview = Schemas["Overview"];
export type DraftOut = Schemas["DraftOut"];
export type DraftChange = Schemas["DraftChange"];
export type LeadOut = Schemas["LeadOut"];
export type LeadDetail = Schemas["LeadDetail"];
export type LeadPatch = Schemas["LeadPatch"];
export type LogOut = Schemas["LogOut"];
export type TodoItem = Schemas["TodoItem"];
export type DocOut = Schemas["DocOut"];
export type QuoteList = Schemas["QuoteList"];
export type QuoteSummary = Schemas["QuoteSummary"];
export type QuoteDetail = Schemas["QuoteDetail"];
export type QuoteItem = Schemas["QuoteItem"];
export type QuoteTier = Schemas["QuoteTier"];
export type QuoteBuild = Schemas["QuoteBuild"];
export type QuoteBuildInfo = Schemas["QuoteBuildInfo"];
export type QuoteTarget = Schemas["QuoteOpen"]["target"];
export type DocSave = Schemas["DocSave"];

export type DocName = "campaign.md" | "playbook.md";
export const DOCS: readonly DocName[] = ["campaign.md", "playbook.md"];
/** The doc named by ?doc= (campaign.md when absent or unknown). */
export const toDoc = (v: string | null): DocName => (v === "playbook.md" ? "playbook.md" : "campaign.md");
