import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { mkdtempSync, rmSync } from "node:fs"
import { createServer } from "node:net"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { setTimeout as delay } from "node:timers/promises"
import { fileURLToPath } from "node:url"

import { chromium } from "playwright"

const projectRoot = fileURLToPath(new URL("../../", import.meta.url))
const testDir = mkdtempSync(join(tmpdir(), "tavilymux-identity-browser-"))
const socket = createServer()
await new Promise((resolve) => socket.listen(0, "127.0.0.1", resolve))
const port = socket.address().port
await new Promise((resolve) => socket.close(resolve))
const origin = `http://127.0.0.1:${port}`
const adminSecret = "browser-test-admin-secret"
const server = spawn(
  join(projectRoot, ".venv/bin/python"),
  [
    "-c",
    `import sys
from pathlib import Path
import uvicorn
from tavily_mux.app import create_app
from tavily_mux.common.config import Settings
data = Path(sys.argv[1])
app = create_app(Settings(DATA_DIR=data, DATABASE_URL="sqlite:///" + str(data / "test.db"), MASTER_KEY=None, ADMIN_SECRET=sys.argv[4], WEB_ROOT=Path(sys.argv[2]), AUTO_MIGRATE=True))
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[3]), log_level="warning")`,
    testDir,
    join(projectRoot, "web/dist"),
    String(port),
    adminSecret,
  ],
  { cwd: projectRoot, stdio: "ignore" },
)
let browser
try {
  let ready = false
  for (let attempt = 0; attempt < 80; attempt++) {
    if (server.exitCode !== null) throw new Error("Temporary backend exited during startup")
    try {
      ready = (await fetch(`${origin}/readyz`)).ok
    } catch {
      /* Backend is still starting. */
    }
    if (ready) break
    await delay(100)
  }
  assert.ok(ready, "Temporary backend did not become ready")
  browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  await context.addInitScript(() => localStorage.setItem("tavily-mux-locale", "en"))
  const page = await context.newPage()
  await page.goto(`${origin}/login`)
  await page.locator('input[name="secret"]').fill(adminSecret)
  await page.getByRole("button", { name: "Open console", exact: true }).click()
  await page.waitForURL(origin + "/")
  await page.getByRole("link", { name: "Users & groups", exact: true }).click()
  await page.getByRole("button", { name: "Groups", exact: true }).click()
  await page.getByRole("button", { name: "Create group", exact: true }).click()
  await page
    .getByRole("dialog")
    .getByRole("textbox", { name: "Name", exact: true })
    .fill("Browser team")
  await page.getByRole("dialog").getByRole("button", { name: "Save", exact: true }).click()
  await page.getByText("Browser team", { exact: true }).waitFor()
  await page.getByRole("button", { name: "Users", exact: true }).click()
  await page.getByRole("button", { name: "Create user", exact: true }).click()
  await page
    .getByRole("dialog")
    .getByRole("textbox", { name: "Name", exact: true })
    .fill("Browser viewer")
  await page.getByRole("dialog").getByRole("combobox", { name: "Group", exact: true }).click()
  await page.getByRole("option", { name: "Browser team", exact: true }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Save", exact: true }).click()
  const secretElement = page.locator(".identity-secret")
  await secretElement.waitFor()
  const toast = page.locator(".toast").last()
  await toast.waitFor()
  assert.ok(
    await toast.evaluate((element) => {
      const bounds = element.getBoundingClientRect()
      return element.contains(
        document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2),
      )
    }),
    "The modal backdrop covers the toast",
  )
  await toast.getByRole("button").click()
  assert.ok(await secretElement.isVisible(), "Dismissing a toast closed the modal")
  const viewerSecret = await secretElement.textContent()
  assert.ok(viewerSecret)
  await page.getByRole("dialog").locator("button").first().click()
  await page.getByRole("link", { name: "Pools", exact: true }).click()
  await page.getByRole("button", { name: "Create pool", exact: true }).first().click()
  const poolForm = page.locator("#create-pool-form")
  await poolForm.getByRole("textbox").first().fill("Browser shared pool")
  await poolForm.getByRole("combobox", { name: "Groups", exact: true }).click()
  await poolForm.getByRole("option", { name: "Browser team", exact: true }).click()
  await poolForm.getByRole("option", { name: "Default", exact: true }).click()
  await page.keyboard.press("Escape")
  await page.getByRole("dialog").locator("button[type=submit]").click()
  await page.locator(".one-time-secret").waitFor()
  const pools = await context.request.get(`${origin}/api/v1/pools`)
  assert.equal(pools.status(), 200)
  const pool = (await pools.json()).find((item) => item.name === "Browser shared pool")
  assert.ok(pool, "Created pool was not persisted")

  await context.clearCookies()
  await page.goto(`${origin}/login`)
  await page.locator('input[name="secret"]').fill(viewerSecret)
  await page.getByRole("button", { name: "Open console", exact: true }).click()
  await page.waitForURL(origin + "/")
  await page.getByText("Browser shared pool", { exact: true }).waitFor()
  assert.equal(await page.getByRole("button", { name: "Create pool", exact: true }).count(), 0)
  assert.equal(await page.getByRole("link", { name: "Users & groups", exact: true }).count(), 0)
  await page.goto(`${origin}/pools/${pool.id}`)
  await page.getByRole("tab", { name: "Tavily keys", exact: true }).click()
  assert.equal(await page.getByRole("button", { name: "Add key", exact: true }).count(), 0)
  await page.goto(`${origin}/settings`)
  await page.getByText("Login secret", { exact: true }).waitFor()
  assert.equal(await page.locator("input[type=url]").count(), 0)
  await page.goto(`${origin}/users`)
  await page.waitForURL(origin + "/")
  console.log("Identity browser flow passed against the real backend")
} finally {
  if (browser) await browser.close()
  if (server.exitCode === null) {
    server.kill("SIGTERM")
    await new Promise((resolve) => server.once("exit", resolve))
  }
  rmSync(testDir, { recursive: true, force: true })
}
