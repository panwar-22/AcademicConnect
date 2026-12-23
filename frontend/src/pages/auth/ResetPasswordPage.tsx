import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { AuthShell } from "@/components/shared/AuthShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/apiClient";
import { authApi } from "@/services/authApi";

const schema = z.object({
  new_password: z
    .string()
    .min(8, "Use at least 8 characters.")
    .refine(
      (v) => /[A-Za-z]/.test(v) && /\d/.test(v),
      "Include at least one letter and one number.",
    ),
});

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [doneMessage, setDoneMessage] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(
    token ? null : "Missing password reset token.",
  );

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<{ new_password: string }>({ defaultValues: { new_password: "" } });

  const onSubmit = async (values: { new_password: string }) => {
    if (!token) return;
    setServerError(null);
    const parsed = schema.safeParse(values);
    if (!parsed.success) {
      setError("new_password", { message: parsed.error.issues[0].message });
      return;
    }
    try {
      const res = await authApi.resetPassword(token, parsed.data.new_password);
      setDoneMessage(res.message);
    } catch (err) {
      setServerError(
        err instanceof ApiError
          ? err.message
          : "Reset link is invalid or has expired.",
      );
    }
  };

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="All existing sessions will be signed out after reset."
    >
      {doneMessage ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            <span>{doneMessage}</span>
          </div>
          <Link to="/login" className="block">
            <Button className="w-full">Go to Sign in</Button>
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          {serverError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {serverError}
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="new_password">New password</Label>
            <Input
              id="new_password"
              type="password"
              autoComplete="new-password"
              placeholder="At least 8 characters with letters & numbers"
              {...register("new_password")}
            />
            {errors.new_password && (
              <p className="text-xs text-red-600">
                {errors.new_password.message}
              </p>
            )}
          </div>
          <Button
            type="submit"
            className="w-full"
            disabled={isSubmitting || !token}
          >
            {isSubmitting ? "Resetting…" : "Reset password"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
