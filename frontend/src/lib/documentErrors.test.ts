import { describe, expect, it } from "vitest";
import { ApiError } from "@/services/apiClient";
import { safeDocumentErrorMessage } from "./documentErrors";

describe("safeDocumentErrorMessage", () => {
  it("maps HTTP errors to safe user-facing messages without leaking backend details", () => {
    const secretUrl = "https://bucket.example.com/private/key.pdf?X-Amz-Signature=SECRET";

    const e401 = safeDocumentErrorMessage(new ApiError(401, secretUrl), "download");
    expect(e401).toContain("session expired");
    expect(e401).not.toContain("SECRET");

    const e403Load = safeDocumentErrorMessage(new ApiError(403, secretUrl), "load");
    expect(e403Load).toContain("permission");
    expect(e403Load).not.toContain("SECRET");

    const e403Down = safeDocumentErrorMessage(new ApiError(403, "status=PENDING"), "download");
    expect(e403Down).toContain("malware scanning");

    const e404 = safeDocumentErrorMessage(new ApiError(404, "missing key /var/data/x"), "download");
    expect(e404).toContain("unavailable");
    expect(e404).not.toContain("/var/data");

    const e410 = safeDocumentErrorMessage(new ApiError(410, "expired"), "download");
    expect(e410).toContain("expired");

    const e500 = safeDocumentErrorMessage(new ApiError(500, "traceback: db pass"), "download");
    expect(e500).toBe("Unable to download this document. Please try again.");
    expect(e500).not.toContain("traceback");

    const generic = safeDocumentErrorMessage(new Error(secretUrl), "load");
    expect(generic).toBe("Unable to load verification documents. Please try again.");
    expect(generic).not.toContain("SECRET");
  });
});
