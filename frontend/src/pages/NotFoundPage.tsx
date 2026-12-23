import { Link } from "react-router-dom";
import { PublicFooter } from "@/components/shared/PublicFooter";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { Button } from "@/components/ui/button";

export function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-6 py-20 text-center">
        <p className="text-sm font-semibold text-emerald-700">404</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-navy-900">
          Page not found
        </h1>
        <p className="mt-3 text-sm text-slate-600">
          The page you&apos;re looking for doesn&apos;t exist or may have been moved.
        </p>
        <div className="mt-6 flex gap-3">
          <Link to="/">
            <Button>Go home</Button>
          </Link>
          <Link to="/opportunities">
            <Button variant="outline">Browse opportunities</Button>
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
