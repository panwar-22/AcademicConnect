import { useEffect, useState } from "react";
import { Building2, CheckCircle2, GraduationCap, Lock, Users } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";
import { AuthShell } from "@/components/shared/AuthShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";
import { ApiError, fetchApiHealth } from "@/services/apiClient";
import type { SelfAssignableRole } from "@/types/api";

const registerSchema = z.object({
  full_name: z.string().trim().min(2, "Enter your full name."),
  email: z.string().email("Enter a valid email address."),
  password: z
    .string()
    .superRefine((v, ctx) => {
      if (v.length === 0) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, message: "Password is required." });
        return;
      }
      if (v.length < 8) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, message: "Use at least 8 characters." });
      }
      if (v.length > 128) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, message: "Use at most 128 characters." });
      }
      if (!/[A-Za-z]/.test(v) || !/\d/.test(v)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: "Include at least one letter and one number.",
        });
      }
    }),
  initial_role: z.enum(["EXPERT", "INSTITUTION", "COMMUNITY"]),
  accept_terms: z.boolean().refine((v) => v, "Please accept the Terms of Service."),
  accept_privacy_policy: z
    .boolean()
    .refine((v) => v, "Please accept the Privacy Policy."),
});

type RegisterFormValues = z.infer<typeof registerSchema>;

const ROLE_OPTIONS: {
  value: SelfAssignableRole;
  title: string;
  description: string;
  icon: typeof GraduationCap;
}[] = [
  {
    value: "EXPERT",
    title: "Expert",
    description: "Professor, researcher, trainer, or industry specialist",
    icon: GraduationCap,
  },
  {
    value: "INSTITUTION",
    title: "Institution",
    description: "University, college, polytechnic, or training institute",
    icon: Building2,
  },
  {
    value: "COMMUNITY",
    title: "Community",
    description: "Academic association or professional technical community",
    icon: Users,
  },
];

