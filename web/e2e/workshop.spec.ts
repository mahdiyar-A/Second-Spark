import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('second-spark.tips-seen', '1'))
  await page.goto('/')
  await expect(page.getByRole('button', { name: /Open the USB-C power board/ })).toBeVisible()
})

test('a board broken on purpose becomes a case for a friend', async ({ page, request }) => {
  const planted = await request.post('/api/plants', { data: { board: 'usbc-power', part: 'C2', mode: 'short' } })
  const { code } = (await planted.json()) as { code: string }
  await page.goto('about:blank')
  await page.goto(`/#play=${code}`)
  await expect(page.getByRole('region', { name: 'What to do next' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Job ticket' })).toContainText('friend')
  await expect(page).toHaveURL(/#case=/)
})

test('a KiCad file becomes a board on the bench and stays after a reload', async ({ page }) => {
  await page.getByRole('button', { name: /Bring your own board/ }).click()
  await page.locator('input[type=file]').first().setInputFiles('../boards/stm32-mini/board.kicad_pcb')
  await page.getByRole('button', { name: /This is right/ }).click({ timeout: 15_000 })
  await expect(page.getByText(/hidden fault/i).first()).toBeVisible({ timeout: 15_000 })
  await page.reload()
  await page.getByRole('button', { name: /Bring your own board/ }).click()
  await expect(page.getByRole('button', { name: /remove/i }).first()).toBeVisible()
})
