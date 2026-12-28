import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import { collaborationApi } from "@/services/collaborationApi";
import { requirementsApi } from "@/services/marketplaceApi";
import type { ApplicationStatus } from "@/types/api";

export function ApplicationsPage() {
  const queryClient = useQueryClient();
  const [selectedReqId, setSelectedReqId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const myAppsQuery = useQuery({
    queryKey: ["applications", "me"],
    queryFn: collaborationApi.myApplications,
  });
  const myReqsQuery = useQuery({
    queryKey: ["requirements", "me"],
    queryFn: requirementsApi.mine,
  });
  const reqAppsQuery = useQuery({
    queryKey: ["applications", "requirement", selectedReqId],
    queryFn: () => collaborationApi.requirementApplications(selectedReqId),
    enabled: Boolean(selectedReqId),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ApplicationStatus }) =>
      collaborationApi.updateApplicationStatus(id, status),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["applications"] });
      await queryClient.invalidateQueries({ queryKey: ["connections"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Could not update status.");
    },
  });

  const badgeClass = (status: string) =>
    cn(
      "rounded-full px-2.5 py-0.5 text-xs font-medium",
      status === "ACCEPTED"
        ? "bg-emerald-50 text-emerald-700"
        : status === "SHORTLISTED"
          ? "bg-blue-50 text-blue-700"
          : status === "REJECTED" || status === "WITHDRAWN"
            ? "bg-slate-100 text-slate-600"
            : "bg-amber-50 text-amber-700",
    );

  return (
    <DashboardLayout
      title="Applications"
      subtitle="Track your submitted applications (including withdrawn history) and review incoming applicants for your requirements."
    >
      <div className="space-y-8">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-navy-900">
            My Submitted Applications
          </h2>
          <div className="mt-4 space-y-3">
            {(myAppsQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-slate-500">You haven&apos;t applied to any requirements yet.</p>
            ) : (
              (myAppsQuery.data ?? []).map((app) => (
                <div
                  key={app.id}
                  className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-slate-200 p-4"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold text-navy-900">{app.requirement_title}</p>
                      <span className={badgeClass(app.status)}>{app.status}</span>
                      <span className="text-xs text-slate-500">Attempt #{app.attempt_number}</span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">{app.organization_name}</p>
                    <p className="mt-2 text-sm text-slate-700">{app.proposal}</p>
                  </div>
                  {["PENDING", "VIEWED", "SHORTLISTED"].includes(app.status) && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => statusMutation.mutate({ id: app.id, status: "WITHDRAWN" })}
                    >
                      Withdraw
                    </Button>
                  )}
                  {app.status === "ACCEPTED" && (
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

        {(myReqsQuery.data ?? []).length > 0 && (
          <section className="rounded-xl border border-slate-200 bg-white p-6">
            <h2 className="text-base font-semibold text-navy-900">
              Applications Received (Organization View)
            </h2>
            <select
              value={selectedReqId}
              onChange={(e) => setSelectedReqId(e.target.value)}
              className="mt-3 h-10 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">Select a requirement…</option>
              {(myReqsQuery.data ?? []).map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title} ({r.status})
                </option>
              ))}
            </select>

            {selectedReqId && (
              <div className="mt-4 space-y-3">
                {(reqAppsQuery.data ?? []).length === 0 ? (
                  <p className="text-sm text-slate-500">No applications yet for this requirement.</p>
                ) : (
                  (reqAppsQuery.data ?? []).map((app) => (
                    <div
                      key={app.id}
                      className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-slate-200 p-4"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="font-semibold text-navy-900">{app.expert_name}</p>
                          <span className={badgeClass(app.status)}>{app.status}</span>
                          <span className="text-xs text-slate-500">Attempt #{app.attempt_number}</span>
                        </div>
                        {app.proposed_fee !== null && (
                          <p className="mt-0.5 text-xs text-slate-500">
                            Proposed fee: ₹{app.proposed_fee.toLocaleString("en-IN")}
                          </p>
                        )}
                        <p className="mt-2 text-sm text-slate-700">{app.proposal}</p>
                      </div>
                      {["PENDING", "VIEWED", "SHORTLISTED"].includes(app.status) && (
                        <div className="flex flex-col items-end gap-1.5">
                          <div className="flex flex-wrap gap-2">
                            {app.status !== "SHORTLISTED" && (
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() =>
                                  statusMutation.mutate({ id: app.id, status: "SHORTLISTED" })
                                }
                              >
                                Shortlist
                              </Button>
                            )}
                            <Button
                              variant="accent"
                              size="sm"
                              onClick={() =>
                                statusMutation.mutate({ id: app.id, status: "ACCEPTED" })
                              }
                            >
                              Accept
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                statusMutation.mutate({ id: app.id, status: "REJECTED" })
                              }
                            >
                              Reject
                            </Button>
                          </div>
                          <span className="text-[11px] text-slate-500">
                            Accepting shares email addresses on Connections.
                          </span>
                        </div>
                      )}
                      {app.status === "ACCEPTED" && (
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
            )}
          </section>
        )}
      </div>
    </DashboardLayout>
  );
}
