const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000/api/v1";
let csrfToken = "";
export function setCsrfToken(token: string) { csrfToken = token; }

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (["POST", "PATCH", "PUT", "DELETE"].includes((init.method ?? "GET").toUpperCase()) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail ?? `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export interface User { id: string; email: string; role: string; is_impersonating?: boolean; admin_email?: string | null; impersonated_business_id?: string | null; }
export interface Business {
  id: string; legal_form: "IP" | "LEGAL_ENTITY"; display_name: string;
  country_code: string; region_code: string | null; region_territory_code: string | null; municipality_code: string | null; municipality: string | null; tax_regime: string | null; has_employees: boolean | null;
}
export interface Territory { code:string; name:string; level:"country"|"region"|"municipality"; parent_code:string|null; }
export interface AdminUser {id:string;email:string;role:string;is_active:boolean;created_at:string;}
export interface BusinessSignal {
  id:string; signal_type:"legal_change"|"publication"|"procurement"|"deadline";
  title:string; what_happened:string; why_relevant:string; recommended_action:string;
  due_at:string|null; significance:number; urgency_score:number; impact_score:number; confidence:number;
  confidence_breakdown:Record<string,unknown>; scoring_breakdown:Record<string,unknown>;
  sources:Array<{label:string;url?:string|null;published_at?:string|null;[key:string]:unknown}>;
  verification_status:"verified"|"unverified"|"source_data"|"rejected";
  status:"new"|"in_progress"|"completed"|"not_relevant"; not_relevant_reason:string|null;
  created_at:string; updated_at:string;
}
export interface TodayOverview {
  top_actions:BusinessSignal[]; upcoming_deadlines:BusinessSignal[]; new_this_week:number;
  data_status:Array<{kind:string;label:string}>; as_of:string;
}
export interface ApplicabilityRule {
  id:string; slug:string; topic:string; conditions:Record<string,unknown>;
  include_terms:string[]; exclude_terms:string[]; weight:number; explanation:string;
  version:number; is_active:boolean; affected_businesses:number; updated_at:string;
}
export interface OkvedItem { code: string; name: string; is_primary: boolean; }
export interface Okpd2SearchItem { code:string; name:string; parent_code:string|null; level:number; }
export interface Okpd2CatalogStatus { source:string; source_url:string; automatic_updates:boolean; version:string|null; source_updated:string|null; synced_at:string|null; records:number; content_sha256:string|null; }
export interface OkvedCatalogStatus {
  source: string; automatic_updates: boolean; version: string | null;
  synced_at: string | null; source_updated?: string | null; records: number;
}
export interface LawSource {
  id: string; slug: string; name: string; owner: string; source_type: string;
  content_class: string; access_mode: string; website_url: string; default_territory_level: "unknown"|"federal"|"region"|"municipality"; default_territory_code: string|null; is_enabled: boolean;
  polling_interval_minutes: number; last_checked_at: string | null; last_success_at: string | null; last_error: string | null;
}
export interface LegalDocument {
  id: string; source_id: string; source_name: string; title: string; summary: string | null;
  document_url: string; document_type: string; legal_status: string; published_at: string | null; first_seen_at: string;
  territory_level:"unknown"|"federal"|"region"|"municipality"; territory_code:string|null; topics:string[]; legal_forms:string[]; procurement_law:"44_fz"|"223_fz"|null; law_code:"44_fz"|"223_fz"|null;
}
export interface SourceSyncResult { source: string; status: string; items_seen?: number; items_created?: number; items_updated?: number; error?: string; }
export interface BusinessFeedItem extends LegalDocument { category: string; relevance_level: "high" | "medium"; relevance_reason: string; matched_traits?: { field: string; values: (string | number | boolean)[] }[]; missing_fields?: string[]; }
export interface LegalChunkSearchResult { id:string; document_id:string; document_title:string; source_name:string; article_number:string|null; part_number:string|null; heading:string|null; content:string; source_url:string; version_label:string|null; effective_from:string|null; effective_to:string|null; legal_status:string; rank:number; retrieval_methods?:string[]; }
export interface LegalChangeItem { id:string; document_title:string; source_name:string; document_url:string; version_label:string|null; section_path:string; previous_section_path:string|null; change_type:string; summary:string|null; before_text:string|null; after_text:string|null; effective_from:string|null; effective_state:"in_force"|"future"|"date_unverified"; is_verified:boolean; verified_at:string|null; verification_note:string|null; review_status:"unreviewed"|"confirmed"|"rejected"; reviewed_at:string|null; review_note:string|null; detected_at:string; }
export interface AdminLegalChangeItem { id:string; document_title:string; source_name:string; document_url:string; section_path:string; previous_section_path:string|null; change_type:string; summary:string|null; before_text:string|null; after_text:string|null; effective_from:string|null; is_verified:boolean; verified_at:string|null; verification_note:string|null; review_status:"unreviewed"|"confirmed"|"rejected"; reviewed_at:string|null; review_note:string|null; detected_at:string; }
export interface RiskItem { id:string; kind:string; severity:"critical"|"high"|"medium"|"low"|"info"; title:string; description:string; action:string; source_url:string|null; effective_from:string|null; verification_state:string; source_name?:string; section_path?:string|null; match_reasons:string[]; }
export interface AdminAuditItem { id:string; actor_email:string|null; action:string; entity_type:string; entity_id:string|null; details:Record<string,unknown>; created_at:string; }
export interface NotificationItem { id:string; business_id:string|null; kind:string; severity:string; title:string; body:string; payload:Record<string,unknown>; created_at:string; read_at:string|null; }
export interface NotificationPreferences { weekly_digest_enabled:boolean; urgent_risks_enabled:boolean; timezone_name:string; }
export interface NotificationFeed { items:NotificationItem[]; unread_count:number; preferences:NotificationPreferences; }
export interface RiskFeed { items:RiskItem[]; data_gaps:string[]; summary:{total:number;urgent:number;legal_changes:number;procurement_deadlines:number;source_connected:boolean;profile_configured:boolean}; assessment_at:string; disclaimer:string; }
export interface ProcurementProfile { business_id:string; okpd2_codes:string[]; procurement_law:"44_fz"|"223_fz"|"both"; participation_status:"unknown"|"not_participating"|"planning"|"participating"; min_amount:number|null; max_amount:number|null; experience_years:number|null; }
export interface ProcurementNotice { id:string; purchase_number:string|null; procurement_law:string; title:string; description:string|null; customer_name:string|null; customer_inn:string|null; region_code:string|null; okpd2_codes:string[]; matched_okpd2_codes:string[]; initial_price:number|null; currency:string; published_at:string|null; application_deadline:string|null; status:string; notice_url:string; match_score:number; match_reasons:string[]; fetched_at:string; }
export interface ProcurementFeed { items:ProcurementNotice[]; profile_configured:boolean; source_status:{source:string;access_status:string;connected:boolean;notice_count:number;last_checked_at:string|null;last_success_at:string|null;stale?:boolean;last_error:string|null}; message:string|null; }
export type BusinessPayload = Omit<Business, "id">;
export const api = {
  me: () => request<User>("/auth/me"),
  users: () => request<AdminUser[]>("/auth/users"),
  createInvitation: (email:string) => request<{id:string;email:string;invite_path:string;expires_at:string}>("/auth/invitations",{method:"POST",body:JSON.stringify({email})}),
  setUserActive: (id:string,is_active:boolean) => request<{id:string;email:string;is_active:boolean}>("/auth/users/"+id+"/active",{method:"PATCH",body:JSON.stringify({is_active})}),
  issuePasswordReset: (id:string) => request<{user_id:string;email:string;reset_path:string;expires_at:string}>("/auth/users/"+id+"/password-reset",{method:"POST"}),
  inspectInvitation: (token:string) => request<{email:string;expires_at:string}>("/auth/invitations/"+token),
  acceptInvitation: async (token:string,password:string) => {const result=await request<{user:User;csrf_token:string}>("/auth/invitations/accept",{method:"POST",body:JSON.stringify({token,password})});setCsrfToken(result.csrf_token);return result.user;},
  inspectPasswordReset: (token:string) => request<{email:string;expires_at:string}>("/auth/password-reset/"+token),
  completePasswordReset: async (token:string,password:string) => {const result=await request<{user:User;csrf_token:string}>("/auth/password-reset/complete",{method:"POST",body:JSON.stringify({token,password})});setCsrfToken(result.csrf_token);return result.user;},

  restore: async () => {
    const result = await request<{user:User;csrf_token:string}>("/auth/session");
    setCsrfToken(result.csrf_token);
    return result.user;
  },
  login: async (email: string, password: string) => {
    const result = await request<{user:User;csrf_token:string}>("/auth/login",{method:"POST",body:JSON.stringify({email,password})});
    setCsrfToken(result.csrf_token); return result.user;
  },
  setup: async (setup_token:string,email:string,password:string) => {
    const result = await request<{user:User;csrf_token:string}>("/auth/setup",{method:"POST",body:JSON.stringify({setup_token,email,password})});
    setCsrfToken(result.csrf_token); return result.user;
  },
  logout: () => request<void>("/auth/logout",{method:"POST"}),
  startImpersonation: async (businessId:string) => {
    const result = await request<{user:User;csrf_token:string}>(`/auth/impersonation/start/${businessId}`,{method:"POST"});
    setCsrfToken(result.csrf_token); return result.user;
  },
  stopImpersonation: async () => {
    const result = await request<{user:User;csrf_token:string}>("/auth/impersonation/stop",{method:"POST"});
    setCsrfToken(result.csrf_token); return result.user;
  },
  businesses: () => request<Business[]>("/businesses"),
  createBusiness: (payload:BusinessPayload) => request<Business>("/businesses",{method:"POST",body:JSON.stringify(payload)}),
  updateBusiness: (id:string,payload:Partial<BusinessPayload>) => request<Business>(`/businesses/${id}`,{method:"PATCH",body:JSON.stringify(payload)}),
  okved: (businessId:string) => request<OkvedItem[]>(`/businesses/${businessId}/okved`),
  searchOkved: (q:string) => request<Pick<OkvedItem,"code"|"name">[]>(`/okved/search?q=${encodeURIComponent(q)}`),
  saveOkved: (businessId:string,codes:string[]) => request<OkvedItem[]>(`/businesses/${businessId}/okved`,{method:"PUT",body:JSON.stringify({codes})}),
  okvedCatalogStatus: () => request<OkvedCatalogStatus>("/okved/catalog-status"),
  searchOkpd2: (q:string,limit=30) => request<Okpd2SearchItem[]>("/okpd2/search?q="+encodeURIComponent(q)+"&limit="+limit),
  okpd2CatalogStatus: () => request<Okpd2CatalogStatus>("/okpd2/catalog-status"),
  territories: (level:"country"|"region"|"municipality",q="",parentCode?:string) => {
    const params = new URLSearchParams({ level, limit:"100" });
    if (q) params.set("q", q);
    if (parentCode) params.set("parent_code", parentCode);
    return request<Territory[]>("/applicability/territories?"+params.toString());
  },
  territoryCatalogStatus: () => request<{source:string;source_url:string;counts:Record<string,number>}>("/applicability/territories/status"),
  businessSignals: (businessId:string) => request<BusinessSignal[]>("/businesses/"+businessId+"/signals"),
  todayOverview: (businessId:string) => request<TodayOverview>("/businesses/"+businessId+"/today"),
  createBusinessDeadline: (businessId:string,payload:{title:string;description:string|null;deadline_type:"user_task"|"tax"|"reporting"|"legal"|"other";due_at:string;source_url:string|null;source_label:string|null}) => request<{id:string;title:string;due_at:string}>("/businesses/"+businessId+"/deadlines",{method:"POST",body:JSON.stringify(payload)}),
  updateSignalStatus: (id:string,payload:{status:"new"|"in_progress"|"completed"|"not_relevant";reason?:string|null}) => request<BusinessSignal>("/signals/"+id+"/status",{method:"PATCH",body:JSON.stringify(payload)}),
  updateDocumentApplicability: (id:string,payload:{territory_level:"unknown"|"federal"|"region"|"municipality";territory_code:string|null;topics:string[];legal_forms:string[];procurement_law:"44_fz"|"223_fz"|null;law_code:"44_fz"|"223_fz"|null}) => request<{id:string}>("/legislation/admin/documents/"+id+"/applicability",{method:"PATCH",body:JSON.stringify(payload)}),
  applicabilityRules: () => request<ApplicabilityRule[]>("/applicability/rules"),
  createApplicabilityRule: (payload:Omit<ApplicabilityRule,"id"|"version"|"affected_businesses"|"updated_at">) => request<ApplicabilityRule>("/applicability/rules",{method:"POST",body:JSON.stringify(payload)}),
  updateApplicabilityRule: (id:string,payload:Omit<ApplicabilityRule,"id"|"version"|"affected_businesses"|"updated_at">) => request<ApplicabilityRule>("/applicability/rules/"+id,{method:"PATCH",body:JSON.stringify(payload)}),
  syncTerritories: () => request<{regions_created:number;municipalities_created:number;updated:number;total_regions:number;total_municipalities:number;source_file?:string;source_updated?:string}>("/applicability/territories/sync",{method:"POST"}),
  syncOfficialOkpd2: () => request<Okpd2CatalogStatus & {imported:number}>("/okpd2/sync-official",{method:"POST"}),
  uploadOkpd2Catalog: async (file: File) => {
    const headers = new Headers({ "Content-Type": file.type || "text/csv", "X-File-Name": file.name });
    if (csrfToken) headers.set("X-CSRF-Token", csrfToken);
    const response = await fetch(API_BASE+"/okpd2/import", { method: "POST", headers, body: file, credentials: "include" });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail ?? "Request failed ("+response.status+")");
    }
    return response.json() as Promise<Okpd2CatalogStatus & { imported:number }>;
  },
  uploadOkvedCatalog: async (file: File) => {
    const headers = new Headers({ "Content-Type": "text/csv" });
    if (csrfToken) headers.set("X-CSRF-Token", csrfToken);
    const response = await fetch(`${API_BASE}/okved/import`, { method: "POST", headers, body: file, credentials: "include" });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail ?? `Request failed (${response.status})`);
    }
    return response.json() as Promise<{ imported: number; total: number }>;
  },
  legislationSources: () => request<LawSource[]>("/legislation/sources"),
  updateLawSource: (id:string,payload:{is_enabled?:boolean;polling_interval_minutes?:number;default_territory_level?:"unknown"|"federal"|"region"|"municipality";default_territory_code?:string|null}) => request<{id:string;is_enabled:boolean;polling_interval_minutes:number;default_territory_level:string;default_territory_code:string|null}>(`/legislation/admin/sources/${id}`,{method:"PATCH",body:JSON.stringify(payload)}),
  legalDocuments: () => request<LegalDocument[]>("/legislation/documents"),
  businessFeed: (businessId:string) => request<BusinessFeedItem[]>(`/legislation/business-feed/${businessId}`),
  procurementProfile: (businessId:string) => request<ProcurementProfile>(`/businesses/${businessId}/procurement-profile`),
  saveProcurementProfile: (businessId:string,payload:Omit<ProcurementProfile,"business_id">) => request<ProcurementProfile>(`/businesses/${businessId}/procurement-profile`,{method:"PUT",body:JSON.stringify(payload)}),
  procurementNotices: (businessId:string) => request<ProcurementFeed>(`/procurements/businesses/${businessId}/notices`),
  businessRisks: (businessId:string) => request<RiskFeed>("/risks/businesses/"+businessId),
  adminAudit: () => request<AdminAuditItem[]>("/legislation/admin/audit?limit=100"),
  notifications: () => request<NotificationFeed>("/notifications"),
  markNotificationRead: (id:string) => request<{id:string;read_at:string}>("/notifications/"+id+"/read",{method:"POST"}),
  markAllNotificationsRead: () => request<{updated:number}>("/notifications/read-all",{method:"POST"}),
  updateNotificationPreferences: (payload:NotificationPreferences) => request<NotificationPreferences>("/notifications/preferences",{method:"PUT",body:JSON.stringify(payload)}),
  downloadWeeklyDigestFormat: async (businessId:string,format:"csv"|"xlsx"|"pdf") => {
    const response = await fetch(API_BASE+"/exports/businesses/"+businessId+"/weekly."+format, { credentials:"include" });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail ?? "Не удалось сформировать экспорт");
    }
    return response.blob();
  },
  downloadWeeklyDigest: async (businessId:string) => {
    const response = await fetch(API_BASE+"/exports/businesses/"+businessId+"/weekly.csv", { credentials:"include" });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail ?? "Не удалось сформировать экспорт");
    }
    return response.blob();
  },
  procurementStatus: () => request<{source:string;access_status:string;connected:boolean;notice_count:number;last_checked_at:string|null;last_success_at:string|null;last_error:string|null;message:string}>(`/procurements/status`),
  searchBusinessLaw: (businessId:string,q:string) => request<BusinessFeedItem[]>(`/legislation/business-search/${businessId}?q=${encodeURIComponent(q)}`),
  searchLegalText: (businessId:string,q:string,filters?:{law?:string;status?:string;article?:string;valid_from?:string;valid_to?:string}) => {
    const params = new URLSearchParams({ q });
    if (filters?.law && filters.law !== "all") params.set("law", filters.law);
    if (filters?.status) params.set("status", filters.status);
    if (filters?.article) params.set("article", filters.article);
    if (filters?.valid_from) params.set("valid_from", filters.valid_from);
    if (filters?.valid_to) params.set("valid_to", filters.valid_to);
    return request<LegalChunkSearchResult[]>("/legislation/business-legal-search/"+businessId+"?"+params.toString());
  },
  businessLegalChanges: (businessId:string) => request<LegalChangeItem[]>(`/legislation/business-changes/${businessId}`),
  adminLegalChanges: (reviewStatus?: "unreviewed"|"confirmed"|"rejected") => request<AdminLegalChangeItem[]>(`/legislation/admin/changes?limit=100${reviewStatus ? "&review_status="+reviewStatus : ""}`),
  verifyLegalChange: (id:string,payload:{decision:"confirmed"|"rejected";review_note:string}) => request<{id:string;is_verified:boolean;verified_at:string|null;verification_note:string|null;review_status:"confirmed"|"rejected";reviewed_at:string|null;review_note:string}>(`/legislation/admin/changes/${id}/verification`,{method:"PATCH",body:JSON.stringify(payload)}),
  syncLegislation: () => request<{results:SourceSyncResult[]}>("/legislation/sync",{method:"POST"}),
};
