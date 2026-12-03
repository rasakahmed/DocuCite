import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const SCREENSHOTS_DIR = path.resolve(__dirname, "../../docs/screenshots");
const CAPTURE_SCREENSHOTS = process.env.CAPTURE_SCREENSHOTS === "1";

test("full RAG journey: register -> collection -> upload PDFs -> wait ready -> cited Q&A -> PDF page viewer -> revisit conversation", async ({
  page,
}) => {
  const uniqueEmail = `ada-e2e-${Date.now()}@docucite-e2e.io`;
  const rfc9068Pdf = path.resolve(__dirname, "../../eval/datasets/pdfs/rfc9068_oauth_jwt.pdf");
  const rfc8725Pdf = path.resolve(__dirname, "../../eval/datasets/pdfs/rfc8725_jwt_bcp.pdf");

  if (CAPTURE_SCREENSHOTS) {
    fs.mkdirSync(SCREENSHOTS_DIR, { recursive: true });
  }

  // 1. Register a brand-new user account
  await page.goto("/register");
  await page.locator("#register-name").fill("Ada Lovelace");
  await page.locator("#register-email").fill(uniqueEmail);
  await page.locator("#register-password").fill("StrongPass123!");
  await page.locator("#register-confirm").fill("StrongPass123!");
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText("Ada Lovelace")).toBeVisible();

  // 2. Create a Collection
  await page.getByRole("link", { name: "Collections" }).first().click();
  await expect(page).toHaveURL(/\/collections/);
  await page.getByRole("button", { name: "New collection" }).click();
  await page.locator("#col-create-name").fill("OAuth & JWT Security Specs");
  await page
    .locator("#col-create-desc")
    .fill("IETF RFC 9068 and RFC 8725 specification corpus.");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByText("OAuth & JWT Security Specs").first()).toBeVisible();

  // 3. Upload multiple PDF documents into the collection & wait for background processing
  await page.getByRole("link", { name: "Documents" }).first().click();
  await expect(page).toHaveURL(/\/documents/);

  await page.locator('input[type="file"]').setInputFiles([rfc9068Pdf, rfc8725Pdf]);
  await page
    .locator("#upload-collection-select")
    .selectOption({ label: "OAuth & JWT Security Specs" });
  await page.getByRole("button", { name: "Upload 2 files" }).click();

  await expect(page.getByText("rfc9068_oauth_jwt.pdf")).toBeVisible();
  await expect(page.getByText("rfc8725_jwt_bcp.pdf")).toBeVisible();

  // Poll UI until both background PyMuPDF + MiniLM + pgvector jobs mark documents Ready
  // (Each Ready document row renders an "Ask" action link)
  await expect(page.getByRole("link", { name: "Ask" })).toHaveCount(2, {
    timeout: 90_000,
  });

  if (CAPTURE_SCREENSHOTS) {
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "02-documents-library.png"),
      fullPage: false,
    });
  }

  // 4. Ask a grounded question over the collection in Chat
  await page.getByRole("link", { name: "Chat" }).first().click();
  await expect(page).toHaveURL(/\/chat/);

  const questionText =
    "Which media type does RFC 9068 register to indicate that the content is a JWT access token?";
  await page.getByLabel("Question input").fill(questionText);
  await page.getByRole("button", { name: "Send question" }).click();

  // Wait for SSE stream to complete and render verified inline citation [1]
  const citationBadge = page.getByRole("button", { name: /^Citation 1:/ });
  await expect(citationBadge).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText(/application\/at\+jwt/i).first()).toBeVisible();

  // 5. Click citation [1] -> inspect exact source page and verified supporting quote
  await citationBadge.click();
  const viewer = page.getByTestId("document-viewer");
  await expect(viewer).toBeVisible();
  await expect(page.getByTestId("verified-quote-excerpt")).toContainText(
    "application/at+jwt"
  );
  await expect(page.getByTestId("viewer-page-indicator")).toContainText("Page 4 / 15", {
    timeout: 30_000,
  });
  await expect(viewer.locator("canvas").first()).toBeVisible({ timeout: 30_000 });

  if (CAPTURE_SCREENSHOTS) {
    await page.waitForTimeout(400);
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "03-chat-citation-viewer.png"),
      fullPage: false,
    });
  }

  // Verify Dark Mode toggle switches documentElement class cleanly and capture Dark Studio view
  const darkThemeBtn = page.getByRole("button", { name: "Dark", exact: true });
  await darkThemeBtn.click();
  await expect(page.locator("html")).toHaveClass(/dark/);

  if (CAPTURE_SCREENSHOTS) {
    await page.waitForTimeout(300);
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "04-chat-studio-dark.png"),
      fullPage: false,
    });
  }

  // Switch back to Light Mode and verify
  await page.getByRole("button", { name: "Light", exact: true }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);

  // 6. Navigate to Dashboard, verify live counts, and revisit persisted conversation
  await page.getByRole("link", { name: "Dashboard" }).first().click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText("2 messages")).toBeVisible();

  if (CAPTURE_SCREENSHOTS) {
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "01-dashboard-overview.png"),
      fullPage: false,
    });
  }

  // Click the persisted conversation link on Dashboard to revisit the thread
  await page.locator('a[href^="/chat?c="]').first().click();
  await expect(page).toHaveURL(/\/chat\?c=/);
  await expect(page.getByText(questionText).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /^Citation 1:/ })).toBeVisible();
});
