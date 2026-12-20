const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const base = process.argv[2] || "http://127.0.0.1:5173";
const local = base.includes("127.0.0.1");
(async () => {
  await require("./hero-test.cjs")(base);
  const b = await chromium.launch({ channel: "chrome", headless: true });
  try {
    if (base === "http://127.0.0.1:5196" && process.env.AQUA_FIXTURE_LOGIN) {
      const page = await b.newPage();
      const unexpectedAuth = [];
      page.on("request", (request) => {
        const url = new URL(request.url());
        if (
          request.headers().authorization &&
          (url.origin !== base ||
            !/^\/api\/(admin|reports)\//.test(url.pathname))
        ) {
          unexpectedAuth.push(url.pathname);
        }
      });
      await page.goto(base + "/#/login");
      await page
        .locator("input[type=password]")
        .fill(process.env.AQUA_FIXTURE_LOGIN);
      await page.locator("form button").click();
      await page.waitForURL(base + "/#/reports");
      for (const ext of ["csv", "pdf"]) {
        const download = page.waitForEvent("download");
        const response = page.waitForResponse((r) =>
          r.url().includes("/api/reports/export?"),
        );
        await page
          .getByRole("button", { name: "Download " + ext.toUpperCase() })
          .click();
        const report = await response;
        assert.equal(report.status(), 200);
        assert.equal(report.headers()["cache-control"], "no-store");
        const file = await download;
        assert.equal(file.suggestedFilename(), "AquaSentinel." + ext);
        assert.equal(await file.failure(), null);
        const bytes = require("node:fs").readFileSync(await file.path());
        assert.ok(
          ext === "pdf"
            ? bytes.toString("ascii", 0, 4) === "%PDF"
            : bytes.includes("TNGWOB10001"),
        );
      }
      await page.goto(base + "/#/dashboard/quality");
      const choose = page.getByLabel("Quality dataset");
      await page.locator(".qMap").waitFor();
      await page.getByLabel("View readings").selectOption("outliers");
      await page.getByText("1 match", { exact: true }).waitFor();
      const qualityDownload = async (type) => {
        const pending = page.waitForEvent("download");
        const request = page.waitForResponse((response) =>
          response.url().endsWith("/api/reports/quality/export"),
        );
        await page
          .getByRole("button", {
            name: "Download filtered " + type.toUpperCase(),
          })
          .click();
        const response = await request;
        assert.equal(response.status(), 200);
        assert.equal(response.request().method(), "POST");
        assert.equal(response.headers()["cache-control"], "no-store");
        const download = await pending;
        assert.equal(
          download.suggestedFilename(),
          "aquasentinel-quality." + type,
        );
        return require("node:fs").readFileSync(await download.path());
      };
      const governmentCsv = (await qualityDownload("csv")).toString("utf8");
      assert.match(governmentCsv, /Demo-9/);
      assert.doesNotMatch(governmentCsv, /Demo-0/);
      assert.equal(
        (await qualityDownload("pdf")).toString("ascii", 0, 4),
        "%PDF",
      );
      await choose.selectOption("historical");
      await page.locator(".qMap").waitFor({ state: "detached" });
      await page.locator(".qTable").waitFor();
      await choose.selectOption("a".repeat(64));
      await page.locator(".qMap").waitFor();
      await page
        .getByText(/Automatically checked.*No drift email triggered/)
        .waitFor();
      const drift = page.locator(".phase9Drift");
      await drift
        .getByRole("heading", { name: "Later measured outcomes" })
        .waitFor();
      assert.equal(
        await drift.getByText("Insufficient data", { exact: true }).count(),
        7,
      );
      await page.getByLabel("View readings").selectOption("compare");
      await page.getByText("10 matches", { exact: true }).waitFor();
      await page
        .getByRole("searchbox", { name: "Filter samples" })
        .fill("Demo-9");
      await page.getByText("1 match", { exact: true }).waitFor();
      const uploadCsv = (await qualityDownload("csv")).toString("utf8");
      assert.match(uploadCsv, /Demo-9/);
      assert.doesNotMatch(uploadCsv, /Demo-0/);
      await page.getByRole("button", { name: "Logout" }).click();
      await page.waitForURL(base + "/#/login");
      await page.goto(base + "/#/dashboard/quality");
      await choose.selectOption("a".repeat(64));
      await page.getByText(/Public summary only/).waitFor();
      assert.equal(await page.locator(".qMap").count(), 0);
      assert.equal(await page.locator(".phase9Drift").count(), 0);
      assert.equal(await page.getByText(/Demo-9/).count(), 0);
      assert.equal(
        await page.getByRole("button", { name: /Download filtered/ }).count(),
        0,
      );
      assert.deepEqual(unexpectedAuth, []);
      await page.close();
      console.log("Fixture login, private downloads and logout passed");
    }
    for (const width of [390, 1440]) {
      const ctx = await b.newContext({
        viewport: { width, height: 880 },
        permissions: ["geolocation"],
        geolocation: {
          latitude: 13.004721,
          longitude: 80.202221,
          accuracy: 24,
        },
      });
      const page = await ctx.newPage();
      page.setDefaultTimeout(60000);
      const errors = [],
        requests = [];
      page.on("pageerror", (e) => {
        console.log(e.stack);
        errors.push(e.message);
      });
      page.on("request", (r) => {
        if (r.url().includes("/api/"))
          requests.push(r.url() + " " + r.postData());
      });
      const go = async (path) =>
        page.goto(base + "/#/" + path, { waitUntil: "domcontentloaded" });
      const button = (name) =>
        page.getByRole("button", { name, exact: true }).first();
      const check = async () => {
        assert.equal(
          await page.evaluate(() => document.body.scrollWidth),
          width,
        );
        assert.deepEqual(errors, []);
      };
      await go("compare");
      await button("Use my location").click();
      await page.locator(".nearby .stateAlert").first().waitFor();
      assert.match(
        await page.locator(".nearby .stateAlert").first().innerText(),
        /TNGWOB10001/,
      );
      assert.match(
        await page.locator(".nearby .stateAlert").first().innerText(),
        /0.00 km/,
      );
      await page.getByLabel("Radius").selectOption("5");
      await page.locator(".nearby .stateAlert").first().waitFor();
      assert.ok(
        requests.every(
          (r) => !r.includes("13.004721") && !r.includes("80.202221"),
        ),
      );
      await check();
      console.log(width, "Chennai GPS passed");
      if (local) {
        await ctx.setGeolocation({
          latitude: 40.6,
          longitude: -74.1,
          accuracy: 5,
        });
        await button("Update location").click();
        await page.getByText(/No matching Tamil Nadu/).waitFor();
        await button("Use manual map").click();
        await page.locator("#geo").waitFor();
        await ctx.grantPermissions([], { origin: base });
        await button("Use my location").click();
        await page.getByText(/Location permission denied/).waitFor();
        await page.locator("#geo").waitFor();
        console.log("empty and denied passed");
      }
      await go("sources/evidence");
      await page.getByLabel("Evidence district").selectOption("Vellore");
      const oldTown = page.locator(".evidenceCard").filter({
        has: page.getByRole("heading", { name: "Old Town Tap" }),
      });
      await oldTown.getByText("61822", { exact: true }).waitFor();
      await oldTown
        .getByText("Historical lab report", { exact: true })
        .waitFor();
      const reportLink = oldTown.getByRole("link", {
        name: /Official lab report/,
      });
      assert.match(
        await reportLink.getAttribute("href"),
        /Water-Testing[.]pdf#page=6$/,
      );
      await oldTown.getByText("View recorded measurements").click();
      await oldTown.getByText("7 mg/L", { exact: true }).waitFor();
      await page.getByLabel("Evidence district").selectOption("Krishnagiri");
      await page.getByText(/No verified report matches/).waitFor();
      await page
        .getByText("TWAD District Water Testing Laboratory, Krishnagiri", {
          exact: true,
        })
        .waitFor();
      assert.equal(await page.locator(".evidenceCard").count(), 0);
      assert.match(
        await page
          .getByRole("link", { name: /JJM lab locator/ })
          .getAttribute("href"),
        /WQMIS\/Main\/location_lab$/,
      );
      await check();
      console.log(
        width,
        "exact municipal sample and district lab fallback passed",
      );

      await go("prediction");
      const select = page.locator("form select");
      await select.selectOption("TNGWOB10001");
      await button("Run research prediction").click();
      await page.locator(".runHistory details").first().waitFor();
      await page.locator(".runHistory summary").first().click();
      await page
        .locator(".runHistory")
        .getByText(/nitrate-v3/)
        .waitFor();
      await check();
      await page.locator(".reasons .effect").first().waitFor();
      await page.locator(".importance .effect").first().waitFor();
      await page.getByText("V4 · Fewer false alarms").click();
      await page.getByText("Feature importance · V4").waitFor();
      const next = await select
        .locator("option")
        .evaluateAll(
          (opts) =>
            opts.find((o) => o.value && o.value !== "TNGWOB10001").value,
        );
      await select.selectOption(next);
      await button("Run research prediction").click();
      await page
        .locator("form")
        .getByText(/nitrate-v4/)
        .waitFor();
      await page.locator(".reasons .effect").first().waitFor();
      await page.locator(".runHistory details").nth(1).waitFor();
      await button("V5 · Calibrated").click();
      const external = page.locator(".phase10External");
      await external
        .getByRole("heading", { name: "CGWB external validation" })
        .waitFor();
      await external.getByText(/158 matched locations/).waitFor();
      await page
        .getByRole("rowheader", { name: "XGBoost", exact: true })
        .waitFor();
      await button("Run research prediction").click();
      await page.locator("form .v5Probability").waitFor();
      assert.match(
        await page.locator("form .v5Probability").innerText(),
        /nitrate-v5.*[0-9.]+%/,
      );
      await page.locator(".reasons .effect").first().waitFor();
      await page.locator(".runHistory details").nth(2).waitFor();
      await button("Unseen stations").click();
      await page.getByText(/276 pairs/).waitFor();
      await page.getByText("Calibration by probability range").click();
      await page
        .getByRole("columnheader", { name: "Mean prediction" })
        .waitFor();
      await button("Drift · 2025").click();
      assert.equal(
        await page
          .locator(".phase9Drift")
          .getByText("Insufficient data", { exact: true })
          .count(),
        7,
      );
      await check();
      await page.reload({ waitUntil: "domcontentloaded" });
      await page.locator(".runHistory details").nth(1).waitFor();
      await page.locator(".runHistory select").selectOption("TNGWOB10001");
      assert.equal(await page.locator(".runHistory details").count(), 1);
      await button("Clear history").click();
      await button("Cancel").click();
      await button("Clear history").click();
      await button("Delete all").click();
      await page.reload({ waitUntil: "domcontentloaded" });
      await page.getByText(/Run a prediction above/).waitFor();
      await check();
      await page.evaluate(() => {
        localStorage.lang = "ta";
      });
      await page.reload({ waitUntil: "domcontentloaded" });
      await page.getByText("காரணிகளின் முக்கியத்துவம் · V3").waitFor();
      await page.getByText("பிந்தைய ஆண்டு மதிப்பீடு").waitFor();
      await check();
      await button("V5 · அளவுத்திருத்திய நிகழ்தகவு").click();
      await page
        .getByRole("heading", { name: "மாதிரி ஒப்பீடும் சரிபார்ப்பும்" })
        .waitFor();
      await check();
      console.log(
        width,
        "prediction history, calibration, drift and validation passed",
      );
      await go("sources/evidence");
      await page
        .getByRole("heading", { name: "பொது நீர் ஆதாரச் சான்றுகள்" })
        .waitFor();
      await page.getByLabel("சான்று மாவட்டம்").selectOption("Vellore");
      await page.getByRole("heading", { name: "பழைய நகரக் குழாய்" }).waitFor();
      await check();
      await ctx.close();
    }
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 470));
  process.exitCode = 1;
});
