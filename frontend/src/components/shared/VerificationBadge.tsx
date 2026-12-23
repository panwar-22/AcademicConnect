import { CheckCircle2, Clock, ShieldAlert, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

interface VerificationBadgeProps {
  label?: string;
  status: "UNVERIFIED" | "PENDING" | "UNDER_REVIEW" | "VERIFIED" | "REJECTED";
  className?: string;
}

export function VerificationBadge({
  label,
  status,
  className,
}: VerificationBadgeProps) {
  const styles = {
    VERIFIED: "bg-emerald-50 text-emerald-700 border-emerald-200",
    PENDING: "bg-amber-50 text-amber-700 border-amber-200",
    UNDER_REVIEW: "bg-blue-50 text-blue-700 border-blue-200",
    REJECTED: "bg-red-50 text-red-700 border-red-200",
    UNVERIFIED: "bg-slate-100 text-slate-600 border-slate-200",
  }[status];

  const Icon =
    status === "VERIFIED"
      ? CheckCircle2
      : status === "REJECTED"
        ? XCircle
        : status === "PENDING" || status === "UNDER_REVIEW"
          ? Clock
          : ShieldAlert;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        styles,
        className,
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      {label ? `${label}: ${status}` : status}
    </span>
  );
}
