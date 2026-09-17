import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

async function fillPlan(page: Page) {
  await page.goto("/mission-control");
  await expect(
    page.getByRole("option", { name: "Mozambique", exact: true }),
  ).toBeAttached();
  await page.getByLabel("Total cargo (wet metric tonnes)").fill("75000");
  await page.getByLabel("As-of / fixing date").fill("2026-09-17");
  await page
    .getByLabel("Contract horizon start", { exact: true })
    .fill("2026-09-17");
  await page
    .getByLabel("Contract horizon end", { exact: true })
    .fill("2026-12-31");
  await page
    .getByLabel("Shipment window start", { exact: true })
    .fill("2026-10-01");
  await page
    .getByLabel("Shipment window end", { exact: true })
    .fill("2026-10-31");
  await page.getByLabel("Quantity grid step (MT)").fill("25000");
}

test("operator readiness, blocked plan, durable receipt and input invalidation", async ({
  page,
}) => {
  const demoRequests: string[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith("/api/tideforge/demo")) demoRequests.push(r.url());
  });
  await fillPlan(page);
  for (const name of [
    "Australia",
    "United States",
    "Mozambique",
    "Russia",
    "Indonesia",
    "Paradip",
    "Visakhapatnam / Vizag",
    "Gangavaram",
    "Gopalpur",
    "Dhamra",
    "Haldia",
  ])
    await expect(
      page.getByRole("option", { name, exact: true }),
    ).toBeAttached();
  for (const name of ["HANDYSIZE", "SUPRAMAX", "PANAMAX", "CAPESIZE"])
    await expect(page.getByLabel(name, { exact: true })).toBeChecked();
  await page
    .getByRole("button", { name: "Check readiness", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Freight model", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Evaluate & save decision record" })
    .click();
  await expect(
    page.getByText("No recommendation — see blockers below", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("BLOCKED", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "05 Intelligence" }).click();
  await page.getByText(/^Saved ·/).click();
  await expect(
    page.getByText('"durable": true', { exact: false }),
  ).toBeVisible();
  await page.getByRole("link", { name: "02 Mission Control" }).click();
  await page.getByLabel("Total cargo (wet metric tonnes)").fill("80000");
  await expect(
    page.getByText("No recommendation computed", { exact: true }),
  ).toBeVisible();
  expect(demoRequests).toEqual([]);
});

test("explicit reference demo and return to operator mode", async ({
  page,
}) => {
  await page.goto("/mission-control");
  await page
    .getByRole("button", { name: "Load TF-RC01 Reference Demo" })
    .click();
  await expect(page.locator(".decision-command h2")).toHaveText("FIX");
  await expect(page.locator(".fixation-readout")).toContainText("100%");
  await expect(page.locator(".decision-spec")).toContainText("SPOT");
  await page
    .getByRole("button", { name: "Operator planning", exact: true })
    .click();
  await expect(page.locator(".decision-command")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Evidence —", exact: true })).toBeVisible();
  await expect(
    page.getByText("No recommendation computed", { exact: true }),
  ).toBeVisible();
});

test("in-flight output is discarded when the operator changes inputs", async ({
  page,
}) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/tideforge/planning/readiness", async (route) => {
    await gate;
    try {
      await route.fulfill({
        json: {
          readiness: {
            operator_request_validity: {
              status: "READY",
              detail: "STALE-RESPONSE-SENTINEL",
            },
          },
          forecasts: [],
          errors: [],
        },
      });
    } catch {
      /* An aborted browser request may already be closed. */
    }
  });
  await fillPlan(page);
  await page
    .getByRole("button", { name: "Check readiness", exact: true })
    .click();
  await expect(page.getByText(/Evaluating this requirement/)).toBeVisible();
  await page
    .getByRole("combobox", { name: "Destination", exact: true })
    .selectOption("PORT-GANGAVARAM");
  release();
  await expect(
    page.getByRole("button", { name: "Evaluate plan", exact: true }),
  ).toHaveCount(0);
  await expect(page.getByText("STALE-RESPONSE-SENTINEL")).toHaveCount(0);
});

test("API error does not substitute a reference decision", async ({ page }) => {
  await page.route("**/api/tideforge/planning/readiness", (r) =>
    r.fulfill({ status: 503, json: { reason: "SERVICE_UNAVAILABLE" } }),
  );
  await fillPlan(page);
  await page
    .getByRole("button", { name: "Check readiness", exact: true })
    .click();
  await expect(page.locator("main").getByRole("alert")).toContainText(
    "No reference result substituted",
  );
  await expect(page.locator(".decision-command")).toHaveCount(0);
});

