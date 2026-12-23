import { Building2, CheckCircle2, Clock, GraduationCap, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicFooter } from "@/components/shared/PublicFooter";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { Button } from "@/components/ui/button";
import { useApiHealth } from "@/hooks/useApiHealth";

export function HomePage() {
  const { data, isLoading, isError } = useApiHealth();

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />

      <main className="mx-auto max-w-6xl px-6 py-16">
        <section className="max-w-3xl">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
            <ShieldCheck className="h-3.5 w-3.5" />
            Verified Academic Collaboration Marketplace for India
          </div>
          <h1 className="text-4xl font-bold tracking-tight text-navy-900 sm:text-5xl">
            The Right Expertise. The Right Institution. One Connection.
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-slate-600">
            Connect educational institutions and communities with professors,
            researchers, trainers, and industry experts for workshops, guest
            lectures, FDPs, examinations, and research collaborations.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/experts">
              <Button variant="primary" size="lg">
                Find Experts
              </Button>
            </Link>
            <Link to="/opportunities">
              <Button variant="outline" size="lg">
                Browse Opportunities
              </Button>
            </Link>
          </div>
        </section>

        <section className="mt-14 grid gap-6 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <Building2 className="h-6 w-6 text-navy-800" />
            <h2 className="mt-4 text-base font-semibold text-navy-900">
              For Institutions
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Publish verified requirements, discover experts across India,
              review applications, and send invitations.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <GraduationCap className="h-6 w-6 text-emerald-600" />
            <h2 className="mt-4 text-base font-semibold text-navy-900">
              For Experts
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Showcase credentials, publish workshops and lectures, and apply to
              paid institutional opportunities.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <ShieldCheck className="h-6 w-6 text-navy-800" />
            <h2 className="mt-4 text-base font-semibold text-navy-900">
              API Status
            </h2>
            <div className="mt-3 flex items-center gap-2 text-sm">
              {isLoading && (
                <>
                  <Clock className="h-4 w-4 text-slate-400" />
                  <span className="text-slate-600">Checking backend…</span>
                </>
              )}
              {isError && (
                <span className="text-amber-700">
                  Backend offline (start uvicorn on port 8000)
                </span>
              )}
              {data && (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span className="text-slate-700">
                    {data.service} · {data.environment} · v{data.version}
                  </span>
                </>
              )}
            </div>
          </div>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
