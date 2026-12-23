import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { AuthShell } from "@/components/shared/AuthShell";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/apiClient";
import { authApi } from "@/services/authApi";

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [status, setStatus] = useState<"loading" | "success" | "error">(
    token ? "loading" : "error",
  );
  const [message, setMessage] = useState(
    token ? "Verifying your email address…" : "Missing verification token.",
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    authApi
      .verifyEmail(token)
      .then((res) => {
        if (!active) return;
        setStatus("success");
        setMessage(res.message);
      })
      .catch((err) => {
        if (!active) return;
        setStatus("error");
        setMessage(
          err instanceof ApiError
            ? err.message
            : "Verification link is invalid or has expired.",
        );
      });
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <AuthShell
      title="Email verification"
      subtitle="Confirming ownership of your email address."
    >
      <div className="space-y-4">
        {status === "loading" && (
          <div className="flex items-center gap-3 text-sm text-slate-600">
            <Loader2 className="h-5 w-5 animate-spin text-navy-800" />
            <span>{message}</span>
          </div>
        )}
        {status === "success" && (
          <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            <span>{message}</span>
          </div>
        )}
        {status === "error" && (
          <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
            <span>{message}</span>
          </div>
        )}

        <Link to="/login" className="block">
          <Button className="w-full">Continue to Sign in</Button>
        </Link>
      </div>
    </AuthShell>
  );
}
