import { API_BASE_URL, ApiError, apiRequest, getAccessToken } from "@/services/apiClient";
import type {
  AvailabilityStatus,
  Category,
  DocumentItem,
  DocumentPurpose,
  ExpertProfilePrivate,
  ExpertProfilePublic,
  ExpertService,
  FeeType,
  MessageResponse,
  OrgKind,
  OrgMemberRole,
  OrganizationMember,
  OrganizationPrivate,
  OrganizationPublic,
  PaginatedResponse,
  Requirement,
  RequirementStatus,
  ServiceStatus,
  Skill,
  SkillSuggestion,
  VerificationClaim,
  WorkMode,
} from "@/types/api";

export interface ExpertUpsertInput {
  headline: string;
  bio: string | null;
  qualification: string;
  current_organization: string | null;
  years_experience: number;
  areas_of_expertise: string[];
  city: string;
  state: string;
  pin_code: string | null;
  work_mode: WorkMode;
  expected_fee: number | null;
  fee_type: FeeType;
  availability_status: AvailabilityStatus;
  linkedin_url: string | null;
  portfolio_urls: string[];
  is_public: boolean;
}

export interface OrganizationCreateInput {
  org_kind: OrgKind;
  org_type: string;
  name: string;
  description: string | null;
  website: string | null;
  official_email: string | null;
  phone: string | null;
  address: string | null;
  city: string;
  state: string;
  pin_code: string | null;
  contact_person_name: string | null;
  contact_designation: string | null;
  is_public: boolean;
}

export const taxonomyApi = {
  categories: () => apiRequest<Category[]>("/categories"),
  skills: (q?: string) => {
    const params = new URLSearchParams();
    if (q && q.trim()) params.set("q", q.trim());
    const qs = params.toString();
    return apiRequest<Skill[]>(qs ? `/skills?${qs}` : "/skills");
  },
  suggestSkill: (name: string, category_id?: string | null) =>
    apiRequest<SkillSuggestion>("/skills/suggestions", {
      method: "POST",
      auth: true,
      body: JSON.stringify({ name, category_id: category_id ?? null }),
    }),
  mySuggestions: () => apiRequest<SkillSuggestion[]>("/skills/my-suggestions", { auth: true }),
};

export const expertsApi = {
  me: () => apiRequest<ExpertProfilePrivate>("/experts/me", { auth: true }),
  upsert: (input: ExpertUpsertInput) =>
    apiRequest<ExpertProfilePrivate>("/experts/me", {
      method: "PUT",
      auth: true,
      body: JSON.stringify(input),
    }),
  updateSkills: (skill_ids: string[]) =>
    apiRequest<ExpertProfilePrivate>("/experts/me/skills", {
      method: "PUT",
      auth: true,
      body: JSON.stringify({ skill_ids }),
    }),
  publicProfile: (identifier: string) =>
    apiRequest<ExpertProfilePublic>(`/experts/${encodeURIComponent(identifier)}`),
};

export const organizationsApi = {
  mine: () => apiRequest<OrganizationPrivate[]>("/organizations/me", { auth: true }),
  create: (input: OrganizationCreateInput) =>
    apiRequest<OrganizationPrivate>("/organizations", {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
  update: (orgId: string, input: Partial<OrganizationCreateInput>) =>
    apiRequest<OrganizationPrivate>(`/organizations/${orgId}`, {
      method: "PUT",
      auth: true,
      body: JSON.stringify(input),
    }),
  members: (orgId: string) =>
    apiRequest<OrganizationMember[]>(`/organizations/${orgId}/members`, { auth: true }),
  addMember: (orgId: string, email: string, member_role: OrgMemberRole) =>
    apiRequest<OrganizationMember>(`/organizations/${orgId}/members`, {
      method: "POST",
      auth: true,
      body: JSON.stringify({ email, member_role }),
    }),
  updateMember: (orgId: string, memberId: string, member_role: OrgMemberRole) =>
    apiRequest<OrganizationMember>(`/organizations/${orgId}/members/${memberId}`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ member_role }),
    }),
  removeMember: (orgId: string, memberId: string) =>
    apiRequest<MessageResponse>(`/organizations/${orgId}/members/${memberId}`, {
      method: "DELETE",
      auth: true,
    }),
  publicProfile: (identifier: string) =>
    apiRequest<OrganizationPublic>(`/organizations/${encodeURIComponent(identifier)}`),
};

