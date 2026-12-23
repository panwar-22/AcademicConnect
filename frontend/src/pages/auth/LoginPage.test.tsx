import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { LoginPage } from "./LoginPage";

const mockLogin = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ login: mockLogin }),
}));

function renderLogin(initialEntry: string | { pathname: string; state?: { from: string } } = "/login") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dashboard" element={<div>Dashboard Target</div>} />
        <Route path="/dashboard/applications" element={<div>Applications Target</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  beforeEach(() => {
    mockLogin.mockReset();
  });

  it("shows validation errors and skips API call for invalid input", async () => {
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
    expect(mockLogin).not.toHaveBeenCalled();
  });

  it("submits valid credentials and redirects to state.from", async () => {
    const user = userEvent.setup();
    mockLogin.mockResolvedValueOnce({ id: "u1" });
    renderLogin({ pathname: "/login", state: { from: "/dashboard/applications" } });

    await user.type(screen.getByLabelText("Email address"), "expert@example.com");
    await user.type(screen.getByLabelText("Password"), "StrongPassword123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith({
        email: "expert@example.com",
        password: "StrongPassword123",
      });
    });
    expect(await screen.findByText("Applications Target")).toBeInTheDocument();
  });

  it("renders server error messages safely when login fails", async () => {
    const user = userEvent.setup();
    mockLogin.mockRejectedValueOnce(new ApiError(401, "Invalid email or password."));
    renderLogin();

    await user.type(screen.getByLabelText("Email address"), "expert@example.com");
    await user.type(screen.getByLabelText("Password"), "WrongPass123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Invalid email or password.")).toBeInTheDocument();
  });
});
