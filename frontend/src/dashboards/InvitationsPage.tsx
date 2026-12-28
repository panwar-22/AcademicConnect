import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/apiClient";
import { collaborationApi } from "@/services/collaborationApi";
import { organizationsApi } from "@/services/marketplaceApi";
import type { InvitationStatus } from "@/types/api";

export function InvitationsPage() {
  const queryClient = useQueryClient();
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const receivedQuery = useQuery({
    queryKey: ["invitations", "me"],
    queryFn: collaborationApi.myInvitations,
  });
  const orgsQuery = useQuery({
    queryKey: ["organizations", "me"],
    queryFn: organizationsApi.mine,
  });
  const sentQuery = useQuery({
    queryKey: ["invitations", "org", selectedOrgId],
    queryFn: () => collaborationApi.orgInvitations(selectedOrgId),
    enabled: Boolean(selectedOrgId),
  });

  const respondMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: InvitationStatus }) =>
      collaborationApi.respondInvitation(id, status),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["invitations"] });
      await queryClient.invalidateQueries({ queryKey: ["connections"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Could not update invitation.");
    },
  });

  return (
    <DashboardLayout
      title="Invitations"
      subtitle="Accept or decline direct institutional invitations, or track invitations sent by your organizations."
    >
      <div className="space-y-8">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-navy-900">Received Invitations</h2>
          <div className="mt-4 space-y-3">
            {receivedQuery.isLoading && (
              <p className="text-sm text-slate-500">Loading received invitations…</p>
            )}
            {receivedQuery.isError && (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                <span>Unable to load received invitations.</span>
                <Button variant="outline" size="sm" onClick={() => void receivedQuery.refetch()}>
                  Retry
                </Button>
              </div>
            )}
            {!receivedQuery.isLoading &&
            !receivedQuery.isError &&
            (receivedQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-slate-500">No invitations received yet.</p>
            ) : (
              (receivedQuery.data ?? []).map((inv) => (
                <div
                  key={inv.id}
                  className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-slate-200 p-4"
                >
                  <div>
                    <p className="font-semibold text-navy-900">
                      {inv.organization_name} ·{" "}
                      <span className="text-xs font-medium text-slate-600">{inv.status}</span>
                    </p>
                    {inv.requirement_title && (
                      <p className="text-xs text-slate-500">Re: {inv.requirement_title}</p>
                    )}
                    <p className="mt-2 text-sm text-slate-700">{inv.message}</p>
                  </div>
                  {inv.status === "PENDING" && (
                    <div className="flex flex-col items-end gap-1.5">
                      <div className="flex gap-2">
                        <Button
                          variant="accent"
                          size="sm"
                          onClick={() => respondMutation.mutate({ id: inv.id, status: "ACCEPTED" })}
                        >
                          Accept
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => respondMutation.mutate({ id: inv.id, status: "DECLINED" })}
                        >
                          Decline
                        </Button>
                      </div>
                      <span className="text-[11px] text-slate-500">
                        Accepting shares email addresses on Connections.
                      </span>
                    </div>
                  )}
                  {inv.status === "ACCEPTED" && (
                    <Link
                      to="/dashboard/connections"
                      className="inline-flex h-8 items-center rounded-lg border border-emerald-200 bg-emerald-50 px-3 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                    >
                      View contact
                    </Link>
                  )}
                </div>
              ))
            )}
          </div>
        </section>

        {(orgsQuery.data ?? []).length > 0 && (
          <section className="rounded-xl border border-slate-200 bg-white p-6">
            <h2 className="text-base font-semibold text-navy-900">Sent Invitations</h2>
            <label htmlFor="sent-inv-org" className="mt-2 block text-xs font-medium text-slate-600">
              Select organization
            </label>
            <select
              id="sent-inv-org"
              value={selectedOrgId}
              onChange={(e) => setSelectedOrgId(e.target.value)}
              className="mt-1.5 h-10 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">Select organization…</option>
              {(orgsQuery.data ?? []).map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
            {selectedOrgId && (
              <div className="mt-4 space-y-3">
                {sentQuery.isLoading && (
                  <p className="text-sm text-slate-500">Loading sent invitations…</p>
                )}
                {sentQuery.isError && (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
                  >
                    <span>Unable to load sent invitations.</span>
                    <Button variant="outline" size="sm" onClick={() => void sentQuery.refetch()}>
                      Retry
                    </Button>
                  </div>
                )}
                {!sentQuery.isLoading && !sentQuery.isError && (sentQuery.data ?? []).length === 0 && (
                  <p className="text-sm text-slate-500">
                    No invitations sent from this organization yet. Browse experts to invite one.
                  </p>
                )}
                {(sentQuery.data ?? []).map((inv) => (
                  <div
                    key={inv.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-4"
                  >
                    <div>
                      <p className="font-semibold text-navy-900">
                        {inv.expert_name} ·{" "}
                        <span className="text-xs font-medium text-slate-600">{inv.status}</span>
                      </p>
                      <p className="mt-1 text-sm text-slate-600">{inv.message}</p>
                    </div>
                    {inv.status === "PENDING" && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => respondMutation.mutate({ id: inv.id, status: "WITHDRAWN" })}
                      >
                        Withdraw
                      </Button>
                    )}
                    {inv.status === "ACCEPTED" && (
                      <Link
                        to="/dashboard/connections"
                        className="inline-flex h-8 items-center rounded-lg border border-emerald-200 bg-emerald-50 px-3 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                      >
                        View contact
                      </Link>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </div>
    </DashboardLayout>
  );
}
