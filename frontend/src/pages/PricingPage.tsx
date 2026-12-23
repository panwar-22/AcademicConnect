import { Check } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicFooter } from "@/components/shared/PublicFooter";
import { PublicNavbar } from "@/components/shared/PublicNavbar";
import { Button } from "@/components/ui/button";

const PLANS = [
  {
    name: "Expert Basic",
    price: "₹0",
    period: "forever",
    features: ["Public expert profile", "Publish services", "Browse & apply to opportunities", "Receive invitations"],
  },
  {
    name: "Expert Pro",
    price: "₹199",
    period: "/month (planned)",
    features: ["Priority profile discovery", "Extended portfolio showcase", "Analytics & insights", "Early access to AI matching"],
  },
  {
    name: "Institution Starter",
    price: "₹499",
    period: "/month (planned)",
    features: ["Verified institution profile", "Publish requirements", "Search experts across India", "Manage applications & invites"],
  },
  {
    name: "Institution Pro",
    price: "₹1,499",
    period: "/month (planned)",
    features: ["Multi-member admin teams", "Unlimited active requirements", "Priority verification review", "Future billing & booking tools"],
  },
  {
    name: "Community Plan",
    price: "₹999",
    period: "/month (planned)",
    features: ["Verified community profile", "Affiliated experts listing", "Institutional enquiries", "Event collaboration listings"],
  },
];

export function PricingPage() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-14">
        <div className="max-w-2xl">
          <h1 className="text-4xl font-bold tracking-tight text-navy-900">
            Simple, Experimental Pricing
          </h1>
          <p className="mt-3 text-base text-slate-600">
            All core features are currently free during our MVP validation phase.
            No payment processing is enabled yet.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {PLANS.map((plan) => (
            <div key={plan.name} className="flex flex-col rounded-xl border border-slate-200 bg-white p-6">
              <h2 className="text-lg font-semibold text-navy-900">{plan.name}</h2>
              <div className="mt-3 flex items-baseline gap-1">
                <span className="text-3xl font-bold text-navy-900">{plan.price}</span>
                <span className="text-xs text-slate-500">{plan.period}</span>
              </div>
              <ul className="mt-5 flex-1 space-y-2.5 text-sm text-slate-600">
                {plan.features.map((feat) => (
                  <li key={feat} className="flex items-start gap-2">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                    <span>{feat}</span>
                  </li>
                ))}
              </ul>
              <Link to="/register" className="mt-6 block">
                <Button variant="outline" className="w-full">
                  Get started
                </Button>
              </Link>
            </div>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
