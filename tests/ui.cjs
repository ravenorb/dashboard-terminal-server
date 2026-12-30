// Offline browser test. No fixture or test bypass ships in the app image.
const { chromium } = require("playwright");
const { readFileSync } = require("node:fs");
const assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto");
(async () => {
  const browser = await chromium.launch({
    channel: process.env.TEST_BROWSER || undefined,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1774, height: 887 },
    });
    const problems = [];
    page.on("pageerror", (err) => problems.push(err.message));
    const rows = ["Kitchen", "Bedroom", "Shop"].map((name, i) => ({
      name,
      username: name.toLowerCase(),
      group: i === 2 ? "manufacturing" : "house",
      dashboard: "/home",
      dashboards: { Home: "/home", Doorbell: "/doorbell" },
      current: "Home",
      connected: i !== 2,
      healthy: i !== 2,
      uptime: i === 2 ? null : 5750,
      timeout: 0,
      resolution: i === 2 ? null : "1920 × 1080",
      cpu: [2.8, 1.6, 0][i],
      memory_mb: [558, 412, 0][i],
    }));
    const calls = [];
    await page.route("**/*", async (route) => {
      const path =
        new URL(route.request().url()).pathname.slice(1) || "index.html";
      if (path === "api/terminals")
        return route.fulfill({ json: { terminals: rows, settings: {} } });
      if (path === "api/diagnostics")
        return route.fulfill({
          json: {
            events: [
              ...[
                "unsupported_protocol",
                "peer_version_alert",
                "no_shared_cipher",
                undefined,
              ].map((reason) => ({
                event: "rdp_tls_incompatible",
                time: new Date().toISOString(),
                reason,
              })),
              {
                event: "rdp_incoming",
                time: new Date().toISOString(),
                source: "192.0.2.8",
              },
            ],
          },
        });
      if (path === "api/action") {
        const data = route.request().postDataJSON();
        assert.equal(route.request().headers()["x-dts"], "1");
        calls.push(data.action);
        if (data.action === "add")
          rows.push({ ...data.terminal, uptime: null });
        if (data.action === "remove") rows.pop();
        return route.fulfill({ json: { ok: true } });
      }
      if (!["index.html", "app.js", "style.css"].includes(path))
        return route.abort();
      await route.fulfill({
        body: readFileSync("dashboard_terminal_server/app/static/" + path),
        contentType: {
          "index.html": "text/html; charset=utf-8",
          "app.js": "text/javascript; charset=utf-8",
          "style.css": "text/css",
        }[path],
      });
    });
    await page.goto("http://test.invalid/");
    await page.getByText("Connection log", { exact: true }).click();
    await page
      .getByText("TCP connection received · 192.0.2.8")
      .waitFor({ timeout: 4000 });
    for (const message of [
      "Server rejected the protocol. RDP requires TLS 1.2 or 1.3.",
      "Client reported a TLS version mismatch.",
      "Client and server have no shared TLS cipher.",
      "Incompatible TLS version or cipher",
    ])
      await page.getByText(message).waitFor({ timeout: 4000 });
    await page.getByText("Connection log", { exact: true }).click();
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).click({ timeout: 4000 });
    await click("More actions for Kitchen");
    if (process.env.CAPTURE)
      await page.screenshot({ path: ".lab/desktop.png" });
    await click("Edit terminal");
    await click("Save terminal");
    await page.waitForSelector("#edit", { state: "hidden" });
    await page.locator("select").first().selectOption({ label: "Doorbell" });
    await click("Refresh Kitchen");
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      390,
    );
    if (process.env.CAPTURE) await page.screenshot({ path: ".lab/mobile.png" });
    await click("＋ Add terminal");
    for (const [field, value] of Object.entries({
      name: "Desk",
      username: "desk",
      password: randomBytes(20).toString("hex"),
      dashboard: "/desk",
    }))
      await page.locator("input[name=" + field + "]").fill(value);
    await click("Save terminal");
    await click("More actions for Desk");
    await click("Remove terminal");
    await click("Confirm");
    await page.waitForSelector("text=Desk", { state: "hidden" });
    assert.deepEqual(calls, ["edit", "navigate", "refresh", "add", "remove"]);
    assert.deepEqual(problems, []);
    console.log("UI workflows passed at 1774×887 and 390×844");
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
