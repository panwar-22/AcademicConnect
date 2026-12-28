import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { AdminDashboardPage } from "./AdminDashboardPage";

const mockDashboard = vi.fn();
const mockJobsSummary = vi.fn();
const mockVerifications = vi.fn();
const mockClaimDocuments = vi.fn();
const mockOpenDownload = vi.fn();
const mockUsers = vi.fn();
const mockUpdateUserStatus = vi.fn();
const mockAdminSkills = vi.fn();
const mockReviewSkill = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: { id: "a1", full_name: "Admin", email: "admin@example.com", roles: ["PLATFORM_ADMIN"] },
    logout: vi.fn(),
  }),
}));

vi.mock("@/services/adminApi", () => ({
  adminApi: {
    dashboard: (...args: unknown[]) => mockDashboard(...args),
    jobsSummary: (...args: unknown[]) => mockJobsSummary(...args),
    verifications: (...args: unknown[]) => mockVerifications(...args),
    claimDocuments: (...args: unknown[]) => mockClaimDocuments(...args),
    decideVerification: vi.fn(),
    users: (...args: unknown[]) => mockUsers(...args),
    requirements: vi.fn().mockResolvedValue([]),
    reports: vi.fn().mockResolvedValue([]),
    auditLogs: vi.fn().mockResolvedValue([]),
    updateUserStatus: (...args: unknown[]) => mockUpdateUserStatus(...args),
    skills: (...args: unknown[]) => mockAdminSkills(...args),
    reviewSkill: (...args: unknown[]) => mockReviewSkill(...args),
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
    mockJobsSummary.mockReset().mockResolvedValue({
      email_outbox: { PENDING: 2, FAILED: 1, DEAD_LETTER: 0, SENT: 9 },
      pending_orphan_deletes: 0,
    });
    mockUsers.mockReset().mockResolvedValue([
      {
        id: "u-1",
        full_name: "Alice Expert",
        email: "alice@example.com",
        roles: ["EXPERT"],
        suspended_at: null,
      },
      {
        id: "u-2",
        full_name: "Bob College",
        email: "bob@example.com",
        roles: ["INSTITUTION"],
        suspended_at: null,
      },
    ]);
    mockUpdateUserStatus.mockReset().mockResolvedValue({});
    mockClaimDocuments.mockReset();
    mockOpenDownload.mockReset();
  });

  it("shows background job health summary and requires confirmation before suspending a user", async () => {
    const user = userEvent.setup();
    renderAdmin();

    expect(await screen.findByText("Background Jobs & Outbox Health")).toBeInTheDocument();
    expect(await screen.findByText("Outbox Sent")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Users" }));
    expect(await screen.findByText("Alice Expert")).toBeInTheDocument();
    expect(screen.getByText("Bob College")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Search users/i), "alice");
    expect(screen.getByText("Alice Expert")).toBeInTheDocument();
    expect(screen.queryByText("Bob College")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Suspend" }));
    expect(mockUpdateUserStatus).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Suspension reason"), "Policy violation");
    await user.click(screen.getByRole("button", { name: "Confirm Suspend" }));
    await waitFor(() => {
      expect(mockUpdateUserStatus).toHaveBeenCalledWith("u-1", "SUSPEND", "Policy violation");
    });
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

  it("lets admin approve or reject pending custom skill suggestions with review note", async () => {
    const user = userEvent.setup();
    mockAdminSkills.mockReset().mockResolvedValue([
      {
        id: "sk-1",
        name: "Quantum Computing",
        normalized_name: "quantum computing",
        slug: "quantum-computing",
        category_id: null,
        status: "PENDING",
        is_active: false,
        suggested_by_user_id: "u1",
        reviewed_by_user_id: null,
        reviewed_at: null,
        review_note: null,
        created_at: new Date().toISOString(),
      },
    ]);
    mockReviewSkill.mockReset().mockResolvedValue({
      id: "sk-1",
      status: "APPROVED",
      is_active: true,
    });

    renderAdmin();
    await user.click(await screen.findByRole("button", { name: "Skills" }));
    expect(await screen.findByText("Quantum Computing")).toBeInTheDocument();

    await user.type(
      screen.getByLabelText("Review note for Quantum Computing"),
      "Valid academic domain",
    );
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(mockReviewSkill).toHaveBeenCalledWith("sk-1", {
        status: "APPROVED",
        review_note: "Valid academic domain",
      });
    });

    await user.click(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => {
      expect(mockReviewSkill).toHaveBeenCalledWith("sk-1", {
        status: "REJECTED",
        review_note: "Valid academic domain",
      });
    });
  });
});