for (const width of [1280, 390])
  test(`keyboard, accessibility and layout at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await fillPlan(page);
    if (width < 780) {
      const boxes = await page
        .getByRole("navigation", { name: "Primary navigation" })
        .getByRole("link")
        .evaluateAll((links) =>
          links.map((link) => {
            const r = link.getBoundingClientRect();
            return { top: r.top, bottom: r.bottom };
          }),
        );
      expect(boxes).toHaveLength(6);
      expect(Math.max(...boxes.map((b) => b.bottom))).toBeLessThanOrEqual(900);
      expect(new Set(boxes.map((b) => Math.round(b.top))).size).toBe(1);
    }
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: `test-results/operator-${width}.png`,
      fullPage: true,
    });
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect(results.violations).toEqual([]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await page.getByRole("button", { name: /^Evidence/ }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    const drawerResults = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect(drawerResults.violations).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Evidence/ })).toBeFocused();
  });

test("synthetic contract rendering: schedule, risk, positioning and stress identity", async ({
  page,
}) => {
  // Presentation fixture ONLY. Computed by the synthetic backend test catalog.
  // Its transport IDs are rebound to this test request; it is not commercial evidence.
  const synthetic = JSON.parse(
    readFileSync("tests/e2e/fixtures/synthetic-plan.json", "utf8"),
  );
  await page.route("**/api/tideforge/planning/plan", async (route) => {
    const input = route.request().postDataJSON();
    await route.fulfill({
      json: {
        ...synthetic,
        request_id: input.procurement.request_id,
        mode: input.procurement.mode,
      },
    });
  });
  await page.route("**/api/tideforge/planning/scenarios", async (route) => {
    const input = route.request().postDataJSON();
    expect(input.scenarios.seed).toBe(synthetic.scenarios.seed);
    expect(input.scenarios.count).toBe(synthetic.scenarios.scenario_count);
    expect(input.scenarios.variables[0].calibration).toBe("STRESS");
    await route.fulfill({
      json: {
        ...synthetic,
        request_id: input.procurement.request_id,
        mode: input.procurement.mode,
      },
    });
  });
  await fillPlan(page);
  await page
    .getByText("Advanced evidence, vessels, inventory & contract offers", {
      exact: true,
    })
    .click();
  await page
    .getByLabel("Advanced planning inputs (JSON)")
    .fill(JSON.stringify({ scenarios: synthetic.scenarios.configuration }));
  await page
    .getByRole("button", { name: "Check readiness", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Evaluate plan", exact: true })
    .click();
  await expect(
    page.getByText("Expected economic cost (USD)", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Monetized loss CVaR95 (USD)", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "03 Charter Decision" }).click();
  await expect(
    page.getByRole("heading", { name: "Price fixed ≠ capacity secured" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Multi-voyage schedule" }).last(),
  ).toBeVisible();
  await expect(
    page
      .getByText(
        "Inventory profile unavailable — no inventory inputs supplied.",
      )
      .last(),
  ).toBeVisible();
  await page.getByRole("link", { name: "04 War Room" }).click();
  await page.getByLabel("Ordered outcomes (comma separated)").fill("1,1.2");
  await page.getByLabel("Probabilities (sum to 1)").fill("0.5,0.5");
  await page.getByRole("button", { name: "Evaluate declared stress" }).click();
  await expect(
    page.getByRole("heading", { name: /Stress outcome/ }),
  ).toBeVisible();
  await page.getByRole("link", { name: "05 Intelligence" }).click();
  await page
    .getByText("Port constraints, particulars & positioning", { exact: true })
    .click();
  await expect(
    page.getByText("Position observed at", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("2026-06-01T00:00:00+00:00", { exact: true }),
  ).toBeVisible();
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  expect(results.violations).toEqual([]);
});

test("proxy rejects foreign origins and oversized operator requests", async ({
  request,
}) => {
  const foreign = await request.post("/api/tideforge/planning/plan", {
    headers: { origin: "https://untrusted.example" },
    data: {},
  });
  expect(foreign.status()).toBe(403);
  const large = await request.post("/api/tideforge/planning/plan", {
    data: "x".repeat(1_048_577),
  });
  expect(large.status()).toBe(413);
  const unknown = await request.get(
    "/api/tideforge/planning/records/../../private",
  );
  expect(unknown.status()).toBe(404);
});

test("scoped commercial forecast remains MODEL REQUIRED without an approved model", async ({
  page,
}) => {
  await fillPlan(page);
  await page
    .getByText("Commercial scope & parcel constraints", { exact: true })
    .click();
  await page.getByLabel("Minimum parcel (MT)").fill("75000");
  await page.getByLabel("Maximum parcel (MT)").fill("75000");
  await page.getByRole("link", { name: "01 Freight Forecast" }).click();
  await page
    .getByRole("button", { name: "Check readiness", exact: true })
    .click();
  await expect(
    page.getByText("MODEL REQUIRED", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Commercial route rate", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Point estimate USD/MT", { exact: true }),
  ).toHaveCount(4);
});
