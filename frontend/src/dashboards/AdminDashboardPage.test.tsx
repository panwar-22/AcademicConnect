import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { AdminDashboardPage } from "./AdminDashboardPage";

const mockDashboard = vi.fn();
const mockVerifications = vi.fn();
const mockClaimDocuments = vi.fn();
const mockOpenDownload = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: { id: "a1", full_name: "Admin", email: "admin@example.com", roles: ["PLATFORM_ADMIN"] },
    logout: vi.fn(),
  }),
}));

vi.mock("@/services/adminApi", () => ({
  adminApi: {
    dashboard: (...args: unknown[]) => mockDashboard(...args),
    verifications: (...args: unknown[]) => mockVerifications(...args),
    claimDocuments: (...args: unknown[]) => mockClaimDocuments(...args),
    decideVerification: vi.fn(),
    users: vi.fn().mockResolvedValue([]),
    requirements: vi.fn().mockResolvedValue([]),
    reports: vi.fn().mockResolvedValue([]),
    auditLogs: vi.fn().mockResolvedValue([]),
    updateUserStatus: vi.fn(),
    moderateRequirement: vi.fn(),
    updateReport: vi.fn(),
  },
}));

vi.mock("@/services/marketplaceApi", () => ({
  documentsApi: {
    openDownload: (...args: unknown[]) => mockOpenDownload(...args),
  },
}));

function renderAdmin() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AdminDashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AdminDashboardPage document viewer error handling", () => {
  beforeEach(() => {
    mockDashboard.mockReset().mockResolvedValue({
      total_users: 1,
      total_institutions: 1,
      total_communities: 0,
      total_experts: 0,
      pending_verifications: 1,
      published_requirements: 0,
      active_applications: 0,
      open_reports: 0,
    });
    mockVerifications.mockReset().mockResolvedValue([
      {
        id: "claim-1",
        claim_type: "INSTITUTION",
        status: "PENDING",
        evidence_summary: { note: "Uploaded registration proof" },
      },
    ]);
    mockClaimDocuments.mockReset();
    mockOpenDownload.mockReset();
  });

  it("shows safe error alert on load failure, retries cleanly, and handles download 403", async () => {
    const user = userEvent.setup();
    mockClaimDocuments
      .mockRejectedValueOnce(new ApiError(500, "secret_db_traceback"))
      .mockResolvedValueOnce([
        {
          id: "doc-1",
          original_filename: "reg.pdf",
          doc_purpose: "INSTITUTION_REG",
          scan_status: "PENDING",
        },
      ]);
    mockOpenDownload.mockRejectedValueOnce(
      new ApiError(403, "https://private-bucket/signed?X-Amz-Signature=LEAK"),
    );

    renderAdmin();
    await user.click(await screen.findByRole("button", { name: "Verifications" }));
    await user.click(await screen.findByRole("button", { name: "View docs" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Unable to load verification documents. Please try again.");
    expect(alert).not.toHaveTextContent("secret_db_traceback");

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("reg.pdf")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Download" }));
    await waitFor(() => {
      const dlAlert = screen.getByRole("alert");
      expect(dlAlert).toHaveTextContent("awaiting malware scanning");
      expect(dlAlert).not.toHaveTextContent("LEAK");
      expect(dlAlert).not.toHaveTextContent("private-bucket");
    });
  });
});
