import { apiRequest } from "@/services/apiClient";
import type {
  AuthTokenResponse,
  MessageResponse,
  SelfAssignableRole,
  UserMe,
} from "@/types/api";

export interface RegisterInput {
  full_name: string;
  email: string;
  password: string;
  initial_role: SelfAssignableRole;
  accept_terms: boolean;
  accept_privacy_policy: boolean;
}

export interface LoginInput {
  email: string;
  password: string;
}

export const authApi = {
  register: (input: RegisterInput) =>
    apiRequest<UserMe>("/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  login: (input: LoginInput) =>
    apiRequest<AuthTokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  refresh: () =>
    apiRequest<AuthTokenResponse>("/auth/refresh", {
      method: "POST",
      includeCsrf: true,
    }),

  logout: () =>
    apiRequest<MessageResponse>("/auth/logout", {
      method: "POST",
      includeCsrf: true,
    }),

  verifyEmail: (token: string) =>
    apiRequest<MessageResponse>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  resendVerification: (email: string) =>
    apiRequest<MessageResponse>("/auth/resend-verification", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  forgotPassword: (email: string) =>
    apiRequest<MessageResponse>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resetPassword: (token: string, new_password: string) =>
    apiRequest<MessageResponse>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),

  me: () => apiRequest<UserMe>("/auth/me", { auth: true }),

  activateCapability: (role: SelfAssignableRole) =>
    apiRequest<UserMe>("/auth/me/capabilities", {
      method: "POST",
      auth: true,
      body: JSON.stringify({ role }),
    }),
};
