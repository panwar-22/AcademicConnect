import { apiRequest } from "@/services/apiClient";
import type {
  ApplicationItem,
  ApplicationStatus,
  ConnectionItem,
  ConnectionStatus,
  InvitationItem,
  InvitationStatus,
  MessageResponse,
  NotificationItem,
  NotificationListResponse,
} from "@/types/api";

export const collaborationApi = {
  apply: (
    requirementId: string,
    input: { proposal: string; proposed_fee: number | null; availability_confirmed: boolean },
  ) =>
    apiRequest<ApplicationItem>(`/requirements/${requirementId}/applications`, {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
  myApplications: () => apiRequest<ApplicationItem[]>("/experts/me/applications", { auth: true }),
  requirementApplications: (requirementId: string) =>
    apiRequest<ApplicationItem[]>(`/requirements/${requirementId}/applications`, { auth: true }),
  updateApplicationStatus: (applicationId: string, status: ApplicationStatus) =>
    apiRequest<ApplicationItem>(`/applications/${applicationId}/status`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status }),
    }),

  sendInvitation: (input: {
    organization_id: string;
    expert_profile_id: string;
    requirement_id?: string | null;
    message: string;
    proposed_budget?: number | null;
    proposed_start_date?: string | null;
    proposed_end_date?: string | null;
  }) =>
    apiRequest<InvitationItem>("/invitations", {
      method: "POST",
      auth: true,
      body: JSON.stringify(input),
    }),
  myInvitations: () => apiRequest<InvitationItem[]>("/experts/me/invitations", { auth: true }),
  orgInvitations: (orgId: string) =>
    apiRequest<InvitationItem[]>(`/organizations/${orgId}/invitations`, { auth: true }),
  respondInvitation: (invitationId: string, status: InvitationStatus) =>
    apiRequest<InvitationItem>(`/invitations/${invitationId}/respond`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status }),
    }),

  requestConnection: (recipient_user_id: string, note?: string) =>
    apiRequest<ConnectionItem>("/connections", {
      method: "POST",
      auth: true,
      body: JSON.stringify({ recipient_user_id, note }),
    }),
  connections: () => apiRequest<ConnectionItem[]>("/connections", { auth: true }),
  respondConnection: (connectionId: string, status: ConnectionStatus) =>
    apiRequest<ConnectionItem>(`/connections/${connectionId}`, {
      method: "PATCH",
      auth: true,
      body: JSON.stringify({ status }),
    }),

  notifications: () => apiRequest<NotificationListResponse>("/notifications", { auth: true }),
  markRead: (id: string) =>
    apiRequest<NotificationItem>(`/notifications/${id}/read`, { method: "PATCH", auth: true }),
  markAllRead: () =>
    apiRequest<MessageResponse>("/notifications/read-all", { method: "PATCH", auth: true }),
};
