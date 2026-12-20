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
    await page.goto(base);
    await page.locator(".waterIllustration .waterDrop").waitFor();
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
    await moving();
    await page.emulateMedia({ reducedMotion: "reduce" });
    const play = page.getByRole("button", { name: "Play waves" });
    await play.waitFor();
    const state = () =>
      wave.evaluate((el) => getComputedStyle(el).animationPlayState);
    assert.equal(await state(), "paused");
    await play.click();
    await moving();
    await page.getByRole("button", { name: "Pause waves" }).click();
    assert.equal(await state(), "paused");
    await page.setViewportSize({ width: 390, height: 844 });
    await play.click();
    await moving();
    assert.equal(await page.evaluate(() => document.body.scrollWidth), 390);
    assert.deepEqual(errors, []);
    console.log(
      "Laptop and mobile waves, reduced motion and playback controls passed without WebGL",
    );
  } finally {
    await browser.close();
  }
}
module.exports = testWaves;
if (require.main === module) testWaves(process.argv[2]);
