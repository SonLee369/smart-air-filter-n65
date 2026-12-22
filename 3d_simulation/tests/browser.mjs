// Run after the production build with a local Chrome installation.
import { chromium } from 'playwright-core'
import { preview } from 'vite'
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
const server = await preview({ preview: { host: '127.0.0.1', port: 4173, strictPort: false, open: false } })
const errors = []
let browser
try {
  browser = await chromium.launch({ channel: 'chrome', headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', m => { if (m.type() === 'error' || /INVALID_OPERATION|WebGL:.*ERROR/.test(m.text())) errors.push(m.text()) })
  await page.goto(server.resolvedUrls.local[0])
  await page.waitForSelector('#markers .pin.selected')
  await mkdir('screenshots', { recursive: true })
  async function capture(name) {
    await page.waitForTimeout(1800)
    const status = await page.locator('.scene canvas').evaluate(el => {
      const gl = el.getContext('webgl2')
      return !!gl && !gl.isContextLost() && gl.getError() === 0 && el.width > 200
    })
    assert.ok(status, name)
    await page.screenshot({ path: 'screenshots/' + name + '.png' })
  }
  for (let j = 0; j < 8; j++) {
    await page.locator('.toolbar select').selectOption(String(j))
    await capture('camera-' + j)
  }
  await page.getByTitle('Ảnh thực địa').click()
  await page.locator('.photo.prototype img').evaluate(img => img.decode())
  await capture('node-reference')
  await page.getByRole('button', {name: 'Close', exact: true}).click()
  await page.locator('.nodeViews button').last().click()
  await page.locator('canvas.tft').waitFor()
  await capture('node-internal')
  await page.locator('.toolbar select').selectOption('0')
  await page.locator('.skies button').nth(1).click()
  for (let i = 8; i < 14; i++) {
    await page.locator('.toolbar select').selectOption(String(i))
    await capture('street-' + i)
    await page.getByTitle('Ảnh thực địa').click()
    await page.locator('.photo.street img').evaluate(img => img.decode())
    await capture('street-overlay-' + i)
    await page.getByRole('button', {name: 'Close', exact: true}).click()
  }
  await page.locator('.toolbar select').selectOption('0')
  for (const i of [1, 2, 0]) {
    await page.locator('.skies button').nth(i).click()
    await capture('lighting-' + i)
  }
  await page.getByTitle('Bản đồ PM2.5').click()
  await page.getByRole('button', { name: 'LoRa', exact: true }).last().click()
  await capture('heatmap')
  await page.locator('.tabs button').nth(2).click()
  await capture('forecast')
  await page.locator('.dataBtn').click()
  await page.getByText('Chạy CSV mẫu 24 giờ').click()
  await page.locator('.live').filter({ hasText: 'Replay' }).waitFor()
  await page.locator('.lang').click()
  await page.locator('.speeds button').last().click()
  await capture('daily')
  await page.reload()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await page.waitForSelector('.scene canvas')
  await capture('mobile')
  assert.deepEqual(errors, [])
  console.log('WebGL2 and UI smoke checks passed')
} finally {
  if (errors.length) console.error(errors)
  await browser?.close()
  server.httpServer.close()
}
