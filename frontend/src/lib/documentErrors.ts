import { ApiError } from "@/services/apiClient";

export function safeDocumentErrorMessage(err: unknown, action: "load" | "download"): string {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      return "Your session expired. Please sign in again.";
    }
    if (err.status === 403) {
      return action === "load"
        ? "You do not have permission to view these verification documents."
        : "This document cannot be downloaded right now. It may be awaiting malware scanning, quarantined, or restricted.";
    }
    if (err.status === 404) {
      return action === "load"
        ? "This verification claim or its documents are no longer available."
        : "This document is unavailable or has been removed.";
    }
    if (err.status === 410) {
      return "This download link has expired. Please try downloading again.";
    }
  }
  return action === "load"
    ? "Unable to load verification documents. Please try again."
    : "Unable to download this document. Please try again.";
}
