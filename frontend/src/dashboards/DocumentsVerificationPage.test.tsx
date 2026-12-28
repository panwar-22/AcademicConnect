import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DocumentsVerificationPage } from "./DocumentsVerificationPage";

const mockFetchApiHealth = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: {
      id: "u-1",
      email: "owner@example.com",
      full_name: "Test Owner",
      is_email_verified: true,
      roles: ["INSTITUTION"],
      verification_claims: [],
      created_at: "2026-01-01T00:00:00Z",
    },
    logout: vi.fn(),
  }),
}));

vi.mock("@/services/apiClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/apiClient")>();
  return {
    ...actual,
    fetchApiHealth: (...args: unknown[]) => mockFetchApiHealth(...args),
  };
});

vi.mock("@/services/marketplaceApi", () => ({
  documentsApi: {
    mine: vi.fn().mockResolvedValue([]),
    upload: vi.fn(),
    download: vi.fn(),
    remove: vi.fn(),
  },
  verificationsApi: {
    mine: vi.fn().mockResolvedValue([]),
    submit: vi.fn(),
  },
  expertsApi: {
    me: vi.fn().mockResolvedValue(null),
  },
  organizationsApi: {
    mine: vi.fn().mockResolvedValue([]),
  },
}));

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DocumentsVerificationPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DocumentsVerificationPage", () => {
  beforeEach(() => {
    mockFetchApiHealth.mockReset();
  });

  it("shows upfront storage-disabled banner and disables file upload when storage_enabled=false", async () => {
    mockFetchApiHealth.mockResolvedValue({
      status: "ok",
      service: "AcademicConnect API",
      environment: "staging",
      version: "0.1.0",
      registration_enabled: false,
      email_enabled: false,
      storage_enabled: false,
    });
    renderPage();

    expect(
      await screen.findByText("Document storage is currently disabled"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("File")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Upload privately" })).toBeDisabled();
  });

  it("enables file input and hides banner when storage_enabled=true", async () => {
    mockFetchApiHealth.mockResolvedValue({
      status: "ok",
      service: "AcademicConnect API",
      environment: "development",
      version: "0.1.0",
      registration_enabled: true,
      email_enabled: true,
      storage_enabled: true,
    });
    renderPage();

    expect(await screen.findByLabelText("File")).not.toBeDisabled();
    expect(screen.queryByText("Document storage is currently disabled")).not.toBeInTheDocument();
  });
});
