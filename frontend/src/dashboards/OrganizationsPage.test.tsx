import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OrganizationsPage } from "./OrganizationsPage";

const mockMine = vi.fn();
const mockMembers = vi.fn();
const mockAddMember = vi.fn();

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
});
