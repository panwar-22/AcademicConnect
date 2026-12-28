import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Briefcase, IndianRupee, MapPin, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { discoveryApi, taxonomyApi } from "@/services/marketplaceApi";

export function ExpertsDirectoryPage() {
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [skillId, setSkillId] = useState("");
  const [maxFee, setMaxFee] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);

  const skillsQuery = useQuery({ queryKey: ["taxonomy", "skills"], queryFn: () => taxonomyApi.skills() });
  const expertsQuery = useQuery({
    queryKey: ["discovery", "experts", { q, city, stateName, workMode, skillId, maxFee, sort, page }],
    queryFn: () =>
      discoveryApi.experts({
        q,
        city,
        state: stateName,
        work_mode: workMode,
        skill_id: skillId,
        max_fee: maxFee ? Number(maxFee) : undefined,
        sort: q.trim() && sort === "newest" ? "relevance" : sort,
        page,
        page_size: 12,
      }),
  });

  const resetFilters = () => {
    setQ("");
    setCity("");
    setStateName("");
    setWorkMode("");
    setSkillId("");
    setMaxFee("");
    setSort("newest");
    setPage(1);
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="text-3xl font-bold tracking-tight text-navy-900">
          Expert Directory
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Discover professors, researchers, trainers, and industry professionals across India.
        </p>

        <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                className="pl-9"
                placeholder="Search by keyword, topic, or name…"
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Input
              placeholder="City (e.g., Indore)"
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setPage(1);
              }}
            />
            <Input
              placeholder="State (e.g., Madhya Pradesh)"
              value={stateName}
              onChange={(e) => {
                setStateName(e.target.value);
                setPage(1);
              }}
            />
            <select
              value={skillId}
              onChange={(e) => {
                setSkillId(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">All skills</option>
              {(skillsQuery.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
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
              placeholder="Max fee (INR)"
              value={maxFee}
              onChange={(e) => {
                setMaxFee(e.target.value);
                setPage(1);
              }}
            />
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="newest">Newest</option>
              <option value="experience_desc">Most experienced</option>
              <option value="fee_asc">Fee: Low to high</option>
              <option value="fee_desc">Fee: High to low</option>
            </select>
          </div>
          <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
            <span>{expertsQuery.data ? `${expertsQuery.data.total} experts found` : "Searching…"}</span>
            <button type="button" onClick={resetFilters} className="font-medium text-navy-800 hover:underline">
              Clear filters
            </button>
          </div>
        </section>

        <section className="mt-6">
          {expertsQuery.isLoading && (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3].map((n) => (
                <div key={n} className="h-44 animate-pulse rounded-xl border border-slate-200 bg-white" />
              ))}
            </div>
          )}
          {expertsQuery.isError && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
              Unable to load experts right now. Please try again.
            </div>
          )}
          {expertsQuery.data && expertsQuery.data.items.length === 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <p className="text-sm font-medium text-navy-900">No matching experts found</p>
              <p className="mt-1 text-xs text-slate-500">Try broadening your filters or clearing keywords.</p>
            </div>
          )}
          {expertsQuery.data && expertsQuery.data.items.length > 0 && (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {expertsQuery.data.items.map((exp) => (
                <Link
                  key={exp.id}
                  to={`/experts/${exp.slug}`}
                  className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-navy-700"
                >
                  <h2 className="text-base font-semibold text-navy-900">{exp.full_name}</h2>
                  <p className="mt-0.5 text-sm text-slate-600 line-clamp-2">{exp.headline}</p>
                  <div className="mt-3 space-y-1 text-xs text-slate-500">
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5" />
                      {exp.city}, {exp.state} · {exp.work_mode}
                    </p>
                    <p className="flex items-center gap-1.5">
                      <Briefcase className="h-3.5 w-3.5" />
                      {exp.years_experience} yrs · {exp.qualification}
                    </p>
                    {exp.expected_fee !== null && (
                      <p className="flex items-center gap-1.5">
                        <IndianRupee className="h-3.5 w-3.5" />
                        ₹{exp.expected_fee.toLocaleString("en-IN")} ({exp.fee_type})
                      </p>
                    )}
                  </div>
                  <div className="mt-auto pt-4 flex flex-wrap gap-1.5">
                    {(() => {
                      const verified = exp.verification_claims.filter((c) => c.status === "VERIFIED");
                      const nonEmailVerified = verified.filter((c) => c.claim_type !== "EMAIL");
                      if (nonEmailVerified.length === 0) {
                        return <VerificationBadge label="EXPERT" status="UNVERIFIED" />;
                      }
                      return nonEmailVerified.slice(0, 2).map((c) => (
                        <VerificationBadge key={c.claim_type} label={c.claim_type} status={c.status} />
                      ));
                    })()}
                  </div>
                </Link>
              ))}
            </div>
          )}

          {expertsQuery.data && expertsQuery.data.total_pages > 1 && (
            <div className="mt-8 flex items-center justify-center gap-3">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <span className="text-xs text-slate-600">
                Page {page} of {expertsQuery.data.total_pages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= expertsQuery.data.total_pages}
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
