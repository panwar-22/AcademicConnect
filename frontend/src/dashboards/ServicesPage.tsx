import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Plus, Trash2 } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import { servicesApi, taxonomyApi } from "@/services/marketplaceApi";
import type { FeeType, ServiceStatus, WorkMode } from "@/types/api";

export function ServicesPage() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [categoryId, setCategoryId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [duration, setDuration] = useState("");
  const [expectedFee, setExpectedFee] = useState("");
  const [feeType, setFeeType] = useState<FeeType>("FIXED");
  const [workMode, setWorkMode] = useState<WorkMode>("HYBRID");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);
  const [status, setStatus] = useState<ServiceStatus>("PUBLISHED");

  const servicesQuery = useQuery({ queryKey: ["services", "me"], queryFn: servicesApi.mine });
  const categoriesQuery = useQuery({ queryKey: ["taxonomy", "categories"], queryFn: taxonomyApi.categories });
  const skillsQuery = useQuery({ queryKey: ["taxonomy", "skills"], queryFn: () => taxonomyApi.skills() });

  const createMutation = useMutation({
    mutationFn: () =>
      servicesApi.create({
        category_id: categoryId,
        title,
        description,
        duration_text: duration.trim() || null,
        expected_fee: expectedFee.trim() ? Number(expectedFee) : null,
        fee_type: feeType,
        city: city.trim() || null,
        state: stateName.trim() || null,
        work_mode: workMode,
        availability_note: null,
        skill_ids: selectedSkills,
        status,
      }),
    onSuccess: async () => {
      setError(null);
      setMessage("Service created.");
      setTitle("");
      setDescription("");
      setDuration("");
      setExpectedFee("");
      setSelectedSkills([]);
      await queryClient.invalidateQueries({ queryKey: ["services", "me"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : "Failed to create service.");
    },
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, next }: { id: string; next: ServiceStatus }) =>
      servicesApi.setStatus(id, next),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["services", "me"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => servicesApi.remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["services", "me"] }),
  });

  const toggleSkill = (id: string) => {
    setSelectedSkills((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  return (
    <DashboardLayout
      title="My Services"
      subtitle="Publish workshops, guest lectures, FDPs, and trainings that institutions can discover."
    >
      <div className="space-y-6">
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
          {(servicesQuery.data ?? []).map((svc) => (
            <div
              key={svc.id}
              className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-navy-900">
                    {svc.title}
                  </h2>
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-xs font-medium",
                      svc.status === "PUBLISHED"
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-slate-100 text-slate-600",
                    )}
                  >
                    {svc.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {svc.category_name} · {svc.work_mode}
                  {svc.expected_fee !== null ? ` · ₹${svc.expected_fee.toLocaleString("en-IN")} (${svc.fee_type})` : ""}
                </p>
                <p className="mt-2 text-sm text-slate-700">{svc.description}</p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    toggleMutation.mutate({
                      id: svc.id,
                      next: svc.status === "PUBLISHED" ? "UNPUBLISHED" : "PUBLISHED",
                    })
                  }
                >
                  {svc.status === "PUBLISHED" ? "Unpublish" : "Publish"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => deleteMutation.mutate(svc.id)}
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
            createMutation.mutate();
          }}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6"
        >
          <div className="flex items-center gap-2">
            <Plus className="h-5 w-5 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">Add New Service</h2>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="svcTitle">Service title *</Label>
              <Input
                id="svcTitle"
                required
                placeholder="Two-day Generative AI Workshop"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcCat">Category *</Label>
              <select
                id="svcCat"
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

            <div className="space-y-1.5">
              <Label htmlFor="svcDuration">Duration</Label>
              <Input
                id="svcDuration"
                placeholder="2 days / 3 hours"
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
              />
            </div>

            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="svcDesc">Description *</Label>
              <textarea
                id="svcDesc"
                required
                rows={3}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="Topics covered, hands-on outcomes, audience level…"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcFee">Expected fee (INR)</Label>
              <Input
                id="svcFee"
                type="number"
                min={0}
                placeholder="10000"
                value={expectedFee}
                onChange={(e) => setExpectedFee(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcFeeType">Fee type</Label>
              <select
                id="svcFeeType"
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
              <Label htmlFor="svcMode">Delivery mode</Label>
              <select
                id="svcMode"
                value={workMode}
                onChange={(e) => setWorkMode(e.target.value as WorkMode)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="HYBRID">Hybrid</option>
                <option value="OFFLINE">Offline</option>
                <option value="ONLINE">Online</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcStatus">Initial status</Label>
              <select
                id="svcStatus"
                value={status}
                onChange={(e) => setStatus(e.target.value as ServiceStatus)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="PUBLISHED">Published</option>
                <option value="DRAFT">Draft</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcCity">City</Label>
              <Input
                id="svcCity"
                placeholder="Indore"
                value={city}
                onChange={(e) => setCity(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="svcState">State</Label>
              <Input
                id="svcState"
                placeholder="Madhya Pradesh"
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Skills</Label>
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

          <Button type="submit" disabled={createMutation.isPending}>
            {createMutation.isPending ? "Saving…" : "Save service"}
          </Button>
        </form>
      </div>
    </DashboardLayout>
  );
}
