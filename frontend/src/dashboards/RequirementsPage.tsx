import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import {
  organizationsApi,
  requirementsApi,
  taxonomyApi,
} from "@/services/marketplaceApi";
import type { FeeType, RequirementStatus, WorkMode } from "@/types/api";

export function RequirementsPage() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [orgId, setOrgId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [minExp, setMinExp] = useState("0");
  const [budgetMin, setBudgetMin] = useState("");
  const [budgetMax, setBudgetMax] = useState("");
  const [feeType, setFeeType] = useState<FeeType>("FIXED");
  const [workMode, setWorkMode] = useState<WorkMode>("OFFLINE");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);

  const reqsQuery = useQuery({ queryKey: ["requirements", "me"], queryFn: requirementsApi.mine });
  const orgsQuery = useQuery({ queryKey: ["organizations", "me"], queryFn: organizationsApi.mine });
  const categoriesQuery = useQuery({ queryKey: ["taxonomy", "categories"], queryFn: taxonomyApi.categories });
  const skillsQuery = useQuery({ queryKey: ["taxonomy", "skills"], queryFn: taxonomyApi.skills });

  const createMutation = useMutation({
    mutationFn: (status: RequirementStatus) =>
      requirementsApi.create({
        organization_id: orgId,
        category_id: categoryId,
        title,
        subject,
        description,
        qualification_required: null,
        min_experience_years: Number(minExp) || 0,
        budget_min: budgetMin.trim() ? Number(budgetMin) : null,
        budget_max: budgetMax.trim() ? Number(budgetMax) : null,
        fee_type: feeType,
        city,
        state: stateName,
        work_mode: workMode,
        start_date: startDate || null,
        end_date: endDate || null,
        application_deadline: null,
        positions_count: 1,
        skill_ids: selectedSkills,
        status,
      }),
    onSuccess: async (created) => {
      setError(null);
      setMessage(`Requirement saved as ${created.status}.`);
      setTitle("");
      setSubject("");
      setDescription("");
      setSelectedSkills([]);
      await queryClient.invalidateQueries({ queryKey: ["requirements", "me"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : "Failed to save requirement.");
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, next }: { id: string; next: RequirementStatus }) =>
      requirementsApi.setStatus(id, next),
    onSuccess: () => {
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["requirements", "me"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => requirementsApi.remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["requirements", "me"] }),
  });

  const toggleSkill = (id: string) => {
    setSelectedSkills((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  return (
    <DashboardLayout
      title="Requirements"
      subtitle="Draft academic requirements anytime. Publishing publicly requires a VERIFIED institution or community claim."
    >
      <div className="space-y-6">
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Unverified organizations can save <strong>DRAFT</strong> requirements,
            but must pass verification before transitioning to{" "}
            <strong>PUBLISHED</strong>.
          </span>
        </div>

        {message && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <section className="space-y-3">
          {(reqsQuery.data ?? []).map((req) => (
            <div
              key={req.id}
              className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-navy-900">
                    {req.title}
                  </h2>
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-xs font-medium",
                      req.status === "PUBLISHED"
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-slate-100 text-slate-600",
                    )}
                  >
                    {req.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {req.organization_name} · {req.city}, {req.state} · {req.work_mode}
                  {req.budget_max !== null ? ` · Up to ₹${req.budget_max.toLocaleString("en-IN")}` : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {req.status === "PUBLISHED" && (
                  <Link
                    to={`/requirements/${req.id}`}
                    className="inline-flex items-center gap-1 text-xs font-medium text-navy-800 hover:underline"
                  >
                    Public view
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                )}
                {(req.status === "DRAFT" || req.status === "PAUSED") && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => statusMutation.mutate({ id: req.id, next: "PUBLISHED" })}
                  >
                    Publish
                  </Button>
                )}
                {req.status === "PUBLISHED" && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => statusMutation.mutate({ id: req.id, next: "PAUSED" })}
                  >
                    Pause
                  </Button>
                )}
                {req.status !== "CLOSED" && req.status !== "EXPIRED" && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => statusMutation.mutate({ id: req.id, next: "CLOSED" })}
                  >
                    Close
                  </Button>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => deleteMutation.mutate(req.id)}
                >
                  <Trash2 className="h-4 w-4 text-red-600" />
                </Button>
              </div>
            </div>
          ))}
        </section>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate("DRAFT");
          }}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6"
        >
          <div className="flex items-center gap-2">
            <Plus className="h-5 w-5 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">
              New Requirement
            </h2>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="reqOrg">Organization *</Label>
              <select
                id="reqOrg"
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
              <Label htmlFor="reqCat">Category *</Label>
              <select
                id="reqCat"
                required
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Select category…</option>
                {(categoriesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="reqTitle">Title *</Label>
              <Input
                id="reqTitle"
                required
                placeholder="Two-day AI & Generative AI Workshop"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqSubject">Subject *</Label>
              <Input
                id="reqSubject"
                required
                placeholder="Artificial Intelligence"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqMode">Mode</Label>
              <select
                id="reqMode"
                value={workMode}
                onChange={(e) => setWorkMode(e.target.value as WorkMode)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="OFFLINE">Offline</option>
                <option value="ONLINE">Online</option>
                <option value="HYBRID">Hybrid</option>
              </select>
            </div>
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="reqDesc">Description *</Label>
              <textarea
                id="reqDesc"
                required
                rows={3}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="Describe expected outcomes, audience size, schedule, and deliverables…"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqCity">City *</Label>
              <Input id="reqCity" required placeholder="Bhopal" value={city} onChange={(e) => setCity(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqState">State *</Label>
              <Input id="reqState" required placeholder="Madhya Pradesh" value={stateName} onChange={(e) => setStateName(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqBMin">Budget min (INR)</Label>
              <Input id="reqBMin" type="number" min={0} value={budgetMin} onChange={(e) => setBudgetMin(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqBMax">Budget max (INR)</Label>
              <Input id="reqBMax" type="number" min={0} value={budgetMax} onChange={(e) => setBudgetMax(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqFeeType">Fee type</Label>
              <select
                id="reqFeeType"
                value={feeType}
                onChange={(e) => setFeeType(e.target.value as FeeType)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="FIXED">Fixed</option>
                <option value="PER_DAY">Per day</option>
                <option value="PER_HOUR">Per hour</option>
                <option value="PER_SESSION">Per session</option>
                <option value="NEGOTIABLE">Negotiable</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqExp">Minimum experience (years)</Label>
              <Input id="reqExp" type="number" min={0} value={minExp} onChange={(e) => setMinExp(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqStart">Start date</Label>
              <Input id="reqStart" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reqEnd">End date</Label>
              <Input id="reqEnd" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Required skills</Label>
            <div className="flex flex-wrap gap-2">
              {(skillsQuery.data ?? []).map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => toggleSkill(s.id)}
                  className={cn(
                    "rounded-full border px-3 py-1 text-xs font-medium",
                    selectedSkills.includes(s.id)
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
                  )}
                >
                  {s.name}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="outline" disabled={createMutation.isPending}>
              Save as Draft
            </Button>
            <Button
              type="button"
              disabled={createMutation.isPending || !orgId || !categoryId}
              onClick={() => createMutation.mutate("PUBLISHED")}
            >
              Publish Requirement
            </Button>
          </div>
        </form>
      </div>
    </DashboardLayout>
  );
}
