import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

const BACKEND_DIR = path.resolve(process.cwd(), "../backend");
const PYTHON_BIN =
  process.env.E2E_PYTHON_BIN ??
  (process.platform === "win32"
    ? path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
    : "python");

const API_URL = "http://127.0.0.1:8000/api/v1";
const RUN_ID = `e2e_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`;
const PASSWORD = "StrongPassword123";

function dbHelper(cmd: "verify-email" | "grant-admin" | "cleanup", arg: string): void {
  execFileSync(PYTHON_BIN, ["-m", "tests.e2e_db_helper", cmd, arg], {
    cwd: BACKEND_DIR,
    stdio: "pipe",
  });
}

test.describe.serial("AcademicConnect E2E marketplace journeys", () => {
  const expertEmail = `${RUN_ID}_expert@example.com`;
  const instEmail = `${RUN_ID}_inst@example.com`;
  const adminEmail = `${RUN_ID}_admin@example.com`;
  const orgName = `E2E Institute ${RUN_ID}`;
  const reqTitle = `E2E AI Workshop ${RUN_ID}`;

  test.afterAll(() => {
    try {
      dbHelper("cleanup", RUN_ID);
    } catch {
      // Ignore cleanup failure when DB helper is unavailable.
    }
  });

  test("public routes render cleanly and protected routes redirect unauthenticated users", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByText("The Right Expertise.")).toBeVisible();

    await page.goto("/experts");
    await expect(page.getByRole("heading", { name: "Expert Directory" })).toBeVisible();

    await page.goto("/opportunities");
    await expect(page.getByRole("heading", { name: "Academic Opportunities" })).toBeVisible();

    await page.goto("/does-not-exist");
    await expect(page.getByText(/Page not found/i)).toBeVisible();

    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/admin");
    await expect(page).toHaveURL(/\/login/);

    // Verify responsive mobile navigation toggle on narrow viewport
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    await expect(page.getByRole("navigation", { name: "Mobile navigation" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("navigation", { name: "Mobile navigation" })).toBeHidden();
  });

  test("expert registers, verifies email, logs in, manages profile, and is blocked from /admin", async ({
    page,
  }) => {
    await page.goto("/register");
    await page.getByLabel("Full name").fill("Dr. E2E Expert");
    await page.getByLabel("Email address").fill(expertEmail);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    const boxes = page.getByRole("checkbox");
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Verify your email" })).toBeVisible();

    dbHelper("verify-email", expertEmail);

    await page.goto("/login");
    await page.getByLabel("Email address").fill(expertEmail);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    // Non-admin must be denied /admin
    await page.goto("/admin");
    await expect(page.getByText("Access Restricted")).toBeVisible();

    // Create expert profile
    await page.goto("/dashboard/expert");
    await page.getByLabel(/Headline/i).fill("Generative AI Workshop Trainer");
    await page.getByLabel(/Qualification/i).fill("PhD Computer Science");
    await page.getByLabel(/City/i).fill("Indore");
    await page.getByLabel(/State/i).fill("Madhya Pradesh");
    await page.getByRole("button", { name: /Save expert profile/i }).click();
    await expect(page.getByText("Expert profile saved successfully.")).toBeVisible();
  });

  test("institution onboarding, admin verification, requirement publish, discovery, and application flow", async ({
    page,
    request,
  }) => {
    // Seed institution & admin accounts via API (isolated synthetic data)
    for (const [email, name, role] of [
      [instEmail, "E2E Dean", "INSTITUTION"],
      [adminEmail, "E2E Admin", "EXPERT"],
    ] as const) {
      const reg = await request.post(`${API_URL}/auth/register`, {
        data: {
          full_name: name,
          email,
          password: PASSWORD,
          initial_role: role,
          accept_terms: true,
          accept_privacy_policy: true,
        },
      });
      expect(reg.status()).toBe(201);
      dbHelper("verify-email", email);
    }
    dbHelper("grant-admin", adminEmail);

    // Institution creates org & submits verification claim
    const instLogin = await request.post(`${API_URL}/auth/login`, {
      data: { email: instEmail, password: PASSWORD },
    });
    expect(instLogin.status()).toBe(200);
    const instToken = (await instLogin.json()).access_token as string;
    const instHeaders = { Authorization: `Bearer ${instToken}` };

    const orgResp = await request.post(`${API_URL}/organizations`, {
      headers: instHeaders,
      data: {
        org_kind: "INSTITUTION",
        org_type: "Engineering College",
        name: orgName,
        city: "Bhopal",
        state: "Madhya Pradesh",
      },
    });
    expect(orgResp.status()).toBe(201);
    const orgId = (await orgResp.json()).id as string;

    const docResp = await request.post(`${API_URL}/documents`, {
      headers: instHeaders,
      multipart: {
        purpose: "INSTITUTION_REG",
        organization_id: orgId,
        file: {
          name: "institution-reg.pdf",
          mimeType: "application/pdf",
          buffer: Buffer.from("%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"),
        },
      },
    });
    expect(docResp.status()).toBe(201);
    const docId = (await docResp.json()).id as string;

    const claimResp = await request.post(`${API_URL}/verifications/claims`, {
      headers: instHeaders,
      data: {
        claim_type: "INSTITUTION",
        organization_id: orgId,
        document_ids: [docId],
        evidence_note: `E2E verification ${RUN_ID}`,
      },
    });
    expect(claimResp.status()).toBe(201);

    // Admin signs in via UI and verifies the institution claim
    await page.goto("/login");
    await page.getByLabel("Email address").fill(adminEmail);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Admin Console" })).toBeVisible();
    await expect(page.getByText("Background Jobs & Outbox Health")).toBeVisible();
    await page.getByRole("button", { name: "Verifications" }).click();
    const claimCard = page.locator("div.rounded-xl", { hasText: `E2E verification ${RUN_ID}` }).first();
    await expect(claimCard).toBeVisible();
    await claimCard.getByRole("button", { name: "Verify" }).click();
    await expect(claimCard.getByText(/VERIFIED/i)).toBeVisible();

    // Verified institution publishes a requirement
    const cats = await (await request.get(`${API_URL}/categories`)).json();
    const pubReq = await request.post(`${API_URL}/requirements`, {
      headers: instHeaders,
      data: {
        organization_id: orgId,
        category_id: cats[0].id,
        title: reqTitle,
        subject: "Artificial Intelligence",
        description: "Two-day hands-on Generative AI workshop for faculty and students.",
        city: "Bhopal",
        state: "Madhya Pradesh",
        work_mode: "OFFLINE",
        budget_min: 10000,
        budget_max: 15000,
        status: "PUBLISHED",
      },
    });
    expect(pubReq.status()).toBe(201);
    const reqId = (await pubReq.json()).id as string;

    // Expert logs in via UI, discovers requirement on /opportunities, and applies
    await page.goto("/login");
    await page.getByLabel("Email address").fill(expertEmail);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    await page.goto("/opportunities");
    await page.getByPlaceholder(/Search by subject/i).fill(RUN_ID);
    const reqLink = page.getByRole("link", { name: reqTitle });
    await expect(reqLink).toBeVisible();
    await reqLink.click();
    await expect(page).toHaveURL(new RegExp(`/requirements/${reqId}`));

    await page.getByLabel(/Proposal/i).fill("I have conducted 15+ AI workshops in MP.");
    await page.getByRole("button", { name: /Submit application/i }).click();
    await expect(page.getByText(/Application submitted/i)).toBeVisible();

    // Institution sees the application on /dashboard/applications
    await page.goto("/login");
    await page.getByLabel("Email address").fill(instEmail);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    await page.goto("/dashboard/applications");
    await expect(page.getByRole("heading", { name: /Applications Received/i })).toBeVisible();
    await page.locator("select").selectOption(reqId);
    await expect(page.getByText("I have conducted 15+ AI workshops in MP.")).toBeVisible();
    await page.getByRole("button", { name: "Shortlist" }).click();
    await expect(page.getByText("SHORTLISTED")).toBeVisible();
  });
});
