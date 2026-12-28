import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, Plus, Search, X } from "lucide-react";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/apiClient";
import { taxonomyApi } from "@/services/marketplaceApi";
import type { Skill } from "@/types/api";

interface SkillAutocompletePickerProps {
  id: string;
  label: string;
  selectedIds: string[];
  onChange: (nextIds: string[]) => void;
  availableSkills?: Skill[];
  defaultCategoryId?: string | null;
}

function normalizeName(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, " ");
}

export function SkillAutocompletePicker({
  id,
  label,
  selectedIds,
  onChange,
  availableSkills = [],
  defaultCategoryId = null,
}: SkillAutocompletePickerProps) {
  const queryClient = useQueryClient();
  const [inputValue, setInputValue] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(inputValue.trim()), 180);
    return () => window.clearTimeout(timer);
  }, [inputValue]);

  const searchQuery = useQuery({
    queryKey: ["taxonomy", "skills", "search", debouncedQuery],
    queryFn: () => taxonomyApi.skills(debouncedQuery),
    enabled: debouncedQuery.length > 0,
  });

  const mySuggestionsQuery = useQuery({
    queryKey: ["taxonomy", "skills", "my-suggestions"],
    queryFn: taxonomyApi.mySuggestions,
  });

  const skillsById = useMemo(() => {
    const map = new Map<string, Skill>();
    for (const s of availableSkills) map.set(s.id, s);
    for (const s of searchQuery.data ?? []) map.set(s.id, s);
    return map;
  }, [availableSkills, searchQuery.data]);

  const trimmed = inputValue.trim().replace(/\s+/g, " ");
  const normalizedQuery = normalizeName(inputValue);

  const suggestions = useMemo(() => {
    const source = debouncedQuery.length > 0 ? (searchQuery.data ?? availableSkills) : availableSkills;
    const filtered = normalizedQuery
      ? source.filter((s) => normalizeName(s.name).includes(normalizedQuery))
      : source;
    return filtered.filter((s) => !selectedIds.includes(s.id)).slice(0, 10);
  }, [availableSkills, debouncedQuery, normalizedQuery, searchQuery.data, selectedIds]);

  const hasExactApprovedMatch = useMemo(() => {
    if (!normalizedQuery) return false;
    const all = [...availableSkills, ...(searchQuery.data ?? [])];
    return all.some((s) => normalizeName(s.name) === normalizedQuery);
  }, [availableSkills, normalizedQuery, searchQuery.data]);

  const suggestMutation = useMutation({
    mutationFn: (name: string) => taxonomyApi.suggestSkill(name, defaultCategoryId),
    onSuccess: async (created) => {
      setFeedback({
        kind: "success",
        text: `"${created.name}" submitted for admin approval. It will be selectable once approved.`,
      });
      setInputValue("");
      setDebouncedQuery("");
      setIsOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["taxonomy", "skills", "my-suggestions"] });
    },
    onError: (err) => {
      setFeedback({
        kind: "error",
        text: err instanceof ApiError ? err.message : "Could not submit skill suggestion.",
      });
    },
  });

  const addSkill = (skillId: string) => {
    if (!selectedIds.includes(skillId)) {
      onChange([...selectedIds, skillId]);
    }
    setInputValue("");
    setDebouncedQuery("");
    setFeedback(null);
  };

  const removeSkill = (skillId: string) => {
    onChange(selectedIds.filter((x) => x !== skillId));
  };

  const canSuggest = trimmed.length >= 2 && !hasExactApprovedMatch;
  const visibleMySuggestions = (mySuggestionsQuery.data ?? []).filter((s) => s.status !== "APPROVED");

  return (
    <div className="space-y-2.5">
      <Label htmlFor={id}>{label}</Label>

      {selectedIds.length > 0 && (
        <div className="flex flex-wrap gap-1.5" aria-label="Selected skills">
          {selectedIds.map((skillId) => {
            const skill = skillsById.get(skillId);
            const displayName = skill?.name ?? "Selected skill";
            return (
              <span
                key={skillId}
                className="inline-flex items-center gap-1 rounded-full border border-emerald-600 bg-emerald-600 px-3 py-1 text-xs font-medium text-white"
              >
                {displayName}
                <button
                  type="button"
                  aria-label={`Remove ${displayName}`}
                  onClick={() => removeSkill(skillId)}
                  className="rounded-full p-0.5 hover:bg-emerald-700"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            );
          })}
        </div>
      )}

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
        <input
          id={id}
          type="text"
          value={inputValue}
          role="combobox"
          aria-expanded={isOpen}
          aria-autocomplete="list"
          placeholder="Search approved skills or suggest a new one…"
          onFocus={() => setIsOpen(true)}
          onBlur={() => window.setTimeout(() => setIsOpen(false), 150)}
          onChange={(e) => {
            setInputValue(e.target.value);
            setIsOpen(true);
            setFeedback(null);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setIsOpen(false);
            } else if (e.key === "Enter" && suggestions.length > 0) {
              e.preventDefault();
              addSkill(suggestions[0].id);
            }
          }}
          className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-slate-900 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
        />

        {isOpen && (suggestions.length > 0 || canSuggest || searchQuery.isFetching) && (
          <div
            role="listbox"
            className="absolute z-20 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
          >
            {searchQuery.isFetching && (
              <div className="px-3 py-2 text-xs text-slate-500">Searching skills…</div>
            )}
            {suggestions.map((skill) => (
              <button
                key={skill.id}
                type="button"
                role="option"
                aria-selected={false}
                onMouseDown={(e) => {
                  e.preventDefault();
                  addSkill(skill.id);
                }}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-sm text-slate-800 hover:bg-slate-50"
              >
                <span>{skill.name}</span>
                <span className="text-[11px] text-slate-400">Select</span>
              </button>
            ))}
            {canSuggest && (
              <button
                type="button"
                disabled={suggestMutation.isPending}
                onMouseDown={(e) => {
                  e.preventDefault();
                  suggestMutation.mutate(trimmed);
                }}
                className="flex w-full items-center gap-2 border-t border-slate-100 px-3 py-2 text-left text-sm font-medium text-navy-800 hover:bg-slate-50 disabled:opacity-60"
              >
                <Plus className="h-4 w-4 shrink-0" />
                {suggestMutation.isPending
                  ? `Submitting "${trimmed}"…`
                  : `Add new skill: "${trimmed}" (submit for admin approval)`}
              </button>
            )}
          </div>
        )}
      </div>

      {feedback && (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={
            feedback.kind === "success"
              ? "flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800"
              : "rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
          }
        >
          {feedback.kind === "success" && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
          <span>{feedback.text}</span>
        </div>
      )}

      {visibleMySuggestions.length > 0 && (
        <div className="space-y-1 pt-1">
          <p className="text-[11px] font-medium text-slate-500">Your skill suggestions</p>
          <div className="flex flex-wrap gap-1.5">
            {visibleMySuggestions.map((s) => (
              <span
                key={s.id}
                title={s.review_note ?? undefined}
                className={
                  s.status === "PENDING"
                    ? "inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800"
                    : "inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-[11px] font-medium text-red-700"
                }
              >
                <Clock className="h-3 w-3" />
                {s.name} · {s.status}
                {s.status === "REJECTED" && s.review_note ? ` (${s.review_note})` : ""}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
