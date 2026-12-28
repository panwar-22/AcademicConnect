import { apiRequest } from "@/services/apiClient";
import type { DocumentItem, Requirement, SkillStatus, SkillSuggestion, VerificationClaim } from "@/types/api";

export interface AdminMetrics {
  total_users: number;
  total_institutions: number;
  total_communities: number;
  total_experts: number;
  pending_verifications: number;
  published_requirements: number;
  active_applications: number;
  open_reports: number;
}

export interface AdminUserItem {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_email_verified: boolean;
  suspended_at: string | null;
  suspension_reason: string | null;
  roles: string[];
  created_at: string;
}

export interface AdminReportItem {
  id: string;
  reporter_user_id: string;
  target_type: string;
  target_id: string;
  reason: string;
  details: string | null;
  status: string;
  resolution_note: string | null;
  created_at: string;
}

export interface AdminAuditLogItem {
  id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string | null;
  metadata_json: Record<string, unknown> | null;
  request_id: string | null;
  created_at: string;
}

export interface AdminJobsSummary {
  email_outbox: {
    PENDING: number;
    FAILED: number;
    DEAD_LETTER: number;
    SENT: number;
  };
  pending_orphan_deletes: number;
}

export const adminApi = {
  dashboard: () => apiRequest<AdminMetrics>("/admin/dashboard", { auth: true }),
  jobsSummary: () => apiRequest<AdminJobsSummary>("/admin/jobs/summary", { auth: true }),
  users: () => apiRequest<AdminUserItem[]>("/admin/users", { auth: true }),
  updateUserStatus: (userId: string, action: "SUSPEND" | "ACTIVATE", reason?: string) =>
    apiRequest<AdminUserItem>(`/admin/users/${userId}/status`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ action, reason }),
    }),
  verifications: () => apiRequest<VerificationClaim[]>("/admin/verifications", { auth: true }),
  claimDocuments: (claimId: string) =>
    apiRequest<DocumentItem[]>(`/admin/verifications/${claimId}/documents`, { auth: true }),
  decideVerification: (
    claimId: string,
    status: "UNDER_REVIEW" | "VERIFIED" | "REJECTED",
    review_note?: string,
  ) =>
    apiRequest<VerificationClaim>(`/admin/verifications/${claimId}`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status, review_note }),
    }),
  requirements: () => apiRequest<Requirement[]>("/admin/requirements", { auth: true }),
  moderateRequirement: (reqId: string, action: "PAUSE" | "CLOSE", note?: string) =>
    apiRequest<Requirement>(`/admin/requirements/${reqId}/moderate`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ action, note }),
    }),
  reports: () => apiRequest<AdminReportItem[]>("/admin/reports", { auth: true }),
  updateReport: (reportId: string, status: "REVIEWING" | "RESOLVED" | "DISMISSED", resolution_note?: string) =>
    apiRequest<AdminReportItem>(`/admin/reports/${reportId}`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status, resolution_note }),
    }),
  auditLogs: () => apiRequest<AdminAuditLogItem[]>("/admin/audit-logs", { auth: true }),
  skills: (status?: SkillStatus) => {
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    return apiRequest<SkillSuggestion[]>(`/admin/skills${qs}`, { auth: true });
  },
  reviewSkill: (
    skillId: string,
    payload: { status: "APPROVED" | "REJECTED"; category_id?: string | null; review_note?: string },
  ) =>
    apiRequest<SkillSuggestion>(`/admin/skills/${skillId}`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify(payload),
    }),
};
