const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

async function testWaves(base) {
  const browser = await chromium.launch({
    channel: "chrome",
    args: ["--disable-webgl"],
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1366, height: 768 },
      reducedMotion: "no-preference",
    });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(base, { waitUntil: "networkidle" });
    await page.locator(".waterIllustration .waterDrop").waitFor();
    const js = await page.evaluate(() =>
      performance
        .getEntriesByType("resource")
        .filter((item) => item.initiatorType === "script")
        .map((item) => new URL(item.name).pathname),
    );
    assert.ok(!js.some((path) => path.includes("/Workspace-")));
    const wave = page.locator(".drift").first();
    const transform = () =>
      wave.evaluate((el) => getComputedStyle(el).transform);
    const moving = async () => {
      const initial = await transform();
      await page.waitForFunction(
        (previous) =>
          getComputedStyle(document.querySelector(".drift")).transform !==
          previous,
        initial,
      );
    };
    const assertActionSpacing = async () => {
      const actions = page.locator(".hero-actions");
      const dashboard = await actions
        .locator('a[href="#/dashboard"]')
        .boundingBox();
      const map = await actions.locator('a[href="#/map"]').boundingBox();
      assert.ok(dashboard && map);
      const horizontal = map.x - (dashboard.x + dashboard.width);
      const vertical = map.y - (dashboard.y + dashboard.height);
      assert.ok(
        horizontal >= 19 || vertical >= 11,
        "The hero links need a visible gap",
      );
      assert.ok(
        map.x + map.width <= page.viewportSize().width,
        "The map link must fit",
      );
    };
    await assertActionSpacing();
    await moving();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.reload({ waitUntil: "networkidle" });
    await wave.waitFor();
    assert.equal(await page.locator(".waveControl").count(), 0);
    await moving();
    await page.setViewportSize({ width: 390, height: 844 });
    await moving();
    assert.equal(await page.evaluate(() => document.body.scrollWidth), 390);
    await assertActionSpacing();
    await page.setViewportSize({ width: 320, height: 667 });
    await assertActionSpacing();
    await page.getByRole("button", { name: "தமிழ்" }).click();
    await assertActionSpacing();
    await page.getByRole("button", { name: "English" }).click();
    await page.setViewportSize({ width: 375, height: 667 });
    await moving();
    const drop = await page.locator(".waterDrop").boundingBox();
    const cta = await page.locator("article .cta").boundingBox();
    assert.ok(drop.y > cta.y + cta.height && drop.y + drop.height < 667);
    await page.locator("article .cta").click();
    await page.locator(".shell").waitFor();
    await page.goBack();
    await wave.waitFor();
    await moving();
    assert.deepEqual(errors, []);
    console.log(
      "Laptop and mobile waves autoplay without WebGL, including reduced motion",
    );
  } finally {
    await browser.close();
  }
}
module.exports = testWaves;
if (require.main === module) testWaves(process.argv[2]);
