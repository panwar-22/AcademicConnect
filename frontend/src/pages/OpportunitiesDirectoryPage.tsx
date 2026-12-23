import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Calendar, IndianRupee, MapPin, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { discoveryApi, taxonomyApi } from "@/services/marketplaceApi";

export function OpportunitiesDirectoryPage() {
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [minBudget, setMinBudget] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);

  const categoriesQuery = useQuery({ queryKey: ["taxonomy", "categories"], queryFn: taxonomyApi.categories });
  const reqsQuery = useQuery({
    queryKey: ["discovery", "requirements", { q, city, stateName, categoryId, workMode, minBudget, sort, page }],
    queryFn: () =>
      discoveryApi.requirements({
        q,
        city,
        state: stateName,
        category_id: categoryId,
        work_mode: workMode,
        min_budget: minBudget ? Number(minBudget) : undefined,
        sort: q.trim() && sort === "newest" ? "relevance" : sort,
        page,
        page_size: 12,
      }),
  });

  const resetFilters = () => {
    setQ("");
    setCity("");
    setStateName("");
    setCategoryId("");
    setWorkMode("");
    setMinBudget("");
    setSort("newest");
    setPage(1);
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="text-3xl font-bold tracking-tight text-navy-900">
          Academic Opportunities
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Browse verified requirements for workshops, guest lectures, FDPs, and collaborations.
        </p>

        <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                className="pl-9"
                placeholder="Search by subject, title, or keyword…"
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Input
              placeholder="City (e.g., Bhopal)"
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setPage(1);
              }}
            />
            <Input
              placeholder="State"
              value={stateName}
              onChange={(e) => {
                setStateName(e.target.value);
                setPage(1);
              }}
            />
            <select
              value={categoryId}
              onChange={(e) => {
                setCategoryId(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">All categories</option>
              {(categoriesQuery.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              value={workMode}
              onChange={(e) => {
                setWorkMode(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">Any mode</option>
              <option value="OFFLINE">Offline</option>
              <option value="ONLINE">Online</option>
              <option value="HYBRID">Hybrid</option>
            </select>
            <Input
              type="number"
              min={0}
              placeholder="Min budget (INR)"
              value={minBudget}
              onChange={(e) => {
                setMinBudget(e.target.value);
                setPage(1);
              }}
            />
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="newest">Newest</option>
              <option value="budget_desc">Highest budget</option>
              <option value="start_date_asc">Earliest start date</option>
            </select>
          </div>
          <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
            <span>{reqsQuery.data ? `${reqsQuery.data.total} opportunities found` : "Searching…"}</span>
            <button type="button" onClick={resetFilters} className="font-medium text-navy-800 hover:underline">
              Clear filters
            </button>
          </div>
        </section>

        <section className="mt-6 space-y-4">
          {reqsQuery.isLoading && (
            <div className="space-y-3">
              {[1, 2, 3].map((n) => (
                <div key={n} className="h-32 animate-pulse rounded-xl border border-slate-200 bg-white" />
              ))}
            </div>
          )}
          {reqsQuery.isError && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
              Unable to load opportunities right now. Please try again.
            </div>
          )}
          {reqsQuery.data && reqsQuery.data.items.length === 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <p className="text-sm font-medium text-navy-900">No published opportunities found</p>
              <p className="mt-1 text-xs text-slate-500">Check back soon or adjust your filters.</p>
            </div>
          )}
          {reqsQuery.data?.items.map((req) => (
            <Link
              key={req.id}
              to={`/requirements/${req.id}`}
              className="block rounded-xl border border-slate-200 bg-white p-6 transition-colors hover:border-navy-700"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-emerald-700">
                    {req.category_name} · {req.subject}
                  </p>
                  <h2 className="mt-1 text-lg font-semibold text-navy-900">{req.title}</h2>
                  <p className="mt-0.5 text-sm text-slate-600">{req.organization_name}</p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {req.organization_verification_claims.map((c) => (
                    <VerificationBadge key={c.claim_type} label={c.claim_type} status={c.status} />
                  ))}
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-5 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5" />
                  {req.city}, {req.state} · {req.work_mode}
                </span>
                {(req.budget_min !== null || req.budget_max !== null) && (
                  <span className="inline-flex items-center gap-1.5">
                    <IndianRupee className="h-3.5 w-3.5" />
                    {req.budget_min !== null ? `₹${req.budget_min.toLocaleString("en-IN")}` : ""}
                    {req.budget_min !== null && req.budget_max !== null ? " – " : ""}
                    {req.budget_max !== null ? `₹${req.budget_max.toLocaleString("en-IN")}` : ""}
                  </span>
                )}
                {req.start_date && (
                  <span className="inline-flex items-center gap-1.5">
                    <Calendar className="h-3.5 w-3.5" />
                    {req.start_date}
                  </span>
                )}
              </div>
            </Link>
          ))}

          {reqsQuery.data && reqsQuery.data.total_pages > 1 && (
            <div className="mt-6 flex items-center justify-center gap-3">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <span className="text-xs text-slate-600">
                Page {page} of {reqsQuery.data.total_pages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= reqsQuery.data.total_pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
