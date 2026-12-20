const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const base = process.argv[2] || "http://127.0.0.1:5173";
const local = base.includes("127.0.0.1");
(async () => {
  await require("./hero-test.cjs")(base);
  const b = await chromium.launch({ channel: "chrome", headless: true });
  try {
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
      console.log(
        width,
        "prediction history, explanations and validation passed",
      );
      await ctx.close();
    }
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 470));
  process.exitCode = 1;
});