export const documentsApi = {
  mine: () => apiRequest<DocumentItem[]>("/documents/me", { auth: true }),
  upload: async (params: {
    file: File;
    purpose: DocumentPurpose;
    expertProfileId?: string;
    organizationId?: string;
  }): Promise<DocumentItem> => {
    const form = new FormData();
    form.append("file", params.file);
    form.append("purpose", params.purpose);
    if (params.expertProfileId) form.append("expert_profile_id", params.expertProfileId);
    if (params.organizationId) form.append("organization_id", params.organizationId);

    const token = getAccessToken();
    const response = await fetch(`${API_BASE_URL}/documents`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      credentials: "include",
      body: form,
    });
    if (!response.ok) {
      let message = `Upload failed (${response.status})`;
      try {
        const body = (await response.json()) as { error?: { message?: string } };
        if (body.error?.message) message = body.error.message;
      } catch {
        // Ignore parse error.
      }
      throw new ApiError(response.status, message);
    }
    return response.json() as Promise<DocumentItem>;
  },
  download: async (doc: DocumentItem): Promise<void> => {
    const token = getAccessToken();
    const response = await fetch(`${API_BASE_URL}/documents/${doc.id}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      credentials: "include",
    });
    if (!response.ok) {
      throw new ApiError(response.status, "Unable to download document.");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = doc.original_filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
  openDownload: async (doc: DocumentItem): Promise<void> => {
    const info = await apiRequest<{
      mode: "signed_url" | "proxy_stream";
      url: string;
    }>(`/documents/${doc.id}/download-url`, { auth: true });
    if (info.mode === "signed_url") {
      if (!info.url || !/^https?:\/\//i.test(info.url)) {
        throw new Error("Invalid download link received.");
      }
      window.open(info.url, "_blank", "noopener,noreferrer");
      return;
    }
    await documentsApi.download(doc);
  },
  remove: (id: string) =>
    apiRequest<MessageResponse>(`/documents/${id}`, { method: "DELETE", auth: true }),
};

export const verificationsApi = {
  mine: () => apiRequest<VerificationClaim[]>("/verifications/me", { auth: true }),
  submit: (input: {
    claim_type: "IDENTITY" | "QUALIFICATION" | "AFFILIATION" | "INSTITUTION" | "COMMUNITY";
    expert_profile_id?: string;
    organization_id?: string;
    document_ids: string[];
    evidence_note?: string;
  }) =>
    apiRequest<VerificationClaim>("/verifications/claims", {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
};

export interface ServiceCreateInput {
  category_id: string;
  title: string;
  description: string;
  duration_text: string | null;
  expected_fee: number | null;
  fee_type: FeeType;
  city: string | null;
  state: string | null;
  work_mode: WorkMode;
  availability_note: string | null;
  skill_ids: string[];
  status: ServiceStatus;
}

export interface RequirementCreateInput {
  organization_id: string;
  category_id: string;
  title: string;
  subject: string;
  description: string;
  qualification_required: string | null;
  min_experience_years: number;
  budget_min: number | null;
  budget_max: number | null;
  fee_type: FeeType;
  city: string;
  state: string;
  work_mode: WorkMode;
  start_date: string | null;
  end_date: string | null;
  application_deadline: string | null;
  positions_count: number;
  skill_ids: string[];
  status: RequirementStatus;
}

export const servicesApi = {
  mine: () => apiRequest<ExpertService[]>("/experts/me/services", { auth: true }),
  create: (input: ServiceCreateInput) =>
    apiRequest<ExpertService>("/experts/me/services", {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
  setStatus: (id: string, status: ServiceStatus) =>
    apiRequest<ExpertService>(`/experts/me/services/${id}/status`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status }),
    }),
  remove: (id: string) =>
    apiRequest<MessageResponse>(`/experts/me/services/${id}`, {
      method: "DELETE",
      auth: true,
    }),
};

export const requirementsApi = {
  mine: () => apiRequest<Requirement[]>("/requirements/me", { auth: true }),
  detail: (id: string) => apiRequest<Requirement>(`/requirements/${id}`),
  create: (input: RequirementCreateInput) =>
    apiRequest<Requirement>("/requirements", {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
  setStatus: (id: string, status: RequirementStatus) =>
    apiRequest<Requirement>(`/requirements/${id}/status`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status }),
    }),
  remove: (id: string) =>
    apiRequest<MessageResponse>(`/requirements/${id}`, {
      method: "DELETE",
      auth: true,
    }),
};

function toQueryString(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      sp.set(k, String(v).trim());
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export const discoveryApi = {
  experts: (params: Record<string, string | number | undefined | null>) =>
    apiRequest<PaginatedResponse<ExpertProfilePublic>>(`/experts${toQueryString(params)}`),
  requirements: (params: Record<string, string | number | undefined | null>) =>
    apiRequest<PaginatedResponse<Requirement>>(`/requirements${toQueryString(params)}`),
};
