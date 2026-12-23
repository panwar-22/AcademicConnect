import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";
import { AdminRoute } from "@/components/shared/AdminRoute";
import { ProtectedRoute } from "@/components/shared/ProtectedRoute";
import { HomePage } from "@/pages/HomePage";

const AboutPage = lazy(() => import("@/pages/AboutPage").then((m) => ({ default: m.AboutPage })));
const HowItWorksPage = lazy(() =>
  import("@/pages/HowItWorksPage").then((m) => ({ default: m.HowItWorksPage })),
);
const PricingPage = lazy(() =>
  import("@/pages/PricingPage").then((m) => ({ default: m.PricingPage })),
);
const ExpertsDirectoryPage = lazy(() =>
  import("@/pages/ExpertsDirectoryPage").then((m) => ({ default: m.ExpertsDirectoryPage })),
);
const OpportunitiesDirectoryPage = lazy(() =>
  import("@/pages/OpportunitiesDirectoryPage").then((m) => ({ default: m.OpportunitiesDirectoryPage })),
);
const PublicExpertProfilePage = lazy(() =>
  import("@/pages/PublicExpertProfilePage").then((m) => ({ default: m.PublicExpertProfilePage })),
);
const PublicOrganizationProfilePage = lazy(() =>
  import("@/pages/PublicOrganizationProfilePage").then((m) => ({ default: m.PublicOrganizationProfilePage })),
);
const PublicRequirementDetailPage = lazy(() =>
  import("@/pages/PublicRequirementDetailPage").then((m) => ({ default: m.PublicRequirementDetailPage })),
);

const LoginPage = lazy(() => import("@/pages/auth/LoginPage").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() =>
  import("@/pages/auth/RegisterPage").then((m) => ({ default: m.RegisterPage })),
);
const VerifyEmailPage = lazy(() =>
  import("@/pages/auth/VerifyEmailPage").then((m) => ({ default: m.VerifyEmailPage })),
);
const ForgotPasswordPage = lazy(() =>
  import("@/pages/auth/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })),
);
const ResetPasswordPage = lazy(() =>
  import("@/pages/auth/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage })),
);

const DashboardHomePage = lazy(() =>
  import("@/dashboards/DashboardHomePage").then((m) => ({ default: m.DashboardHomePage })),
);
const ExpertProfilePage = lazy(() =>
  import("@/dashboards/ExpertProfilePage").then((m) => ({ default: m.ExpertProfilePage })),
);
const ServicesPage = lazy(() =>
  import("@/dashboards/ServicesPage").then((m) => ({ default: m.ServicesPage })),
);
const OrganizationsPage = lazy(() =>
  import("@/dashboards/OrganizationsPage").then((m) => ({ default: m.OrganizationsPage })),
);
const RequirementsPage = lazy(() =>
  import("@/dashboards/RequirementsPage").then((m) => ({ default: m.RequirementsPage })),
);
const ApplicationsPage = lazy(() =>
  import("@/dashboards/ApplicationsPage").then((m) => ({ default: m.ApplicationsPage })),
);
const InvitationsPage = lazy(() =>
  import("@/dashboards/InvitationsPage").then((m) => ({ default: m.InvitationsPage })),
);
const ConnectionsPage = lazy(() =>
  import("@/dashboards/ConnectionsPage").then((m) => ({ default: m.ConnectionsPage })),
);
const NotificationsPage = lazy(() =>
  import("@/dashboards/NotificationsPage").then((m) => ({ default: m.NotificationsPage })),
);
const DocumentsVerificationPage = lazy(() =>
  import("@/dashboards/DocumentsVerificationPage").then((m) => ({ default: m.DocumentsVerificationPage })),
);
const SettingsPage = lazy(() =>
  import("@/dashboards/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const AdminDashboardPage = lazy(() =>
  import("@/dashboards/AdminDashboardPage").then((m) => ({ default: m.AdminDashboardPage })),
);
const NotFoundPage = lazy(() =>
  import("@/pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage })),
);

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
      Loading…
    </div>
  );
}

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/how-it-works" element={<HowItWorksPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/experts" element={<ExpertsDirectoryPage />} />
        <Route path="/opportunities" element={<OpportunitiesDirectoryPage />} />
        <Route path="/experts/:identifier" element={<PublicExpertProfilePage />} />
        <Route path="/organizations/:identifier" element={<PublicOrganizationProfilePage />} />
        <Route path="/requirements/:id" element={<PublicRequirementDetailPage />} />

        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />

        <Route path="/dashboard" element={<ProtectedRoute><DashboardHomePage /></ProtectedRoute>} />
        <Route path="/dashboard/expert" element={<ProtectedRoute><ExpertProfilePage /></ProtectedRoute>} />
        <Route path="/dashboard/services" element={<ProtectedRoute><ServicesPage /></ProtectedRoute>} />
        <Route path="/dashboard/organizations" element={<ProtectedRoute><OrganizationsPage /></ProtectedRoute>} />
        <Route path="/dashboard/requirements" element={<ProtectedRoute><RequirementsPage /></ProtectedRoute>} />
        <Route path="/dashboard/applications" element={<ProtectedRoute><ApplicationsPage /></ProtectedRoute>} />
        <Route path="/dashboard/invitations" element={<ProtectedRoute><InvitationsPage /></ProtectedRoute>} />
        <Route path="/dashboard/connections" element={<ProtectedRoute><ConnectionsPage /></ProtectedRoute>} />
        <Route path="/dashboard/notifications" element={<ProtectedRoute><NotificationsPage /></ProtectedRoute>} />
        <Route path="/dashboard/verifications" element={<ProtectedRoute><DocumentsVerificationPage /></ProtectedRoute>} />
        <Route path="/dashboard/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
        <Route path="/admin" element={<AdminRoute><AdminDashboardPage /></AdminRoute>} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
