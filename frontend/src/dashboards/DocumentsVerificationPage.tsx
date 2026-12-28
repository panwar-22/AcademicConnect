import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Download,
  FileUp,
  Lock,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, fetchApiHealth } from "@/services/apiClient";
import {
  documentsApi,
  expertsApi,
  organizationsApi,
  verificationsApi,
} from "@/services/marketplaceApi";
import type { DocumentPurpose } from "@/types/api";

export function DocumentsVerificationPage() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [purpose, setPurpose] = useState<DocumentPurpose>("CV");
  const [file, setFile] = useState<File | null>(null);
  const [claimType, setClaimType] = useState<
    "IDENTITY" | "QUALIFICATION" | "AFFILIATION" | "INSTITUTION" | "COMMUNITY"
  >("QUALIFICATION");
  const [selectedDocId, setSelectedDocId] = useState("");
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [note, setNote] = useState("");

  const healthQuery = useQuery({
    queryKey: ["system", "health"],
    queryFn: fetchApiHealth,
    staleTime: 60_000,
    retry: false,
  });
  const storageDisabled = healthQuery.data?.storage_enabled === false;
  const docsQuery = useQuery({ queryKey: ["documents", "me"], queryFn: documentsApi.mine });
  const claimsQuery = useQuery({
    queryKey: ["verifications", "me"],
    queryFn: verificationsApi.mine,
  });
  const expertQuery = useQuery({
    queryKey: ["expert", "me"],
    queryFn: expertsApi.me,
    retry: false,
  });
  const orgsQuery = useQuery({
    queryKey: ["organizations", "me"],
    queryFn: organizationsApi.mine,
  });

  const uploadMutation = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Choose a file first.");
      const isOrgDoc = purpose === "INSTITUTION_REG" || purpose === "COMMUNITY_REG";
      return documentsApi.upload({
        file,
        purpose,
        expertProfileId: !isOrgDoc ? expertQuery.data?.id : undefined,
        organizationId: isOrgDoc ? selectedOrgId || undefined : undefined,
      });
    },
    onSuccess: async () => {
      setError(null);
      setMessage(
        "Document stored privately. Uploading alone does not verify a claim — submit a claim below for review.",
      );
      setFile(null);
      await queryClient.invalidateQueries({ queryKey: ["documents", "me"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : err.message);
    },
  });

  const submitClaimMutation = useMutation({
    mutationFn: () => {
      const isOrgClaim = claimType === "INSTITUTION" || claimType === "COMMUNITY";
      return verificationsApi.submit({
        claim_type: claimType,
        expert_profile_id: !isOrgClaim ? expertQuery.data?.id : undefined,
        organization_id: isOrgClaim ? selectedOrgId || undefined : undefined,
        document_ids: [selectedDocId],
        evidence_note: note.trim() || undefined,
      });
    },
    onSuccess: async () => {
      setError(null);
      setMessage("Verification claim submitted with status PENDING.");
      setSelectedDocId("");
      setNote("");
      await queryClient.invalidateQueries({ queryKey: ["verifications", "me"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : "Failed to submit claim.");
    },
  });

  const deleteDocMutation = useMutation({
    mutationFn: (id: string) => documentsApi.remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents", "me"] }),
  });

  return (
    <DashboardLayout
      title="Documents & Verification Claims"
      subtitle="All CVs, certificates, and registration proofs are stored privately and served only to authorized users."
    >
      <div className="space-y-6">
        {storageDisabled && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <p className="font-medium">Document storage is currently disabled</p>
              <p className="mt-0.5 text-xs text-amber-800">
                Private document uploads and downloads are turned off in this environment (HTTP
                503) until private cloud storage and malware scanning are configured. Verification
                claims that require supporting documents cannot be submitted right now.
              </p>
            </div>
          </div>
        )}
        {message && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2">
            <FileUp className="h-5 w-5 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">
              Upload Private Document
            </h2>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Validated by real file signature (magic bytes), extension, and size cap (CV ≤ 5 MB PDF; verification docs ≤ 10 MB PDF/PNG/JPEG).
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              uploadMutation.mutate();
            }}
            className="mt-4 grid gap-4 md:grid-cols-2"
          >
            <div className="space-y-1.5">
              <Label htmlFor="docPurpose">Document purpose</Label>
              <select
                id="docPurpose"
                value={purpose}
                onChange={(e) => setPurpose(e.target.value as DocumentPurpose)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="CV">CV (PDF)</option>
                <option value="DEGREE">Degree / Qualification</option>
                <option value="AFFILIATION_LETTER">Affiliation Letter</option>
                <option value="ID_PROOF">Identity Proof</option>
                <option value="INSTITUTION_REG">Institution Registration</option>
                <option value="COMMUNITY_REG">Community Registration</option>
              </select>
            </div>

            {(purpose === "INSTITUTION_REG" || purpose === "COMMUNITY_REG") && (
              <div className="space-y-1.5">
                <Label htmlFor="orgSelect">Organization</Label>
                <select
                  id="orgSelect"
                  value={selectedOrgId}
                  onChange={(e) => setSelectedOrgId(e.target.value)}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  <option value="">Select organization…</option>
                  {(orgsQuery.data ?? []).map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name} ({o.org_kind})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="docFile">File</Label>
              <Input
                id="docFile"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                disabled={storageDisabled}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>

            <div>
              <Button
                type="submit"
                disabled={storageDisabled || !file || uploadMutation.isPending}
              >
                {uploadMutation.isPending ? "Uploading…" : "Upload privately"}
              </Button>
            </div>
          </form>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-navy-800" />
            <h2 className="text-base font-semibold text-navy-900">
              My Private Documents
            </h2>
          </div>
          <div className="mt-4 space-y-2.5">
            {(docsQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-slate-500">No documents uploaded yet.</p>
            ) : (
              (docsQuery.data ?? []).map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 px-4 py-3 text-sm"
                >
                  <div>
                    <p className="font-medium text-navy-900">
                      {doc.original_filename}
                    </p>
                    <p className="text-xs text-slate-500">
                      {doc.doc_purpose} · {(doc.size_bytes / 1024).toFixed(1)} KB ·{" "}
                      {doc.mime_type}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => documentsApi.download(doc)}
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => deleteDocMutation.mutate(doc.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                    </Button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-navy-900">
            Submit Verification Claim
          </h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitClaimMutation.mutate();
            }}
            className="mt-4 grid gap-4 md:grid-cols-2"
          >
            <div className="space-y-1.5">
              <Label htmlFor="claimType">Claim type</Label>
              <select
                id="claimType"
                value={claimType}
                onChange={(e) =>
                  setClaimType(
                    e.target.value as
                      | "IDENTITY"
                      | "QUALIFICATION"
                      | "AFFILIATION"
                      | "INSTITUTION"
                      | "COMMUNITY",
                  )
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="QUALIFICATION">Qualification (Expert)</option>
                <option value="AFFILIATION">Affiliation (Expert)</option>
                <option value="IDENTITY">Identity (Expert)</option>
                <option value="INSTITUTION">Institution Verification</option>
                <option value="COMMUNITY">Community Verification</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="claimDoc">Supporting document</Label>
              <select
                id="claimDoc"
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Choose uploaded document…</option>
                {(docsQuery.data ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.original_filename} ({d.doc_purpose})
                  </option>
                ))}
              </select>
            </div>

            {(claimType === "INSTITUTION" || claimType === "COMMUNITY") && (
              <div className="space-y-1.5 md:col-span-2">
                <Label htmlFor="claimOrg">Organization</Label>
                <select
                  id="claimOrg"
                  value={selectedOrgId}
                  onChange={(e) => setSelectedOrgId(e.target.value)}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  <option value="">Select organization…</option>
                  {(orgsQuery.data ?? []).map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name} ({o.org_kind})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="claimNote">Note for reviewer (optional)</Label>
              <Input
                id="claimNote"
                placeholder="e.g., M.Tech degree issued by..."
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </div>

            <div>
              <Button
                type="submit"
                disabled={!selectedDocId || submitClaimMutation.isPending}
              >
                {submitClaimMutation.isPending ? "Submitting…" : "Submit claim"}
              </Button>
            </div>
          </form>

          <div className="mt-6 border-t border-slate-100 pt-4">
            <h3 className="mb-3 text-sm font-semibold text-navy-900">
              Submitted Claims
            </h3>
            <div className="space-y-2">
              {(claimsQuery.data ?? []).map((c) => (
                <div
                  key={c.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm"
                >
                  <span className="font-medium text-slate-800">
                    {c.claim_type}
                  </span>
                  <VerificationBadge status={c.status} />
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    </DashboardLayout>
  );
}
