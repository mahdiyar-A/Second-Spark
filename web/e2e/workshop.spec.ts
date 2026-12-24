import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('second-spark.tips-seen', '1'))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Your board stopped working. Find out why.' })).toBeVisible()
})

test('there are exactly three demos, and each says the fault is simulated', async ({ page }) => {
  await page.getByRole('button', { name: 'Demos' }).click()
  await expect(page.getByText('What it shows:')).toHaveCount(3)
  await expect(page.getByText(/The fault on each is simulated/)).toBeVisible()
})

test('a shared link opens the case somebody set up', async ({ page, request }) => {
  const planted = await request.post('/api/plants', { data: { board: 'usbc-power', part: 'C2', mode: 'short' } })
  const { code } = (await planted.json()) as { code: string }
  await page.goto('about:blank')
  await page.goto(`/#play=${code}`)
  await expect(page.getByRole('region', { name: 'What to do next' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Job ticket' })).toContainText('simulated')
  await expect(page).toHaveURL(/#case=/)
})

test('boards looked for by description come forward with a reason', async ({ page }) => {
  await page.route('**/api/library/find', (route) => route.fulfill({ json: { matches: [{ id: 'esp32-dev', why: 'It has WiFi.' }], text: 'One board here has WiFi.', source: 'rule-based' } }))
  await page.getByLabel('Which board is it?').fill('the thing that joins my wifi')
  await page.keyboard.press('Enter')
  const fits = page.getByRole('region', { name: 'Boards that fit your words' })
  await expect(fits).toContainText('One board here has WiFi.')
  await expect(fits.getByRole('button', { name: /ESP32 board.*It has WiFi/ })).toHaveAttribute('aria-pressed', 'true')
})

test('a KiCad file becomes a board on the bench and stays after a reload', async ({ page }) => {
  await page.getByRole('button', { name: 'Upload a board' }).click()
  await page.locator('input[type=file]').first().setInputFiles('../boards/stm32-mini/board.kicad_pcb')
  await page.getByRole('button', { name: 'This is right' }).click({ timeout: 15_000 })
  await expect(page.getByRole('button', { name: 'Put it on the bench' })).toBeVisible({ timeout: 15_000 })
  await page.reload()
  const yours = page.getByRole('region', { name: 'Yours' })
  await expect(yours.getByRole('button')).toHaveCount(1)
  await yours.getByRole('button').click()
  await page.getByRole('button', { name: 'Put it on the bench' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'is on the workbench' })).toBeAttached({ timeout: 15_000 })
})

test('a photo names the boards it could be, and its markings start a map', async ({ page }) => {
  await page.route('**/api/library/photo', (route) => route.fulfill({ json: {
    seen: { name: '', prints: ['CHG'], chips: [{ marking: 'ATSAMD21G18', is: 'chip' }], plug: 'Micro USB', colour: 'black', lights: 1, marks: [] },
    matches: [{ id: 'lib-adafruit-feather-m0-basic', name: 'Adafruit Feather M0 Basic', why: 'It has the same main chip, ATSAMD21G18.' }],
    draft: { name: '', plug: 'Micro USB', makers: [{ marking: 'AP2112K-3.3', into: 5, out: 3.3 }], chips: ['ATSAMD21G18'], lights: 1 }, source: 'a test',
  } }))
  await page.goto('/')
  await page.getByRole('button', { name: 'Show a photo' }).click()
  await page.getByRole('button', { name: 'Use a sample picture' }).click()
  await expect(page.getByRole('heading', { name: 'This looks like the Adafruit Feather M0 Basic.' })).toBeFocused()
  await page.getByRole('button', { name: 'Start a map with these' }).click()
  await expect(page.getByPlaceholder('AMS1117-3.3')).toHaveValue('AP2112K-3.3')
  await expect(page.getByPlaceholder('ATmega328P')).toHaveValue('ATSAMD21G18')
})
