import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CheckCircle2, ExternalLink, Plus, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/apiClient";
import { organizationsApi } from "@/services/marketplaceApi";
import type { OrgKind, OrgMemberRole } from "@/types/api";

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
  const [manageOrgId, setManageOrgId] = useState<string | null>(null);
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<OrgMemberRole>("MEMBER");
  const [memberMsg, setMemberMsg] = useState<string | null>(null);
  const [memberErr, setMemberErr] = useState<string | null>(null);

  const membersQuery = useQuery({
    queryKey: ["organizations", manageOrgId, "members"],
    queryFn: () => organizationsApi.members(manageOrgId!),
    enabled: Boolean(manageOrgId),
  });

  const addMemberMutation = useMutation({
    mutationFn: () => organizationsApi.addMember(manageOrgId!, memberEmail.trim(), memberRole),
    onSuccess: async () => {
      setMemberErr(null);
      setMemberMsg("Member added to organization.");
      setMemberEmail("");
      await queryClient.invalidateQueries({ queryKey: ["organizations", manageOrgId, "members"] });
    },
    onError: (err) => {
      setMemberMsg(null);
      setMemberErr(err instanceof ApiError ? err.message : "Could not add member.");
    },
  });

  const updateMemberMutation = useMutation({
    mutationFn: ({ orgId, memberId, role }: { orgId: string; memberId: string; role: OrgMemberRole }) =>
      organizationsApi.updateMember(orgId, memberId, role),
    onSuccess: async () => {
      setMemberErr(null);
      setMemberMsg("Member role updated.");
      await queryClient.invalidateQueries({ queryKey: ["organizations", manageOrgId, "members"] });
      await queryClient.invalidateQueries({ queryKey: ["organizations", "me"] });
    },
    onError: (err) => {
      setMemberMsg(null);
      setMemberErr(err instanceof ApiError ? err.message : "Could not update member role.");
    },
  });

  const removeMemberMutation = useMutation({
    mutationFn: ({ orgId, memberId }: { orgId: string; memberId: string }) =>
      organizationsApi.removeMember(orgId, memberId),
    onSuccess: async () => {
      setMemberErr(null);
      setMemberMsg("Member removed from organization.");
      await queryClient.invalidateQueries({ queryKey: ["organizations", manageOrgId, "members"] });
      await queryClient.invalidateQueries({ queryKey: ["organizations", "me"] });
    },
    onError: (err) => {
      setMemberMsg(null);
      setMemberErr(err instanceof ApiError ? err.message : "Could not remove member.");
    },
  });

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
          {orgsQuery.isLoading && (
            <p className="text-sm text-slate-500">Loading your organizations…</p>
          )}
          {orgsQuery.isError && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              <span>Unable to load your organizations.</span>
              <Button variant="outline" size="sm" onClick={() => void orgsQuery.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {!orgsQuery.isLoading && !orgsQuery.isError && (orgsQuery.data ?? []).length === 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
              You haven&apos;t created or joined any organization yet. Use the form below to get started.
            </div>
          )}
          {(orgsQuery.data ?? []).map((org) => {
            const canManageMembers =
              org.my_member_role === "OWNER" || org.my_member_role === "ADMIN";
            const isExpanded = manageOrgId === org.id;
            return (
              <div
                key={org.id}
                className="rounded-xl border border-slate-200 bg-white p-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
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
                  <div className="flex flex-wrap items-center gap-3">
                    {canManageMembers && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setManageOrgId(isExpanded ? null : org.id);
                          setMemberMsg(null);
                          setMemberErr(null);
                        }}
                      >
                        <Users className="h-3.5 w-3.5" />
                        {isExpanded ? "Hide members" : "Manage members"}
                      </Button>
                    )}
                    <Link
                      to={`/organizations/${org.id}`}
                      className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
                    >
                      Public preview
                      <ExternalLink className="h-4 w-4" />
                    </Link>
                  </div>
                </div>

                {isExpanded && canManageMembers && (
                  <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
                    {membersQuery.isLoading && (
                      <p className="text-xs text-slate-500">Loading members…</p>
                    )}
                    {membersQuery.isError && (
                      <div role="alert" className="text-xs text-red-700">
                        Could not load members.{" "}
                        <button
                          type="button"
                          className="underline"
                          onClick={() => void membersQuery.refetch()}
                        >
                          Retry
                        </button>
                      </div>
                    )}
                    {(membersQuery.data ?? []).length > 0 && (
                      <ul className="space-y-1.5 text-xs">
                        {(membersQuery.data ?? []).map((m) => {
                          const isOwner = org.my_member_role === "OWNER";
                          const targetIsPrivileged =
                            m.member_role === "OWNER" || m.member_role === "ADMIN";
                          const canModify = isOwner || !targetIsPrivileged;
                          return (
                            <li
                              key={m.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2"
                            >
                              <span className="font-medium text-navy-900">
                                {m.full_name}{" "}
                                <span className="font-normal text-slate-500">({m.email})</span>
                              </span>
                              <div className="flex flex-wrap items-center gap-2">
                                {canModify ? (
                                  <>
                                    <select
                                      aria-label={`Role for ${m.full_name}`}
                                      value={m.member_role}
                                      disabled={updateMemberMutation.isPending}
                                      onChange={(e) =>
                                        updateMemberMutation.mutate({
                                          orgId: org.id,
                                          memberId: m.id,
                                          role: e.target.value as OrgMemberRole,
                                        })
                                      }
                                      className="h-8 rounded border border-slate-300 bg-white px-2 text-xs"
                                    >
                                      {isOwner && <option value="OWNER">Owner</option>}
                                      {isOwner && <option value="ADMIN">Admin</option>}
                                      <option value="MEMBER">Member</option>
                                      <option value="AFFILIATE">Affiliate</option>
                                    </select>
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="sm"
                                      disabled={removeMemberMutation.isPending}
                                      onClick={() =>
                                        removeMemberMutation.mutate({
                                          orgId: org.id,
                                          memberId: m.id,
                                        })
                                      }
                                    >
                                      Remove
                                    </Button>
                                  </>
                                ) : (
                                  <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                                    {m.member_role} · {m.status}
                                  </span>
                                )}
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    )}

                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        addMemberMutation.mutate();
                      }}
                      className="flex flex-wrap items-end gap-2"
                    >
                      <div className="flex-1 min-w-[200px] space-y-1">
                        <Label htmlFor={`member-email-${org.id}`}>Add registered member by email</Label>
                        <Input
                          id={`member-email-${org.id}`}
                          type="email"
                          required
                          placeholder="colleague@university.edu.in"
                          value={memberEmail}
                          onChange={(e) => setMemberEmail(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`member-role-${org.id}`}>Role</Label>
                        <select
                          id={`member-role-${org.id}`}
                          value={memberRole}
                          onChange={(e) => setMemberRole(e.target.value as OrgMemberRole)}
                          className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
                        >
                          {org.my_member_role === "OWNER" && <option value="OWNER">Owner</option>}
                          {org.my_member_role === "OWNER" && <option value="ADMIN">Admin</option>}
                          <option value="MEMBER">Member</option>
                          <option value="AFFILIATE">Affiliate</option>
                        </select>
                      </div>
                      <Button type="submit" size="sm" disabled={addMemberMutation.isPending}>
                        {addMemberMutation.isPending ? "Adding…" : "Add member"}
                      </Button>
                    </form>
                    {memberMsg && (
                      <p className="text-xs text-emerald-700">{memberMsg}</p>
                    )}
                    {memberErr && (
                      <p role="alert" className="text-xs text-red-700">{memberErr}</p>
                    )}
                  </div>
                )}
              </div>
            );
          })}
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
