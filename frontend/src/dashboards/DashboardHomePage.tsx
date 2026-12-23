import { useState } from "react";
import {
  Building2,
  FileCheck2,
  Plus,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/apiClient";
import type { SelfAssignableRole } from "@/types/api";

const ALL_SELF_ROLES: { role: SelfAssignableRole; label: string }[] = [
  { role: "EXPERT", label: "Expert" },
  { role: "INSTITUTION", label: "Institution" },
  { role: "COMMUNITY", label: "Community" },
];

export function DashboardHomePage() {
  const { user, activateCapability } = useAuth();
  const [busyRole, setBusyRole] = useState<SelfAssignableRole | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!user) return null;

  const missingRoles = ALL_SELF_ROLES.filter(
    (item) => !user.roles.includes(item.role),
  );

  const handleActivate = async (role: SelfAssignableRole) => {
    setError(null);
    setBusyRole(role);
    try {
      await activateCapability(role);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to activate capability.",
      );
    } finally {
      setBusyRole(null);
    }
  };

  return (
    <DashboardLayout
      title={`Welcome, ${user.full_name}`}
      subtitle="Manage your expert profile, organizations, private credentials, and verification claims."
    >
      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <Link
          to="/dashboard/expert"
          className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-navy-700"
        >
          <UserRound className="h-5 w-5 text-emerald-600" />
          <h2 className="mt-3 text-sm font-semibold text-navy-900">
            Expert Profile
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Bio, qualifications, skills, fee expectations, and public preview.
          </p>
        </Link>
        <Link
          to="/dashboard/organizations"
          className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-navy-700"
        >
          <Building2 className="h-5 w-5 text-navy-800" />
          <h2 className="mt-3 text-sm font-semibold text-navy-900">
            Organizations
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Create institution or community profiles and manage members.
          </p>
        </Link>
        <Link
          to="/dashboard/verifications"
          className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-navy-700"
        >
          <FileCheck2 className="h-5 w-5 text-navy-800" />
          <h2 className="mt-3 text-sm font-semibold text-navy-900">
            Documents &amp; Claims
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Upload private CVs/certificates and submit verification claims.
          </p>
        </Link>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">
              Account Verification Claims
            </h2>
          </div>
          <p className="mt-1.5 text-xs text-slate-500">
            Each claim is tracked independently. Uploading documents alone never
            marks a claim as verified.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {user.verification_claims.map((claim) => (
              <VerificationBadge
                key={claim.claim_type}
                label={claim.claim_type}
                status={claim.status}
              />
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-navy-900">
            Active Capabilities
          </h2>
          <p className="mt-1.5 text-xs text-slate-500">
            Use one account as an independent expert, an institution
            representative, or a community organizer.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {user.roles.map((role) => (
              <span
                key={role}
                className="rounded-full bg-navy-800 px-3 py-1 text-xs font-medium text-white"
              >
                {role}
              </span>
            ))}
          </div>

          {missingRoles.length > 0 && (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <p className="mb-2.5 text-xs font-medium text-slate-600">
                Add another capability to this account:
              </p>
              <div className="flex flex-wrap gap-2">
                {missingRoles.map((item) => (
                  <Button
                    key={item.role}
                    variant="outline"
                    size="sm"
                    disabled={busyRole === item.role}
                    onClick={() => handleActivate(item.role)}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {busyRole === item.role
                      ? `Adding ${item.label}…`
                      : `Activate ${item.label}`}
                  </Button>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </DashboardLayout>
  );
}
