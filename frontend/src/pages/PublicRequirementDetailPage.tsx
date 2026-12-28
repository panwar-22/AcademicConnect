import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Calendar, CheckCircle2, IndianRupee, Lock, MapPin } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/apiClient";
import { collaborationApi } from "@/services/collaborationApi";
import { requirementsApi } from "@/services/marketplaceApi";

export function PublicRequirementDetailPage() {
  const { id = "" } = useParams();
  const { isAuthenticated } = useAuth();
  const [proposal, setProposal] = useState("");
  const [proposedFee, setProposedFee] = useState("");
  const [applyMsg, setApplyMsg] = useState<string | null>(null);
  const [applyErr, setApplyErr] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["requirement", "public", id],
    queryFn: () => requirementsApi.detail(id),
    enabled: Boolean(id),
  });

  const applyMutation = useMutation({
    mutationFn: () =>
      collaborationApi.apply(id, {
        proposal,
        proposed_fee: proposedFee.trim() ? Number(proposedFee) : null,
        availability_confirmed: true,
      }),
    onSuccess: (app) => {
      setApplyErr(null);
      setApplyMsg(`Application submitted (attempt #${app.attempt_number}).`);
      setProposal("");
      setProposedFee("");
    },
    onError: (err) => {
      setApplyMsg(null);
      setApplyErr(err instanceof ApiError ? err.message : "Could not submit application.");
    },
  });

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />

      <main className="mx-auto max-w-5xl px-6 py-10">
        {isLoading && <p className="text-sm text-slate-600">Loading requirement…</p>}
        {isError && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
            Requirement not found or not currently published.
          </div>
        )}
        {data && (
          <section className="rounded-xl border border-slate-200 bg-white p-8">
            <p className="text-xs font-medium text-emerald-700">
              {data.category_name} · {data.subject}
            </p>
            <h1 className="mt-1.5 text-3xl font-bold text-navy-900">
              {data.title}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Posted by{" "}
              <Link
                to={`/organizations/${data.organization_id}`}
                className="font-medium text-navy-800 hover:underline"
              >
                {data.organization_name}
              </Link>{" "}
              ({data.organization_type})
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              {data.organization_verification_claims.map((c) => (
                <VerificationBadge
                  key={c.claim_type}
                  label={c.claim_type}
                  status={c.status}
                />
              ))}
            </div>

            <div className="mt-5 flex flex-wrap gap-5 text-sm text-slate-700">
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4 text-slate-500" />
                {data.city}, {data.state} · {data.work_mode}
              </span>
              {(data.budget_min !== null || data.budget_max !== null) && (
                <span className="inline-flex items-center gap-1.5">
                  <IndianRupee className="h-4 w-4 text-slate-500" />
                  {data.budget_min !== null ? `₹${data.budget_min.toLocaleString("en-IN")}` : ""}
                  {data.budget_min !== null && data.budget_max !== null ? " – " : ""}
                  {data.budget_max !== null ? `₹${data.budget_max.toLocaleString("en-IN")}` : ""} ({data.fee_type})
                </span>
              )}
              {data.start_date && (
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-4 w-4 text-slate-500" />
                  {data.start_date}
                  {data.end_date ? ` to ${data.end_date}` : ""}
                </span>
              )}
            </div>

            <p className="mt-6 whitespace-pre-line text-sm leading-relaxed text-slate-700">
              {data.description}
            </p>

            {data.skills.length > 0 && (
              <div className="mt-6 flex flex-wrap gap-2">
                {data.skills.map((s) => (
                  <span
                    key={s.id}
                    className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700"
                  >
                    {s.name}
                  </span>
                ))}
              </div>
            )}

            <div className="mt-6 flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
              <Lock className="h-4 w-4 shrink-0 text-slate-500" />
              Direct institutional contact info is shared only after consent or
              accepted collaboration.
            </div>

            <div className="mt-8 border-t border-slate-200 pt-6">
              <h2 className="text-lg font-semibold text-navy-900">
                Apply for this Opportunity
              </h2>
              {!isAuthenticated ? (
                <p className="mt-2 text-sm text-slate-600">
                  <Link to="/login" className="font-medium text-navy-800 hover:underline">
                    Sign in
                  </Link>{" "}
                  with an expert profile to submit a proposal.
                </p>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    applyMutation.mutate();
                  }}
                  className="mt-4 space-y-4 max-w-2xl"
                >
                  {applyMsg && (
                    <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      {applyMsg}
                    </div>
                  )}
                  {applyErr && (
                    <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                      {applyErr}
                    </div>
                  )}
                  <div className="space-y-1.5">
                    <Label htmlFor="proposal">Your proposal *</Label>
                    <textarea
                      id="proposal"
                      required
                      minLength={15}
                      rows={3}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      placeholder="Share relevant workshop/lecture experience and how you would deliver this…"
                      value={proposal}
                      onChange={(e) => setProposal(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5 max-w-xs">
                    <Label htmlFor="proposedFee">Proposed fee (INR)</Label>
                    <Input
                      id="proposedFee"
                      type="number"
                      min={0}
                      placeholder="10000"
                      value={proposedFee}
                      onChange={(e) => setProposedFee(e.target.value)}
                    />
                  </div>
                  <p className="text-xs text-slate-600">
                    If your application is accepted, your email address will be shared with the
                    organization contact on Connections so you can coordinate directly.
                  </p>
                  <Button type="submit" disabled={applyMutation.isPending}>
                    {applyMutation.isPending ? "Submitting…" : "Submit application"}
                  </Button>
                </form>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
