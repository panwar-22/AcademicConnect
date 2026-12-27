import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OrganizationsPage } from "./OrganizationsPage";

const mockMine = vi.fn();
const mockMembers = vi.fn();
const mockAddMember = vi.fn();
const mockUpdateMember = vi.fn();
const mockRemoveMember = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "owner@example.com", roles: ["INSTITUTION"] },
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

vi.mock("@/services/marketplaceApi", () => ({
  organizationsApi: {
    mine: (...args: unknown[]) => mockMine(...args),
    members: (...args: unknown[]) => mockMembers(...args),
    addMember: (...args: unknown[]) => mockAddMember(...args),
    updateMember: (...args: unknown[]) => mockUpdateMember(...args),
    removeMember: (...args: unknown[]) => mockRemoveMember(...args),
    create: vi.fn(),
  },
}));

describe("OrganizationsPage member management", () => {
  beforeEach(() => {
    mockMine.mockReset().mockResolvedValue([
      {
        id: "org-1",
        org_kind: "INSTITUTION",
        org_type: "University",
        name: "Bhopal Tech University",
        city: "Bhopal",
        state: "MP",
        my_member_role: "OWNER",
        verification_claims: [],
      },
    ]);
    mockMembers.mockReset().mockResolvedValue([
      {
        id: "m-1",
        full_name: "Dean Owner",
        email: "owner@example.com",
        member_role: "OWNER",
        status: "ACTIVE",
      },
    ]);
    mockAddMember.mockReset().mockResolvedValue({ id: "m-2" });
    mockUpdateMember.mockReset().mockResolvedValue({ id: "m-1", member_role: "ADMIN" });
    mockRemoveMember.mockReset().mockResolvedValue({ message: "Member removed." });
  });

  it("lets OWNER expand members and add a registered colleague with role", async () => {
    const user = userEvent.setup();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <OrganizationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Manage members" }));
    expect(await screen.findByText("Dean Owner")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Add registered member by email"), "coord@example.com");
    await user.selectOptions(screen.getByLabelText("Role"), "ADMIN");
    await user.click(screen.getByRole("button", { name: "Add member" }));

    await waitFor(() => {
      expect(mockAddMember).toHaveBeenCalledWith("org-1", "coord@example.com", "ADMIN");
    });
    expect(await screen.findByText("Member added to organization.")).toBeInTheDocument();
  });

  it("lets OWNER change a member role and remove a member", async () => {
    const user = userEvent.setup();
    mockMembers.mockResolvedValue([
      {
        id: "m-1",
        full_name: "Dean Owner",
        email: "owner@example.com",
        member_role: "OWNER",
        status: "ACTIVE",
      },
      {
        id: "m-2",
        full_name: "Staff One",
        email: "staff@example.com",
        member_role: "MEMBER",
        status: "ACTIVE",
      },
    ]);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <OrganizationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Manage members" }));
    await user.selectOptions(await screen.findByLabelText("Role for Staff One"), "ADMIN");
    await waitFor(() => {
      expect(mockUpdateMember).toHaveBeenCalledWith("org-1", "m-2", "ADMIN");
    });

    const removeButtons = screen.getAllByRole("button", { name: "Remove" });
    await user.click(removeButtons[1]);
    await waitFor(() => {
      expect(mockRemoveMember).toHaveBeenCalledWith("org-1", "m-2");
    });
  });

  it("hides OWNER and ADMIN role options from an ADMIN actor", async () => {
    const user = userEvent.setup();
    mockMine.mockResolvedValue([
      {
        id: "org-1",
        org_kind: "INSTITUTION",
        org_type: "University",
        name: "Bhopal Tech University",
        city: "Bhopal",
        state: "MP",
        my_member_role: "ADMIN",
        verification_claims: [],
      },
    ]);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <OrganizationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Manage members" }));
    const roleSelect = screen.getByLabelText("Role");
    expect(roleSelect).not.toHaveTextContent("Owner");
    expect(roleSelect).not.toHaveTextContent("Admin");
    expect(screen.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
  });
});
