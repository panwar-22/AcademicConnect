import { Link } from "react-router-dom";
import { PublicFooter } from "@/components/shared/PublicFooter";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { Button } from "@/components/ui/button";

export function HowItWorksPage() {
  const expertSteps = [
    ["1. Create your account", "Register once, verify your email, and activate your Expert profile."],
    ["2. Showcase expertise & services", "Add qualifications, skills, expected fee, and workshops or guest lectures."],
    ["3. Verify credentials", "Upload private degree/affiliation docs to submit independent verification claims."],
    ["4. Collaborate", "Apply to published requirements or accept invitations from verified institutions."],
  ];

  const orgSteps = [
    ["1. Register & create your organization", "Set up your university, college, institute, or community profile."],
    ["2. Complete verification", "Submit registration proof — draft requirements anytime while review is in progress."],
    ["3. Publish & discover", "Post requirements or search experts across India by skill, city, mode, and budget."],
    ["4. Hire with consent", "Shortlist applicants, send invitations, and exchange contact details only after mutual acceptance."],
  ];

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-14">
        <h1 className="text-4xl font-bold tracking-tight text-navy-900">
          How AcademicConnect Works
        </h1>
        <p className="mt-3 text-base text-slate-600">
          A transparent two-sided workflow designed for academic trust and privacy.
        </p>

        <div className="mt-10 grid gap-8 md:grid-cols-2">
          <section className="rounded-xl border border-slate-200 bg-white p-7">
            <h2 className="text-lg font-semibold text-navy-900">For Institutions &amp; Communities</h2>
            <div className="mt-5 space-y-4">
              {orgSteps.map(([title, desc]) => (
                <div key={title}>
                  <p className="text-sm font-semibold text-navy-900">{title}</p>
                  <p className="mt-0.5 text-sm text-slate-600">{desc}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-7">
            <h2 className="text-lg font-semibold text-emerald-700">For Experts &amp; Trainers</h2>
            <div className="mt-5 space-y-4">
              {expertSteps.map(([title, desc]) => (
                <div key={title}>
                  <p className="text-sm font-semibold text-navy-900">{title}</p>
                  <p className="mt-0.5 text-sm text-slate-600">{desc}</p>
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className="mt-10 flex flex-wrap gap-3">
          <Link to="/register">
            <Button size="lg">Create your free account</Button>
          </Link>
          <Link to="/opportunities">
            <Button variant="outline" size="lg">Explore opportunities</Button>
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
