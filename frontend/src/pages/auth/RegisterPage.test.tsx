import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { RegisterPage } from "./RegisterPage";

const mockRegister = vi.fn();
const mockFetchApiHealth = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ register: mockRegister }),
}));

vi.mock("@/services/apiClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/apiClient")>();
  return {
    ...actual,
    fetchApiHealth: (...args: unknown[]) => mockFetchApiHealth(...args),
  };
});

function renderRegister() {
  return render(
    <MemoryRouter>
      <RegisterPage />
    </MemoryRouter>,
  );
}

describe("RegisterPage", () => {
  beforeEach(() => {
    mockRegister.mockReset();
    mockFetchApiHealth.mockReset().mockResolvedValue({
      status: "ok",
      service: "AcademicConnect API",
      environment: "development",
      version: "0.1.0",
      registration_enabled: true,
    });
  });

  it("shows closed-registration banner with email-disabled note when both are disabled", async () => {
    mockFetchApiHealth.mockResolvedValueOnce({
      status: "ok",
      service: "AcademicConnect API",
      environment: "staging",
      version: "0.1.0",
      registration_enabled: false,
      email_enabled: false,
    });
    renderRegister();

    expect(
      await screen.findByRole("heading", { name: "Registration is currently closed" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Email delivery is also disabled in this staging environment/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Go to Sign in/i })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("button", { name: "Create account" })).not.toBeInTheDocument();
  });

  it("shows honest account-created message when email delivery is disabled", async () => {
    const user = userEvent.setup();
    mockFetchApiHealth.mockResolvedValueOnce({
      status: "ok",
      service: "AcademicConnect API",
      environment: "staging",
      version: "0.1.0",
      registration_enabled: true,
      email_enabled: false,
    });
    mockRegister.mockResolvedValueOnce({ email: "tester@example.com" });
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Test User");
    await user.type(screen.getByLabelText("Email address"), "tester@example.com");
    await user.type(screen.getByLabelText("Password", { exact: true }), "StrongPass123");
    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "Account created" })).toBeInTheDocument();
    expect(screen.getByText(/no verification email was sent/i)).toBeInTheDocument();
    expect(screen.queryByText(/We sent a verification link/i)).not.toBeInTheDocument();
  });

  it("shows empty password error and skips API call", async () => {
    const user = userEvent.setup();
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "asha@example.com");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Password is required.")).toBeInTheDocument();
    expect(screen.getByText("Please accept the Terms of Service.")).toBeInTheDocument();
    expect(screen.getByText("Please accept the Privacy Policy.")).toBeInTheDocument();
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("displays ALL password validation rules simultaneously without overwriting", async () => {
    const user = userEvent.setup();
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "asha@example.com");
    await user.type(screen.getByLabelText("Password", { exact: true }), "weak");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Use at least 8 characters.");
    expect(alert).toHaveTextContent("Include at least one letter and one number.");
    expect(screen.getByLabelText("Password", { exact: true })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("rejects letter-only, number-only, and overlong (>128) passwords", async () => {
    const user = userEvent.setup();
    renderRegister();
    const pwInput = screen.getByLabelText("Password", { exact: true });
    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "asha@example.com");

    await user.type(pwInput, "onlyletters");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Include at least one letter and one number.",
    );

    await user.clear(pwInput);
    await user.type(pwInput, "123456789");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Include at least one letter and one number.",
    );

    await user.clear(pwInput);
    await user.type(pwInput, `${"a".repeat(128)}1`);
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Use at most 128 characters.");
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("allows selecting Institution role and displays email verification prompt on success", async () => {
    const user = userEvent.setup();
    mockRegister.mockResolvedValueOnce({ email: "dean@example.com" });
    renderRegister();

    await user.click(screen.getByRole("button", { name: /Institution/i }));
    await user.type(screen.getByLabelText("Full name"), "Prof. Vikram");
    await user.type(screen.getByLabelText("Email address"), "dean@example.com");
    await user.type(screen.getByLabelText("Password", { exact: true }), "StrongPass123");
    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    await user.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(mockRegister).toHaveBeenCalledWith(
        expect.objectContaining({
          full_name: "Prof. Vikram",
          email: "dean@example.com",
          initial_role: "INSTITUTION",
          accept_terms: true,
          accept_privacy_policy: true,
        }),
      );
    });
    expect(await screen.findByRole("heading", { name: "Verify your email" })).toBeInTheDocument();
    expect(screen.getByText("dean@example.com")).toBeInTheDocument();
  });

  it("displays API conflict errors on duplicate email", async () => {
    const user = userEvent.setup();
    mockRegister.mockRejectedValueOnce(new ApiError(409, "An account with this email already exists."));
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "dup@example.com");
    await user.type(screen.getByLabelText("Password", { exact: true }), "StrongPass123");
    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("An account with this email already exists."),
    ).toBeInTheDocument();
  });
});
