import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Download, FileText, Loader2, ShieldCheck } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { safeDocumentErrorMessage } from "@/lib/documentErrors";
import { cn } from "@/lib/utils";
import { adminApi } from "@/services/adminApi";
import { documentsApi } from "@/services/marketplaceApi";
import type { DocumentItem, SkillStatus } from "@/types/api";

type TabKey = "overview" | "verifications" | "skills" | "users" | "requirements" | "reports" | "audit";

export function AdminDashboardPage() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [expandedClaimId, setExpandedClaimId] = useState<string | null>(null);
  const [claimDocs, setClaimDocs] = useState<Record<string, DocumentItem[]>>({});
  const [loadingClaimDocsId, setLoadingClaimDocsId] = useState<string | null>(null);
  const [claimDocErrors, setClaimDocErrors] = useState<Record<string, string>>({});
  const [downloadingDocId, setDownloadingDocId] = useState<string | null>(null);
  const [downloadErrors, setDownloadErrors] = useState<Record<string, string>>({});
  const [userSearch, setUserSearch] = useState("");
  const [confirmSuspendUserId, setConfirmSuspendUserId] = useState<string | null>(null);
  const [suspendReason, setSuspendReason] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [skillStatusFilter, setSkillStatusFilter] = useState<SkillStatus | "ALL">("PENDING");
  const [skillReviewNotes, setSkillReviewNotes] = useState<Record<string, string>>({});
  const queryClient = useQueryClient();

  const loadClaimDocs = async (claimId: string, forceReload = false) => {
    if (!forceReload && expandedClaimId === claimId) {
      setExpandedClaimId(null);
      return;
    }
    setExpandedClaimId(claimId);
    setClaimDocErrors((prev) => {
      if (!prev[claimId]) return prev;
      const next = { ...prev };
      delete next[claimId];
      return next;
    });
    if (forceReload || !claimDocs[claimId]) {
      setLoadingClaimDocsId(claimId);
      try {
        const docs = await adminApi.claimDocuments(claimId);
        setClaimDocs((prev) => ({ ...prev, [claimId]: docs }));
      } catch (err) {
        setClaimDocErrors((prev) => ({
          ...prev,
          [claimId]: safeDocumentErrorMessage(err, "load"),
        }));
      } finally {
        setLoadingClaimDocsId((curr) => (curr === claimId ? null : curr));
      }
    }
  };

  const handleDownloadDoc = async (doc: DocumentItem) => {
    setDownloadErrors((prev) => {
      if (!prev[doc.id]) return prev;
      const next = { ...prev };
      delete next[doc.id];
      return next;
    });
    setDownloadingDocId(doc.id);
    try {
      await documentsApi.openDownload(doc);
    } catch (err) {
      setDownloadErrors((prev) => ({
        ...prev,
        [doc.id]: safeDocumentErrorMessage(err, "download"),
      }));
    } finally {
      setDownloadingDocId((curr) => (curr === doc.id ? null : curr));
    }
  };

  const metricsQuery = useQuery({ queryKey: ["admin", "metrics"], queryFn: adminApi.dashboard });
  const jobsQuery = useQuery({
    queryKey: ["admin", "jobsSummary"],
    queryFn: adminApi.jobsSummary,
    enabled: tab === "overview",
  });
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

  const skillsQuery = useQuery({
    queryKey: ["admin", "skills", skillStatusFilter],
    queryFn: () => adminApi.skills(skillStatusFilter === "ALL" ? undefined : skillStatusFilter),
    enabled: tab === "skills",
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
    mutationFn: ({ id, action, reason }: { id: string; action: "SUSPEND" | "ACTIVATE"; reason?: string }) =>
      adminApi.updateUserStatus(
        id,
        action,
        action === "SUSPEND" ? reason?.trim() || "Suspended by administrator." : undefined,
      ),
    onSuccess: () => {
      setActionError(null);
      setConfirmSuspendUserId(null);
      setSuspendReason("");
      queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: () => setActionError("Could not update user status. Please try again."),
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

  const reviewSkill = useMutation({
    mutationFn: ({ id, status, note }: { id: string; status: "APPROVED" | "REJECTED"; note?: string }) =>
      adminApi.reviewSkill(id, { status, review_note: note?.trim() || undefined }),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["admin", "skills"] });
      await queryClient.invalidateQueries({ queryKey: ["taxonomy", "skills"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
    onError: () => setActionError("Could not update skill status. Please try again."),
  });

  const tabs: { key: TabKey; label: string }[] = [
    { key: "overview", label: "Overview" },
    { key: "verifications", label: "Verifications" },
    { key: "skills", label: "Skills" },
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

      {actionError && (
        <div
          role="alert"
          className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          {actionError}
        </div>
      )}

      {tab === "overview" && (
        <div className="space-y-6">
          {metricsQuery.isLoading && (
            <p className="text-sm text-slate-500">Loading platform metrics…</p>
          )}
          {metricsQuery.isError && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              <span>Unable to load platform metrics.</span>
              <Button variant="outline" size="sm" onClick={() => void metricsQuery.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {m && (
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

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-navy-900">
              Background Jobs &amp; Outbox Health
            </h2>
            {jobsQuery.isLoading && (
              <p className="mt-2 text-xs text-slate-500">Loading job summary…</p>
            )}
            {jobsQuery.isError && (
              <div
                role="alert"
                className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-red-700"
              >
                <span>Unable to load background job summary.</span>
                <Button variant="outline" size="sm" onClick={() => void jobsQuery.refetch()}>
                  Retry
                </Button>
              </div>
            )}
            {jobsQuery.data && (
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {[
                  ["Outbox Sent", jobsQuery.data.email_outbox.SENT],
                  ["Outbox Pending", jobsQuery.data.email_outbox.PENDING],
                  ["Outbox Failed", jobsQuery.data.email_outbox.FAILED],
                  ["Dead Letter", jobsQuery.data.email_outbox.DEAD_LETTER],
                  ["Orphan Cleanups", jobsQuery.data.pending_orphan_deletes],
                ].map(([label, count]) => (
                  <div
                    key={String(label)}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5"
                  >
                    <p className="text-[11px] font-medium text-slate-500">{label}</p>
                    <p className="mt-1 text-xl font-bold text-navy-900">{count}</p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "verifications" && (
        <div className="space-y-3">
          {(verifQuery.data ?? []).map((c) => (
            <div
              key={c.id}
              className="rounded-xl border border-slate-200 bg-white p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-4">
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
                    onClick={() => loadClaimDocs(c.id)}
                  >
                    <FileText className="h-3.5 w-3.5" />
                    {expandedClaimId === c.id ? "Hide docs" : "View docs"}
                  </Button>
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
              {expandedClaimId === c.id && (
                <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                  {loadingClaimDocsId === c.id ? (
                    <p className="flex items-center gap-2 text-xs text-slate-500">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Loading attached documents...
                    </p>
                  ) : claimDocErrors[c.id] ? (
                    <div
                      role="alert"
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                    >
                      <span className="flex items-center gap-2">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        {claimDocErrors[c.id]}
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void loadClaimDocs(c.id, true)}
                      >
                        Retry
                      </Button>
                    </div>
                  ) : (claimDocs[c.id] ?? []).length === 0 ? (
                    <p className="text-xs text-slate-500">No documents attached to this claim.</p>
                  ) : (
                    (claimDocs[c.id] ?? []).map((doc) => (
                      <div
                        key={doc.id}
                        className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="font-medium text-navy-900">{doc.original_filename}</span>{" "}
                            <span className="text-slate-500">
                              ({doc.doc_purpose} · scan: {doc.scan_status})
                            </span>
                          </div>
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={downloadingDocId === doc.id}
                            onClick={() => void handleDownloadDoc(doc)}
                          >
                            {downloadingDocId === doc.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Download className="h-3.5 w-3.5" />
                            )}
                            {downloadingDocId === doc.id ? "Opening..." : "Download"}
                          </Button>
                        </div>
                        {downloadErrors[doc.id] && (
                          <p
                            role="alert"
                            className="mt-2 flex items-center gap-1.5 text-xs text-red-700"
                          >
                            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                            {downloadErrors[doc.id]}
                          </p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "users" && (
        <div className="space-y-3">
          <div className="max-w-sm">
            <label htmlFor="admin-user-search" className="sr-only">
              Search users by name or email
            </label>
            <input
              id="admin-user-search"
              type="search"
              placeholder="Filter users by name or email…"
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
            />
          </div>
          {usersQuery.isLoading && <p className="text-sm text-slate-500">Loading users…</p>}
          {usersQuery.isError && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              <span>Unable to load users.</span>
              <Button variant="outline" size="sm" onClick={() => void usersQuery.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {(usersQuery.data ?? [])
            .filter((u) => {
              const q = userSearch.trim().toLowerCase();
              return !q || u.full_name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q);
            })
            .map((u) => (
              <div
                key={u.id}
                className="rounded-xl border border-slate-200 bg-white p-4 text-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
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
                      disabled={toggleUser.isPending}
                      onClick={() => toggleUser.mutate({ id: u.id, action: "ACTIVATE" })}
                    >
                      Reactivate
                    </Button>
                  ) : (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setConfirmSuspendUserId(u.id);
                        setSuspendReason("");
                      }}
                    >
                      Suspend
                    </Button>
                  )}
                </div>
                {confirmSuspendUserId === u.id && (
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                    <label htmlFor={`suspend-reason-${u.id}`} className="sr-only">
                      Suspension reason
                    </label>
                    <input
                      id={`suspend-reason-${u.id}`}
                      type="text"
                      placeholder="Optional suspension reason…"
                      value={suspendReason}
                      onChange={(e) => setSuspendReason(e.target.value)}
                      className="h-9 flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 text-xs"
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      className="border-red-300 text-red-700 hover:bg-red-50"
                      disabled={toggleUser.isPending}
                      onClick={() =>
                        toggleUser.mutate({
                          id: u.id,
                          action: "SUSPEND",
                          reason: suspendReason,
                        })
                      }
                    >
                      Confirm Suspend
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setConfirmSuspendUserId(null);
                        setSuspendReason("");
                      }}
                    >
                      Cancel
                    </Button>
                  </div>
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

      {tab === "skills" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {(["PENDING", "APPROVED", "REJECTED", "ALL"] as const).map((statusKey) => (
              <button
                key={statusKey}
                type="button"
                onClick={() => setSkillStatusFilter(statusKey)}
                className={cn(
                  "rounded-full border px-3 py-1 text-xs font-medium",
                  skillStatusFilter === statusKey
                    ? "border-navy-800 bg-navy-800 text-white"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50",
                )}
              >
                {statusKey === "ALL" ? "All" : statusKey}
              </button>
            ))}
          </div>
          {skillsQuery.isLoading && (
            <p className="text-sm text-slate-500">Loading skill catalogue…</p>
          )}
          {skillsQuery.isError && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              <span>Unable to load skills.</span>
              <Button variant="outline" size="sm" onClick={() => void skillsQuery.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {!skillsQuery.isLoading && !skillsQuery.isError && (skillsQuery.data ?? []).length === 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
              No skills match this filter.
            </div>
          )}
          {(skillsQuery.data ?? []).map((skill) => (
            <div
              key={skill.id}
              className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-semibold text-navy-900">{skill.name}</p>
                  <span
                    className={cn(
                      "rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                      skill.status === "APPROVED"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : skill.status === "REJECTED"
                          ? "border-red-200 bg-red-50 text-red-700"
                          : "border-amber-200 bg-amber-50 text-amber-800",
                    )}
                  >
                    {skill.status}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  Normalized: <code>{skill.normalized_name}</code> ·{" "}
                  {new Date(skill.created_at).toLocaleString("en-IN")}
                </p>
                {skill.review_note && (
                  <p className="text-xs text-slate-600">Note: {skill.review_note}</p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  aria-label={`Review note for ${skill.name}`}
                  placeholder="Optional review note"
                  value={skillReviewNotes[skill.id] ?? ""}
                  onChange={(e) =>
                    setSkillReviewNotes((prev) => ({ ...prev, [skill.id]: e.target.value }))
                  }
                  className="h-8 w-44 rounded-lg border border-slate-300 px-2.5 text-xs"
                />
                {skill.status !== "APPROVED" && (
                  <Button
                    variant="accent"
                    size="sm"
                    disabled={reviewSkill.isPending}
                    onClick={() =>
                      reviewSkill.mutate({
                        id: skill.id,
                        status: "APPROVED",
                        note: skillReviewNotes[skill.id],
                      })
                    }
                  >
                    Approve
                  </Button>
                )}
                {skill.status !== "REJECTED" && (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={reviewSkill.isPending}
                    onClick={() =>
                      reviewSkill.mutate({
                        id: skill.id,
                        status: "REJECTED",
                        note: skillReviewNotes[skill.id],
                      })
                    }
                  >
                    Reject
                  </Button>
                )}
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
