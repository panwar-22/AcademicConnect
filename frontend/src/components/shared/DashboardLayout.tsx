import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Briefcase,
  Building2,
  ClipboardList,
  FileCheck2,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MailOpen,
  Menu,
  Send,
  Settings,
  ShieldCheck,
  UserRound,
  Users,
  X,
} from "lucide-react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";
import { collaborationApi } from "@/services/collaborationApi";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/dashboard/expert", label: "Expert Profile", icon: UserRound, end: false },
  { to: "/dashboard/services", label: "My Services", icon: Briefcase, end: false },
  { to: "/dashboard/organizations", label: "Organizations", icon: Building2, end: false },
  { to: "/dashboard/requirements", label: "Requirements", icon: ClipboardList, end: false },
  { to: "/dashboard/applications", label: "Applications", icon: Send, end: false },
  { to: "/dashboard/invitations", label: "Invitations", icon: MailOpen, end: false },
  { to: "/dashboard/connections", label: "Connections", icon: Users, end: false },
  { to: "/dashboard/notifications", label: "Notifications", icon: Bell, end: false },
  { to: "/dashboard/verifications", label: "Documents & Claims", icon: FileCheck2, end: false },
  { to: "/dashboard/settings", label: "Settings", icon: Settings, end: false },
];

export function DashboardLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [signingOut, setSigningOut] = useState(false);
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    if (!navOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setNavOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navOpen]);

  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: collaborationApi.notifications,
    enabled: Boolean(user),
  });
  const unreadCount = notifQuery.data?.unread_count ?? 0;

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      navigate("/", { replace: true });
    } finally {
      setSigningOut(false);
    }
  };

  const isAdmin = Boolean(user?.roles.includes("PLATFORM_ADMIN"));
  const navItems = isAdmin
    ? [...NAV_ITEMS, { to: "/admin", label: "Admin Console", icon: ShieldCheck, end: false }]
    : NAV_ITEMS;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              aria-label={navOpen ? "Close dashboard menu" : "Open dashboard menu"}
              aria-expanded={navOpen}
              aria-controls="dashboard-nav"
              onClick={() => setNavOpen((prev) => !prev)}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 lg:hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-navy-700"
            >
              {navOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <Link to="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy-800 text-white">
                <GraduationCap className="h-5 w-5" />
              </div>
              <span className="text-lg font-semibold tracking-tight text-navy-900">
                AcademicConnect
              </span>
            </Link>
          </div>
          <div className="flex items-center gap-3">
            {user && (
              <span className="hidden text-sm text-slate-600 sm:inline">
                {user.email}
              </span>
            )}
            <Button
              variant="outline"
              size="sm"
              disabled={signingOut}
              onClick={handleLogout}
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[230px_1fr] lg:gap-8 lg:py-8">
        <aside
          id="dashboard-nav"
          aria-label="Dashboard navigation"
          className={cn(
            "space-y-1 rounded-xl border border-slate-200 bg-white p-2 lg:block lg:border-0 lg:bg-transparent lg:p-0",
            navOpen ? "block" : "hidden",
          )}
        >
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setNavOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-navy-700",
                    isActive
                      ? "bg-navy-800 text-white"
                      : "text-slate-700 hover:bg-slate-100 lg:hover:bg-white hover:text-navy-900",
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="flex-1">{item.label}</span>
                {item.to === "/dashboard/notifications" && unreadCount > 0 && (
                  <span
                    aria-label={`${unreadCount} unread notifications`}
                    className="rounded-full bg-emerald-600 px-1.5 py-0.5 text-[10px] font-semibold text-white"
                  >
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </aside>

        <main className="min-w-0">
          <div className="mb-6">
            <h1 className="text-2xl font-bold tracking-tight text-navy-900">
              {title}
            </h1>
            <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
