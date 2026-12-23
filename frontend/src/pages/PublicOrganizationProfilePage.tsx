import { useQuery } from "@tanstack/react-query";
import { Building2, Globe, GraduationCap, Lock, MapPin } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { organizationsApi } from "@/services/marketplaceApi";

export function PublicOrganizationProfilePage() {
  const { identifier = "" } = useParams();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["organization", "public", identifier],
    queryFn: () => organizationsApi.publicProfile(identifier),
    enabled: Boolean(identifier),
  });

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy-800 text-white">
              <GraduationCap className="h-5 w-5" />
            </div>
            <span className="text-lg font-semibold text-navy-900">
              AcademicConnect
            </span>
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-10">
        {isLoading && <p className="text-sm text-slate-600">Loading organization…</p>}
        {isError && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
            Organization not found or currently private.
          </div>
        )}
        {data && (
          <section className="rounded-xl border border-slate-200 bg-white p-8">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Building2 className="h-4 w-4 text-navy-800" />
              {data.org_kind} · {data.org_type}
            </div>
            <h1 className="mt-2 text-3xl font-bold text-navy-900">{data.name}</h1>

            <div className="mt-3 flex flex-wrap gap-4 text-sm text-slate-600">
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4" />
                {data.city}, {data.state}
              </span>
              {data.website && (
                <a
                  href={data.website}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-navy-800 hover:underline"
                >
                  <Globe className="h-4 w-4" />
                  Website
                </a>
              )}
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {data.verification_claims.length === 0 ? (
                <VerificationBadge label={data.org_kind} status="UNVERIFIED" />
              ) : (
                data.verification_claims.map((c) => (
                  <VerificationBadge
                    key={c.claim_type}
                    label={c.claim_type}
                    status={c.status}
                  />
                ))
              )}
            </div>

            {data.description && (
              <p className="mt-6 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {data.description}
              </p>
            )}

            <div className="mt-6 flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
              <Lock className="h-4 w-4 shrink-0 text-slate-500" />
              Official contact email, phone, street address, and contact person
              details remain private until consent or accepted collaboration.
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
