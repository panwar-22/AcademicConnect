import { Link } from "react-router-dom";

export function PublicFooter() {
  return (
    <footer className="mt-16 border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-8 text-xs text-slate-500">
        <p>© {new Date().getFullYear()} AcademicConnect. Built for India&apos;s academic ecosystem.</p>
        <div className="flex flex-wrap items-center gap-5">
          <Link to="/about" className="hover:text-navy-900">About</Link>
          <Link to="/how-it-works" className="hover:text-navy-900">How it works</Link>
          <Link to="/pricing" className="hover:text-navy-900">Pricing</Link>
          <Link to="/experts" className="hover:text-navy-900">Experts</Link>
          <Link to="/opportunities" className="hover:text-navy-900">Opportunities</Link>
        </div>
      </div>
    </footer>
  );
}
