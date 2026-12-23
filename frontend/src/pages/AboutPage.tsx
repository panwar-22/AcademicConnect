import { Building2, ShieldCheck, Users } from "lucide-react";
import { PublicFooter } from "@/components/shared/PublicFooter";
import { PublicNavbar } from "@/components/shared/PublicNavbar";

export function AboutPage() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-14">
        <h1 className="text-4xl font-bold tracking-tight text-navy-900">
          About AcademicConnect
        </h1>
        <p className="mt-4 text-lg leading-relaxed text-slate-600">
          AcademicConnect is building India&apos;s trusted two-sided collaboration
          marketplace connecting universities, colleges, polytechnics, and
          training institutes with qualified professors, researchers, trainers,
          and industry experts.
        </p>

        <div className="mt-10 grid gap-6 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <Building2 className="h-5 w-5 text-navy-800" />
            <h2 className="mt-3 text-base font-semibold text-navy-900">
              Beyond Personal Networks
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Institutions find verified guest lecturers, workshop instructors,
              FDP mentors, and examiners without relying solely on informal
              referrals.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <ShieldCheck className="h-5 w-5 text-emerald-600" />
            <h2 className="mt-3 text-base font-semibold text-navy-900">
              Honest Verification
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Email, identity, qualification, affiliation, and institutional
              claims are verified independently — never implied just by
              uploading a file.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <Users className="h-5 w-5 text-navy-800" />
            <h2 className="mt-3 text-base font-semibold text-navy-900">
              One Flexible Identity
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              A professor can represent their home university and also conduct
              independent workshops under one secure account.
            </p>
          </div>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