export function RegisterPage() {
  const { register: registerAccount } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const [passwordErrors, setPasswordErrors] = useState<string[]>([]);
  const [registeredEmail, setRegisteredEmail] = useState<string | null>(null);
  const [registrationDisabled, setRegistrationDisabled] = useState(false);
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [isDevEnv, setIsDevEnv] = useState(false);

  useEffect(() => {
    let active = true;
    fetchApiHealth()
      .then((h) => {
        if (!active || !h) return;
        if (h.registration_enabled === false) {
          setRegistrationDisabled(true);
        }
        if (h.email_enabled === false) {
          setEmailEnabled(false);
        }
        if (h.environment === "development") {
          setIsDevEnv(true);
        }
      })
      .catch(() => {
        // Non-blocking: backend enforces REGISTRATION_DISABLED on submit regardless.
      });
    return () => {
      active = false;
    };
  }, []);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    defaultValues: {
      full_name: "",
      email: "",
      password: "",
      initial_role: "EXPERT",
      accept_terms: false,
      accept_privacy_policy: false,
    },
  });

  const selectedRole = watch("initial_role");

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    setPasswordErrors([]);
    const parsed = registerSchema.safeParse(values);
    if (!parsed.success) {
      const pwIssues: string[] = [];
      for (const issue of parsed.error.issues) {
        const field = issue.path[0] as keyof RegisterFormValues;
        if (field === "password") {
          pwIssues.push(issue.message);
        } else {
          setError(field, { message: issue.message });
        }
      }
      if (pwIssues.length > 0) {
        setPasswordErrors(pwIssues);
      }
      return;
    }

    try {
      const user = await registerAccount(parsed.data);
      setRegisteredEmail(user.email);
    } catch (err) {
      setServerError(
        err instanceof ApiError
          ? err.message
          : "Unable to create account right now.",
      );
    }
  };

  if (registrationDisabled) {
    return (
      <AuthShell
        title="Registration is currently closed"
        subtitle="AcademicConnect is in a restricted pre-launch staging environment."
      >
        <div className="space-y-4">
          <div
            role="status"
            className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
          >
            <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <p>
                Public account registration is currently disabled. If you already
                have an invited or administrator account, please sign in below.
              </p>
              {!emailEnabled && (
                <p className="mt-2 text-xs text-amber-800">
                  Email delivery is also disabled in this staging environment, so
                  automated verification and password-reset emails are not sent.
                </p>
              )}
            </div>
          </div>
          <Link to="/login" className="block">
            <Button className="w-full">Go to Sign in</Button>
          </Link>
        </div>
      </AuthShell>
    );
  }

  if (registeredEmail) {
    if (!emailEnabled) {
      return (
        <AuthShell
          title="Account created"
          subtitle="Your AcademicConnect account has been created."
        >
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
              <div>
                Your account for <strong>{registeredEmail}</strong> was created,
                but email delivery is currently disabled in this environment — no
                verification email was sent.
              </div>
            </div>
            <p className="text-xs text-slate-600">
              You can sign in now, though actions that require a verified email
              (publishing, applying, inviting, uploading documents, and
              submitting claims) remain restricted until email verification is
              configured.
            </p>
            <Link to="/login" className="block">
              <Button className="w-full">Go to Sign in</Button>
            </Link>
          </div>
        </AuthShell>
      );
    }

    return (
      <AuthShell
        title="Verify your email"
        subtitle="Your AcademicConnect account has been created."
      >
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            <div>
              We sent a verification link to <strong>{registeredEmail}</strong>.
              Open it to verify your email address before signing in.
            </div>
          </div>
          <p className="text-xs text-slate-500">
            {isDevEnv
              ? "Check the backend console log for your local development verification link."
              : "Check your inbox and spam folder for the verification link."}
          </p>
          <Link to="/login" className="block">
            <Button className="w-full">Go to Sign in</Button>
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Create your account"
      subtitle="One account supports expert profiles, institutional teams, and communities — you can add more capabilities anytime."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-navy-800 hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-5" noValidate>
        {serverError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {serverError}
          </div>
        )}

        <div className="space-y-2">
          <Label>Start as</Label>
          <div className="grid gap-2.5">
            {ROLE_OPTIONS.map((option) => {
              const Icon = option.icon;
              const isSelected = selectedRole === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  onClick={() =>
                    setValue("initial_role", option.value, {
                      shouldValidate: true,
                    })
                  }
                  className={cn(
                    "flex items-center gap-3 rounded-lg border px-3.5 py-3 text-left transition-colors",
                    isSelected
                      ? "border-navy-800 bg-slate-50 ring-1 ring-navy-800"
                      : "border-slate-200 bg-white hover:bg-slate-50",
                  )}
                >
                  <Icon
                    className={cn(
                      "h-5 w-5 shrink-0",
                      isSelected ? "text-navy-800" : "text-slate-400",
                    )}
                  />
                  <div>
                    <p className="text-sm font-medium text-navy-900">
                      {option.title}
                    </p>
                    <p className="text-xs text-slate-500">
                      {option.description}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="full_name">Full name</Label>
          <Input
            id="full_name"
            placeholder="Dr. Aarav Sharma"
            {...register("full_name")}
          />
          {errors.full_name && (
            <p className="text-xs text-red-600">{errors.full_name.message}</p>
          )}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="email">Email address</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="you@university.edu.in"
            {...register("email")}
          />
          {errors.email && (
            <p className="text-xs text-red-600">{errors.email.message}</p>
          )}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="password">Password</Label>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            placeholder="8–128 characters with letters & numbers"
            aria-invalid={passwordErrors.length > 0}
            aria-describedby={
              passwordErrors.length > 0 ? "password-hint password-errors" : "password-hint"
            }
            {...register("password", {
              onChange: () => {
                if (passwordErrors.length > 0) setPasswordErrors([]);
              },
            })}
          />
          <p id="password-hint" className="text-xs text-slate-500">
            Must be 8–128 characters and include at least one letter and one number.
          </p>
          {passwordErrors.length > 0 && (
            <ul
              id="password-errors"
              role="alert"
              className="list-disc space-y-0.5 pl-4 text-xs text-red-600"
            >
              {passwordErrors.map((msg) => (
                <li key={msg}>{msg}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="space-y-2.5 pt-1">
          <label className="flex items-start gap-2.5 text-xs text-slate-600">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-navy-800"
              {...register("accept_terms")}
            />
            <span>I agree to the AcademicConnect Terms of Service.</span>
          </label>
          {errors.accept_terms && (
            <p className="text-xs text-red-600">{errors.accept_terms.message}</p>
          )}

          <label className="flex items-start gap-2.5 text-xs text-slate-600">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-navy-800"
              {...register("accept_privacy_policy")}
            />
            <span>
              I agree to the Privacy Policy and consent to secure processing of
              my account data.
            </span>
          </label>
          {errors.accept_privacy_policy && (
            <p className="text-xs text-red-600">
              {errors.accept_privacy_policy.message}
            </p>
          )}
        </div>

        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? "Creating account…" : "Create account"}
        </Button>
      </form>
    </AuthShell>
  );
}
