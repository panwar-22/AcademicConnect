import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminRoute } from "./AdminRoute";
import { ProtectedRoute } from "./ProtectedRoute";

const authState = {
  user: null as null | { roles: string[] },
  isAuthenticated: false,
  isLoading: false,
};

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => authState,
}));

describe("Route guards", () => {
  beforeEach(() => {
    authState.user = null;
    authState.isAuthenticated = false;
    authState.isLoading = false;
  });

  it("ProtectedRoute shows loading, redirects guests to /login, and renders content for signed-in users", () => {
    const renderProtected = () =>
      render(
        <MemoryRouter initialEntries={["/dashboard"]}>
          <Routes>
            <Route path="/login" element={<div>Login Page</div>} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <div>Private Dashboard</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>,
      );

    authState.isLoading = true;
    const first = renderProtected();
    expect(screen.getByText("Checking session…")).toBeInTheDocument();
    first.unmount();

    authState.isLoading = false;
    authState.isAuthenticated = false;
    const second = renderProtected();
    expect(screen.getByText("Login Page")).toBeInTheDocument();
    second.unmount();

    authState.isAuthenticated = true;
    authState.user = { roles: ["EXPERT"] };
    renderProtected();
    expect(screen.getByText("Private Dashboard")).toBeInTheDocument();
  });

  it("AdminRoute blocks non-admins and allows PLATFORM_ADMIN", () => {
    authState.isAuthenticated = true;
    authState.user = { roles: ["EXPERT"] };
    const { rerender } = render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <div>Admin Console</div>
              </AdminRoute>
            }
          />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("Access Restricted")).toBeInTheDocument();
    expect(screen.queryByText("Admin Console")).not.toBeInTheDocument();

    authState.user = { roles: ["PLATFORM_ADMIN"] };
    rerender(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <div>Admin Console</div>
              </AdminRoute>
            }
          />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("Admin Console")).toBeInTheDocument();
  });
});
