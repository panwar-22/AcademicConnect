import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Mail } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest, setAccessToken } from "@/services/apiClient";
import { authApi } from "@/services/authApi";
import type { MessageResponse } from "@/types/api";

export function SettingsPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [resendMsg, setResendMsg] = useState<string | null>(null);
  const [resendErr, setResendErr] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [delError, setDelError] = useState<string | null>(null);

  const resendMutation = useMutation({
    mutationFn: () => authApi.resendVerification(user!.email),
    onSuccess: (res) => {
      setResendErr(null);
      setResendMsg(res.message);
    },
    onError: (err) => {
      setResendMsg(null);
      setResendErr(err instanceof ApiError ? err.message : "Could not resend verification link.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () =>
      apiRequest<MessageResponse>("/auth/me/deletion-request", {
        method: "POST",
        auth: true,
        body: JSON.stringify({
          current_password: password,
          confirm_deletion: confirm,
        }),
      }),
    onSuccess: async () => {
      setAccessToken(null);
      await logout().catch(() => undefined);
      navigate("/", { replace: true });
    },
    onError: (err) => {
      setDelError(err instanceof ApiError ? err.message : "Could not process deletion request.");
    },
  });

  if (!user) return null;

  return (
    <DashboardLayout
      title="Account Settings"
      subtitle="Manage email verification, privacy preferences, and account deletion."
    >
      <div className="space-y-6 max-w-2xl">
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-navy-900">Email Verification</h2>
              <p className="mt-0.5 text-sm text-slate-600">{user.email}</p>
            </div>
            <VerificationBadge status={user.is_email_verified ? "VERIFIED" : "PENDING"} />
          </div>
          {!user.is_email_verified && (
            <div className="mt-4">
              <Button
                variant="outline"
                size="sm"
                disabled={resendMutation.isPending}
                onClick={() => resendMutation.mutate()}
              >
                <Mail className="h-4 w-4" />
                Resend verification link
              </Button>
              {resendMsg && (
                <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {resendMsg}
                </p>
              )}
              {resendErr && (
                <p role="alert" className="mt-2 text-xs text-red-700">
                  {resendErr}
                </p>
              )}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-red-200 bg-white p-6">
          <div className="flex items-center gap-2 text-red-700">
            <AlertTriangle className="h-5 w-5" />
            <h2 className="text-base font-semibold">Request Account Deletion</h2>
          </div>
          <p className="mt-2 text-sm text-slate-600">
            Deactivates your account immediately, revokes all active sessions,
            and queues your personal data for anonymization according to our
            retention policy.
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setDelError(null);
              deleteMutation.mutate();
            }}
            className="mt-4 space-y-4"
          >
            {delError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                {delError}
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="delPass">Confirm with current password</Label>
              <PasswordInput
                id="delPass"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <label className="flex items-start gap-2.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={confirm}
                onChange={(e) => setConfirm(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-red-600"
              />
              <span>
                I understand this immediately signs me out and deactivates my
                AcademicConnect account.
              </span>
            </label>
            <Button
              type="submit"
              variant="outline"
              disabled={!confirm || !password || deleteMutation.isPending}
              className="border-red-300 text-red-700 hover:bg-red-50"
            >
              {deleteMutation.isPending ? "Processing…" : "Deactivate & Request Deletion"}
            </Button>
          </form>
        </section>
      </div>
    </DashboardLayout>
  );
}
