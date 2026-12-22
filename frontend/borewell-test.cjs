const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const base = process.argv[2];
if (base !== "http://127.0.0.1:5196" || !process.env.AQUA_FIXTURE_LOGIN)
  throw Error("Fixture only");
(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 900 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(base + "/#/borewells");
    await page
      .getByText("Private report history requires admin sign-in.")
      .waitFor();
    await page.locator(".borewell a").click();
    await page
      .locator("input[type=password]")
      .fill(process.env.AQUA_FIXTURE_LOGIN);
    await page.locator("form button").click();
    await page.waitForURL(base + "/#/reports");
    await page.goto(base + "/#/borewells");
    await page
      .getByLabel("Borewell name", { exact: true })
      .fill("Browser fixture borewell");
    await page
      .getByLabel("Location description")
      .fill("Synthetic test location");
    await page
      .getByRole("button", { name: "Create borewell", exact: true })
      .click();
    await page.getByLabel("Report file", { exact: false }).waitFor();
    for (const [date, nitrate] of [
      ["2024-01-01", 30],
      ["2024-03-01", 55],
    ]) {
      await page
        .locator("input[type=file]")
        .setInputFiles({
          name: "sample.csv",
          mimeType: "text/csv",
          buffer: Buffer.from(
            `parameter,value,unit\nNO3,${nitrate},mg/L\npH,7,unitless\n`,
          ),
        });
      await page.waitForFunction(
        (n) =>
          document.querySelector('[aria-label="NO3 value"]').value ===
          String(n),
        nitrate,
      );
      await page.getByLabel("Sample date", { exact: true }).fill(date);
      await page
        .getByLabel("Laboratory name", { exact: true })
        .fill("Synthetic lab");
      await page.locator(".borewell-check input").check();
      const saved = page.waitForResponse(
        (r) => r.url().endsWith("/reports") && r.request().method() === "POST",
      );
      await page
        .getByRole("button", { name: "Save and analyse", exact: true })
        .click();
      assert.equal((await saved).status(), 200);
    }
    const row = page.locator(".borewell tbody tr").filter({ hasText: "NO3" });
    await row.getByText("+25", { exact: true }).waitFor();
    await row.getByText("Outside selected limit", { exact: true }).waitFor();
    await page
      .getByRole("button", { name: "Explain results", exact: true })
      .click();
    await page.getByText("Rule-based summary", { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
      "Mobile page overflows",
    );
    await page.getByRole("button", { name: "தமிழ்", exact: true }).click();
    await page
      .getByText("ஆழ்துளைக் கிணறு அறிக்கை உதவியாளர்", { exact: true })
      .waitFor();
    assert.equal(errors.length, 0, errors.join("\n"));
    console.log(
      "Borewell browser flow passed: upload, review, save, compare, fallback, mobile, Tamil",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
