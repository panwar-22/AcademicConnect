import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";
import { AuthShell } from "@/components/shared/AuthShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/apiClient";
import { authApi } from "@/services/authApi";

const schema = z.object({
  email: z.string().email("Enter a valid email address."),
});

export function ForgotPasswordPage() {
  const [doneMessage, setDoneMessage] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<{ email: string }>({ defaultValues: { email: "" } });

  const onSubmit = async (values: { email: string }) => {
    setServerError(null);
    const parsed = schema.safeParse(values);
    if (!parsed.success) {
      setError("email", { message: parsed.error.issues[0].message });
      return;
    }
    try {
      const res = await authApi.forgotPassword(parsed.data.email);
      setDoneMessage(res.message);
    } catch (err) {
      setServerError(
        err instanceof ApiError ? err.message : "Unable to send reset email.",
      );
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your email address and we'll send a one-time reset link."
      footer={
        <Link to="/login" className="font-medium text-navy-800 hover:underline">
          Back to Sign in
        </Link>
      }
    >
      {doneMessage ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            <span>{doneMessage}</span>
          </div>
          <p className="text-xs text-slate-500">
            In local development, check the backend uvicorn console log for the
            reset link.
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          {serverError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {serverError}
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="email">Email address</Label>
            <Input
              id="email"
              type="email"
              placeholder="you@university.edu.in"
              {...register("email")}
            />
            {errors.email && (
              <p className="text-xs text-red-600">{errors.email.message}</p>
            )}
          </div>
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Sending link…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
