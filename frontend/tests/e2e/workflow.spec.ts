import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
test("real investigation, suspect selection, verification, refresh, export and cancellation", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.locator("#repository option")).toHaveCount(2);
  const rid = await page
    .locator("#repository option")
    .nth(1)
    .getAttribute("value");
  await page.getByLabel("Repository", { exact: true }).selectOption(rid!);
  await expect(page.getByLabel("Failing pytest test")).toHaveValue(
    "test_auth.py::test_session",
  );
  await fs.mkdir("../docs/screenshots", { recursive: true });
  await page.screenshot({
    path: "../docs/screenshots/workspace.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Start investigation" }).click();
  await expect(
    page.getByRole("heading", { name: "Every change leaves evidence." }),
  ).toBeVisible({ timeout: 30000 });
  await expect(page.locator(".react-flow__node")).not.toHaveCount(0);
  const suspectButtons = page.locator(".suspects button");
  await expect(suspectButtons).toHaveCount(2);
  const investigationId = new URL(page.url()).searchParams.get("investigation");
  const backend = await (
    await page.request.get(`/api/backend/investigations/${investigationId}`)
  ).json();
  expect(await suspectButtons.locator("strong").allTextContents()).toEqual(
    backend.suspects.map((s: { function: string }) => s.function),
  );
  await suspectButtons.nth(1).click();
  await expect(suspectButtons.nth(1)).toHaveClass("active");
  await expect(page.locator(".candidate-bar strong")).toHaveText("unused");
  await suspectButtons.first().click();
  await expect(page.locator(".candidate-bar strong")).toHaveText("valid");
  await expect(page.locator(".react-flow__node.on-path")).not.toHaveCount(0);
  await page.getByLabel("Observed execution").uncheck();
  await expect(
    page.locator(".react-flow__edge-text").filter({ hasText: /^COVERS$/ }),
  ).toHaveCount(0);
  await page.getByLabel("Observed execution").check();
  await page.screenshot({
    path: "../docs/screenshots/evidence.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Verify candidate" }).click();
  await expect(page.locator(".badge.running")).toBeVisible();
  await page.reload();
  await expect(
    page.locator(".badge").filter({ hasText: /^VERIFIED$/ }),
  ).toBeVisible({ timeout: 90000 });
  await expect(
    page.locator(".stage").nth(0).locator(".badge.passed"),
  ).toHaveCount(2);
  await expect(
    page.locator(".stage").nth(1).locator(".badge.failed"),
  ).toHaveCount(2);
  await expect(
    page.locator(".stage").nth(2).locator(".badge.passed"),
  ).toHaveCount(2);
  await expect(
    page.locator(".stage").nth(3).locator(".badge.failed"),
  ).toHaveCount(2);
  await page
    .getByRole("button", {
      name: "Inspect Known-good baseline run 1",
      exact: true,
    })
    .click();
  await expect(page.locator(".run-detail[open]")).toContainText(
    "test_auth.py::test_session",
  );
  await page.getByRole("button", { name: "Close run details" }).click();
  await page.screenshot({
    path: "../docs/screenshots/verification.png",
    fullPage: true,
  });
  await page.reload();
  await expect(page.locator(".badge.verified")).toBeVisible();
  await page
    .getByRole("button", { name: "Inspect experimental graph" })
    .click();
  await expect(page.locator(".node-experiment")).toHaveCount(1);
  await page.getByRole("button", { name: "Hide experimental graph" }).click();
  await page.getByRole("button", { name: "Report", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "A reproducible finding" }),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export JSON" }).click();
  const file = await download;
  const exported = JSON.parse(await fs.readFile((await file.path())!, "utf8"));
  expect(exported.experiment.status).toBe("VERIFIED");
  expect(exported.runs).toHaveLength(8);
  await page.screenshot({
    path: "../docs/screenshots/report.png",
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Evidence graph", exact: true })
    .click();
  await page.getByLabel("Verification repeats").selectOption("5");
  await page.getByRole("button", { name: "Verify candidate" }).click();
  await page
    .getByRole("button", { name: "Cancel experiment", exact: true })
    .click();
  await expect(page.locator(".badge.inconclusive")).toBeVisible({
    timeout: 90000,
  });
  await expect(page.locator(".experiment-summary")).toContainText(/cancel/i);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("heading", { name: "From correlation to causality." }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "../docs/screenshots/mobile.png",
    fullPage: true,
  });
  expect(errors).toEqual([]);
});
