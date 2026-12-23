import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { adminApi } from "@/services/adminApi";

type TabKey = "overview" | "verifications" | "users" | "requirements" | "reports" | "audit";

export function AdminDashboardPage() {
  const [tab, setTab] = useState<TabKey>("overview");
  const queryClient = useQueryClient();

  const metricsQuery = useQuery({ queryKey: ["admin", "metrics"], queryFn: adminApi.dashboard });
  const verifQuery = useQuery({
    queryKey: ["admin", "verifications"],
    queryFn: adminApi.verifications,
    enabled: tab === "verifications",
  });
  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: adminApi.users,
    enabled: tab === "users",
  });
  const reqsQuery = useQuery({
    queryKey: ["admin", "requirements"],
    queryFn: adminApi.requirements,
    enabled: tab === "requirements",
  });
  const reportsQuery = useQuery({
    queryKey: ["admin", "reports"],
    queryFn: adminApi.reports,
    enabled: tab === "reports",
  });
  const auditQuery = useQuery({
    queryKey: ["admin", "audit"],
    queryFn: adminApi.auditLogs,
    enabled: tab === "audit",
  });

  const decideClaim = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "UNDER_REVIEW" | "VERIFIED" | "REJECTED" }) =>
      adminApi.decideVerification(id, status, `Reviewed via admin console (${status}).`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "verifications"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "metrics"] });
    },
  });

  const toggleUser = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "SUSPEND" | "ACTIVATE" }) =>
      adminApi.updateUserStatus(id, action, action === "SUSPEND" ? "Suspended by administrator." : undefined),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin", "users"] }),
  });

  const moderateReq = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "PAUSE" | "CLOSE" }) =>
      adminApi.moderateRequirement(id, action, "Moderated via admin console."),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "requirements"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "metrics"] });
    },
  });

  const updateReport = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "RESOLVED" | "DISMISSED" }) =>
      adminApi.updateReport(id, status, `Marked ${status} by administrator.`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "reports"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "metrics"] });
    },
  });

  const tabs: { key: TabKey; label: string }[] = [
    { key: "overview", label: "Overview" },
    { key: "verifications", label: "Verifications" },
    { key: "users", label: "Users" },
    { key: "requirements", label: "Requirements" },
    { key: "reports", label: "Reports" },
    { key: "audit", label: "Audit Logs" },
  ];

  const m = metricsQuery.data;

  return (
    <DashboardLayout
      title="Admin Console"
      subtitle="Platform oversight, verification review queue, moderation, and audit trail."
    >
      <div className="mb-6 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={cn(
              "rounded-lg px-3.5 py-2 text-sm font-medium transition-colors",
              tab === t.key
                ? "bg-navy-800 text-white"
                : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "overview" && m && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Total Users", m.total_users],
            ["Institutions", m.total_institutions],
            ["Communities", m.total_communities],
            ["Experts", m.total_experts],
            ["Pending Verifications", m.pending_verifications],
            ["Published Requirements", m.published_requirements],
            ["Active Applications", m.active_applications],
            ["Open Reports", m.open_reports],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-5">
              <p className="text-xs font-medium text-slate-500">{label}</p>
              <p className="mt-2 text-3xl font-bold text-navy-900">{value}</p>
            </div>
          ))}
        </div>
      )}

      {tab === "verifications" && (
        <div className="space-y-3">
          {(verifQuery.data ?? []).map((c) => (
            <div
              key={c.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-navy-800" />
                  <span className="font-semibold text-navy-900">{c.claim_type}</span>
                  <VerificationBadge status={c.status} />
                </div>
                {c.evidence_summary?.note && (
                  <p className="mt-1 text-xs text-slate-600">{c.evidence_summary.note}</p>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => decideClaim.mutate({ id: c.id, status: "UNDER_REVIEW" })}
                >
                  Review
                </Button>
                <Button
                  variant="accent"
                  size="sm"
                  onClick={() => decideClaim.mutate({ id: c.id, status: "VERIFIED" })}
                >
                  Verify
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => decideClaim.mutate({ id: c.id, status: "REJECTED" })}
                >
                  Reject
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "users" && (
        <div className="space-y-3">
          {(usersQuery.data ?? []).map((u) => (
            <div
              key={u.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 text-sm"
            >
              <div>
                <p className="font-semibold text-navy-900">
                  {u.full_name}{" "}
                  <span className="font-normal text-slate-500">({u.email})</span>
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  Roles: {u.roles.join(", ")} · {u.suspended_at ? "SUSPENDED" : "ACTIVE"}
                </p>
              </div>
              {u.suspended_at ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => toggleUser.mutate({ id: u.id, action: "ACTIVATE" })}
                >
                  Reactivate
                </Button>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => toggleUser.mutate({ id: u.id, action: "SUSPEND" })}
                >
                  Suspend
                </Button>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "requirements" && (
        <div className="space-y-3">
          {(reqsQuery.data ?? []).map((r) => (
            <div
              key={r.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 text-sm"
            >
              <div>
                <p className="font-semibold text-navy-900">{r.title}</p>
                <p className="text-xs text-slate-500">
                  {r.organization_name} · {r.status}
                </p>
              </div>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => moderateReq.mutate({ id: r.id, action: "PAUSE" })}
                >
                  Pause
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => moderateReq.mutate({ id: r.id, action: "CLOSE" })}
                >
                  Close
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "reports" && (
        <div className="space-y-3">
          {(reportsQuery.data ?? []).map((rep) => (
            <div
              key={rep.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 text-sm"
            >
              <div>
                <p className="font-semibold text-navy-900">
                  {rep.target_type} · {rep.reason}
                </p>
                <p className="text-xs text-slate-500">Status: {rep.status}</p>
              </div>
              <div className="flex gap-2">
                <Button
                  variant="accent"
                  size="sm"
                  onClick={() => updateReport.mutate({ id: rep.id, status: "RESOLVED" })}
                >
                  Resolve
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => updateReport.mutate({ id: rep.id, status: "DISMISSED" })}
                >
                  Dismiss
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "audit" && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Target</th>
                <th className="px-4 py-3 font-medium">Request ID</th>
                <th className="px-4 py-3 font-medium">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(auditQuery.data ?? []).map((log) => (
                <tr key={log.id}>
                  <td className="px-4 py-2.5 font-medium text-navy-900">{log.action}</td>
                  <td className="px-4 py-2.5 text-slate-600">{log.target_type}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-500">{log.request_id ?? "—"}</td>
                  <td className="px-4 py-2.5 text-slate-500">
                    {new Date(log.created_at).toLocaleString("en-IN")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </DashboardLayout>
  );
}
