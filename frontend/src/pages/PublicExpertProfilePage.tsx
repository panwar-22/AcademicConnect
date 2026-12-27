import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Briefcase, CheckCircle2, Lock, MapPin } from "lucide-react";
import { useParams } from "react-router-dom";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/apiClient";
import { collaborationApi } from "@/services/collaborationApi";
import { expertsApi, organizationsApi } from "@/services/marketplaceApi";

export function PublicExpertProfilePage() {
  const { identifier = "" } = useParams();
  const { isAuthenticated } = useAuth();
  const [orgId, setOrgId] = useState("");
  const [inviteMessage, setInviteMessage] = useState("");
  const [proposedBudget, setProposedBudget] = useState("");
  const [inviteOk, setInviteOk] = useState<string | null>(null);
  const [inviteErr, setInviteErr] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["expert", "public", identifier],
    queryFn: () => expertsApi.publicProfile(identifier),
    enabled: Boolean(identifier),
  });

  const orgsQuery = useQuery({
    queryKey: ["organizations", "me"],
    queryFn: organizationsApi.mine,
    enabled: isAuthenticated,
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      collaborationApi.sendInvitation({
        organization_id: orgId,
        expert_profile_id: data!.id,
        message: inviteMessage,
        proposed_budget: proposedBudget.trim() ? Number(proposedBudget) : null,
      }),
    onSuccess: () => {
      setInviteErr(null);
      setInviteOk("Invitation sent to expert.");
      setInviteMessage("");
      setProposedBudget("");
    },
    onError: (err) => {
      setInviteOk(null);
      setInviteErr(err instanceof ApiError ? err.message : "Could not send invitation.");
    },
  });

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />

      <main className="mx-auto max-w-5xl px-6 py-10">
        {isLoading && <p className="text-sm text-slate-600">Loading profile…</p>}
        {isError && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
            Expert profile not found or currently private.
          </div>
        )}
        {data && (
          <div className="space-y-6">
            <section className="rounded-xl border border-slate-200 bg-white p-8">
              <h1 className="text-3xl font-bold text-navy-900">
                {data.full_name}
              </h1>
              <p className="mt-1 text-lg text-slate-700">{data.headline}</p>

              <div className="mt-4 flex flex-wrap gap-4 text-sm text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4" />
                  {data.city}, {data.state} · {data.work_mode}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Briefcase className="h-4 w-4" />
                  {data.years_experience} yrs exp · {data.qualification}
                </span>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                {(() => {
                  const verified = data.verification_claims.filter((c) => c.status === "VERIFIED");
                  const nonEmailVerified = verified.filter((c) => c.claim_type !== "EMAIL");
                  return (
                    <>
                      {nonEmailVerified.length === 0 && (
                        <VerificationBadge label="EXPERT" status="UNVERIFIED" />
                      )}
                      {verified.map((c) => (
                        <VerificationBadge
                          key={c.claim_type}
                          label={c.claim_type}
                          status={c.status}
                        />
                      ))}
                    </>
                  );
                })()}
              </div>

              {data.bio && (
                <p className="mt-6 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                  {data.bio}
                </p>
              )}

              {data.skills.length > 0 && (
                <div className="mt-6 flex flex-wrap gap-2">
                  {data.skills.map((skill) => (
                    <span
                      key={skill.id}
                      className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700"
                    >
                      {skill.name}
                    </span>
                  ))}
                </div>
              )}

              <div className="mt-6 flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
                <Lock className="h-4 w-4 shrink-0 text-slate-500" />
                Private contact details (email, phone, CV, exact address) are
                protected and shared only after consent or accepted
                collaboration.
              </div>

              {isAuthenticated && (orgsQuery.data ?? []).length > 0 && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    inviteMutation.mutate();
                  }}
                  className="mt-8 space-y-4 border-t border-slate-200 pt-6 max-w-2xl"
                >
                  <h2 className="text-lg font-semibold text-navy-900">
                    Invite to Collaborate
                  </h2>
                  {inviteOk && (
                    <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      {inviteOk}
                    </div>
                  )}
                  {inviteErr && (
                    <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                      {inviteErr}
                    </div>
                  )}
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="invOrg">From organization *</Label>
                      <select
                        id="invOrg"
                        required
                        value={orgId}
                        onChange={(e) => setOrgId(e.target.value)}
                        className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                      >
                        <option value="">Select organization…</option>
                        {(orgsQuery.data ?? []).map((o) => (
                          <option key={o.id} value={o.id}>
                            {o.name} ({o.org_kind})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="invBudget">Proposed budget (INR)</Label>
                      <Input
                        id="invBudget"
                        type="number"
                        min={0}
                        placeholder="10000"
                        value={proposedBudget}
                        onChange={(e) => setProposedBudget(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="invMsg">Invitation message *</Label>
                    <textarea
                      id="invMsg"
                      required
                      minLength={10}
                      rows={3}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      placeholder="Introduce your institution, topic, preferred dates, and expected format…"
                      value={inviteMessage}
                      onChange={(e) => setInviteMessage(e.target.value)}
                    />
                  </div>
                  <Button type="submit" disabled={inviteMutation.isPending}>
                    {inviteMutation.isPending ? "Sending…" : "Send invitation"}
                  </Button>
                </form>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
