import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/apiClient";
import { SkillAutocompletePicker } from "./SkillAutocompletePicker";

const mockSkills = vi.fn();
const mockSuggestSkill = vi.fn();
const mockMySuggestions = vi.fn();

vi.mock("@/services/marketplaceApi", () => ({
  taxonomyApi: {
    skills: (...args: unknown[]) => mockSkills(...args),
    suggestSkill: (...args: unknown[]) => mockSuggestSkill(...args),
    mySuggestions: (...args: unknown[]) => mockMySuggestions(...args),
  },
}));

const INITIAL_SKILLS = [
  { id: "s1", name: "Python", slug: "python", category_id: null },
  { id: "s2", name: "Machine Learning", slug: "machine-learning", category_id: null },
];

function Harness() {
  const [selected, setSelected] = useState<string[]>([]);
  return (
    <SkillAutocompletePicker
      id="skills-input"
      label="Skills"
      selectedIds={selected}
      onChange={setSelected}
      availableSkills={INITIAL_SKILLS}
    />
  );
}

function renderPicker() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <Harness />
    </QueryClientProvider>,
  );
}

describe("SkillAutocompletePicker", () => {
  beforeEach(() => {
    mockSkills.mockReset().mockImplementation(async (q?: string) => {
      if (!q) return INITIAL_SKILLS;
      return INITIAL_SKILLS.filter((s) => s.name.toLowerCase().includes(q.toLowerCase()));
    });
    mockSuggestSkill.mockReset().mockResolvedValue({
      id: "s-new",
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
    });
    mockMySuggestions.mockReset().mockResolvedValue([]);
  });

  it("searches existing skills, selects multiple, removes a chip, and hides suggest on exact match", async () => {
    const user = userEvent.setup();
    renderPicker();

    const input = screen.getByLabelText("Skills");
    await user.click(input);
    await user.type(input, "Python");

    expect(await screen.findByRole("option", { name: /Python/i })).toBeInTheDocument();
    // Exact approved match exists -> suggest button must NOT appear
    expect(screen.queryByRole("button", { name: /Add new skill/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("option", { name: /Python/i }));
    expect(screen.getByRole("button", { name: "Remove Python" })).toBeInTheDocument();

    await user.type(input, "Machine");
    await user.click(await screen.findByRole("option", { name: /Machine Learning/i }));
    expect(screen.getByRole("button", { name: "Remove Machine Learning" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Remove Python" }));
    expect(screen.queryByRole("button", { name: "Remove Python" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Machine Learning" })).toBeInTheDocument();
  });

  it("submits a new skill suggestion for admin approval without attaching it to selection", async () => {
    const user = userEvent.setup();
    renderPicker();

    const input = screen.getByLabelText("Skills");
    await user.click(input);
    await user.type(input, "Quantum Computing");

    const addBtn = await screen.findByRole("button", {
      name: /Add new skill: "Quantum Computing"/i,
    });
    await user.click(addBtn);

    await waitFor(() => {
      expect(mockSuggestSkill).toHaveBeenCalledWith("Quantum Computing", null);
    });
    expect(
      await screen.findByText(/submitted for admin approval/i),
    ).toBeInTheDocument();
    // Pending suggestion must NOT be auto-selected as an approved chip
    expect(screen.queryByRole("button", { name: /Remove Quantum Computing/i })).not.toBeInTheDocument();
  });

  it("shows API conflict error cleanly when suggesting a duplicate skill", async () => {
    mockSuggestSkill.mockRejectedValueOnce(
      new ApiError(409, "This skill suggestion is already pending admin review.", "HTTP_409"),
    );
    const user = userEvent.setup();
    renderPicker();

    const input = screen.getByLabelText("Skills");
    await user.click(input);
    await user.type(input, "Edge AI");
    await user.click(await screen.findByRole("button", { name: /Add new skill: "Edge AI"/i }));

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent("This skill suggestion is already pending admin review.");
  });
});
