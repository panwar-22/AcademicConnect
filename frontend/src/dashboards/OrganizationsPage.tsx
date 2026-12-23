import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CheckCircle2, ExternalLink, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/apiClient";
import { organizationsApi } from "@/services/marketplaceApi";
import type { OrgKind } from "@/types/api";

export function OrganizationsPage() {
  const queryClient = useQueryClient();
  const { refreshUser } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const orgsQuery = useQuery({
    queryKey: ["organizations", "me"],
    queryFn: organizationsApi.mine,
  });

  const [orgKind, setOrgKind] = useState<OrgKind>("INSTITUTION");
  const [orgType, setOrgType] = useState("University");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [officialEmail, setOfficialEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [description, setDescription] = useState("");

  const createMutation = useMutation({
    mutationFn: () =>
      organizationsApi.create({
        org_kind: orgKind,
        org_type: orgType,
        name,
        description: description.trim() || null,
        website: website.trim() || null,
        official_email: officialEmail.trim() || null,
        phone: null,
        address: null,
        city,
        state: stateName,
        pin_code: null,
        contact_person_name: null,
        contact_designation: null,
        is_public: true,
      }),
    onSuccess: async () => {
      setError(null);
      setMessage("Organization created. Upload registration documents to submit verification.");
      setName("");
      setCity("");
      setStateName("");
      setOfficialEmail("");
      setWebsite("");
      setDescription("");
      await queryClient.invalidateQueries({ queryKey: ["organizations", "me"] });
      await refreshUser();
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : "Unable to create organization.");
    },
  });

  return (
    <DashboardLayout
      title="Organizations"
      subtitle="Manage institutions (universities, colleges, institutes) and communities. Public requirements require verified INSTITUTION status."
    >
      <div className="space-y-6">
        <section className="space-y-3">
          {(orgsQuery.data ?? []).map((org) => (
            <div
              key={org.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <div className="flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-navy-800" />
                  <h2 className="text-base font-semibold text-navy-900">
                    {org.name}
                  </h2>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                    {org.org_kind}
                  </span>
                  {org.my_member_role && (
                    <span className="rounded bg-navy-800 px-2 py-0.5 text-xs font-medium text-white">
                      {org.my_member_role}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  {org.org_type} · {org.city}, {org.state}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {org.verification_claims.length === 0 ? (
                    <VerificationBadge label={org.org_kind} status="UNVERIFIED" />
                  ) : (
                    org.verification_claims.map((c) => (
                      <VerificationBadge
                        key={c.claim_type}
                        label={c.claim_type}
                        status={c.status}
                      />
                    ))
                  )}
                </div>
              </div>
              <Link
                to={`/organizations/${org.id}`}
                className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
              >
                Public preview
                <ExternalLink className="h-4 w-4" />
              </Link>
            </div>
          ))}
        </section>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6"
        >
          <div className="flex items-center gap-2">
            <Plus className="h-5 w-5 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">
              Create Organization Profile
            </h2>
          </div>

          {message && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              {message}
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="orgKind">Kind</Label>
              <select
                id="orgKind"
                value={orgKind}
                onChange={(e) => setOrgKind(e.target.value as OrgKind)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="INSTITUTION">Institution</option>
                <option value="COMMUNITY">Community / Association</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="orgType">Organization type *</Label>
              <Input
                id="orgType"
                required
                placeholder="University / Engineering College / Association"
                value={orgType}
                onChange={(e) => setOrgType(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="orgName">Official name *</Label>
              <Input
                id="orgName"
                required
                placeholder="Bhopal Institute of Technology"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="orgCity">City *</Label>
              <Input
                id="orgCity"
                required
                placeholder="Bhopal"
                value={city}
                onChange={(e) => setCity(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="orgState">State *</Label>
              <Input
                id="orgState"
                required
                placeholder="Madhya Pradesh"
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="orgEmail">Official email (private)</Label>
              <Input
                id="orgEmail"
                type="email"
                placeholder="dean@university.edu.in"
                value={officialEmail}
                onChange={(e) => setOfficialEmail(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="orgWebsite">Website</Label>
              <Input
                id="orgWebsite"
                type="url"
                placeholder="https://university.edu.in"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="orgDesc">Description</Label>
              <textarea
                id="orgDesc"
                rows={3}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>

          <Button type="submit" disabled={createMutation.isPending}>
            {createMutation.isPending ? "Creating…" : "Create organization"}
          </Button>
        </form>
      </div>
    </DashboardLayout>
  );
}
