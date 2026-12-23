import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { RegisterPage } from "./RegisterPage";

const mockRegister = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ register: mockRegister }),
}));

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
  });

  it("enforces password strength and consent checkboxes before submitting", async () => {
    const user = userEvent.setup();
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "asha@example.com");
    await user.type(screen.getByLabelText("Password"), "weak");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("Include at least one letter and one number."),
    ).toBeInTheDocument();
    expect(screen.getByText("Please accept the Terms of Service.")).toBeInTheDocument();
    expect(screen.getByText("Please accept the Privacy Policy.")).toBeInTheDocument();
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("allows selecting Institution role and displays email verification prompt on success", async () => {
    const user = userEvent.setup();
    mockRegister.mockResolvedValueOnce({ email: "dean@example.com" });
    renderRegister();

    await user.click(screen.getByRole("button", { name: /Institution/i }));
    await user.type(screen.getByLabelText("Full name"), "Prof. Vikram");
    await user.type(screen.getByLabelText("Email address"), "dean@example.com");
    await user.type(screen.getByLabelText("Password"), "StrongPass123");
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
    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    expect(screen.getByText("dean@example.com")).toBeInTheDocument();
  });

  it("displays API conflict errors on duplicate email", async () => {
    const user = userEvent.setup();
    mockRegister.mockRejectedValueOnce(new ApiError(409, "An account with this email already exists."));
    renderRegister();

    await user.type(screen.getByLabelText("Full name"), "Dr. Asha Rao");
    await user.type(screen.getByLabelText("Email address"), "dup@example.com");
    await user.type(screen.getByLabelText("Password"), "StrongPass123");
    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("An account with this email already exists."),
    ).toBeInTheDocument();
  });
});
