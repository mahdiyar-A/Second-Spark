import { expect, test } from '@playwright/test'

test('a practice case can be solved with the keyboard alone', async ({ page }) => {
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  await page.goto('/')
  const first = page.getByRole('button', { name: /Open the USB-C power board/ })
  await expect(first).toBeVisible()
  for (let i = 0; i < 10 && !(await first.evaluate((el) => el === document.activeElement)); i++) await page.keyboard.press('Tab')
  await expect(first).toBeFocused()
  await page.keyboard.press('Enter')

  const slip = page.getByRole('region', { name: 'What to do next' })
  await expect(slip).toBeVisible()
  const status = page.getByRole('status').first()
  await page.keyboard.press('1')
  await expect(page.getByRole('complementary', { name: /The case against/ })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.keyboard.press('/')
  await page.keyboard.type('U1')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('complementary', { name: 'The case against U1' })).toBeVisible()
  await page.keyboard.press('Escape')

  for (let i = 0; i < 400; i++) {
    const kind = await slip.getAttribute('data-kind')
    if (kind === 'verdict') break
    if (kind === 'wait') {
      await page.waitForTimeout(100)
      continue
    }
    await page.keyboard.press('Enter')
    await expect(slip).not.toHaveAttribute('data-kind', kind!)
  }
  await expect(slip).toHaveAttribute('data-kind', 'verdict')
  await expect(status).toContainText('Most likely now')
  await page.keyboard.press('Enter')
  const docket = page.getByRole('dialog', { name: /Verdict|Findings/ })
  await expect(docket).toBeVisible()
  // Enter swaps the part, takes every reading again and closes the case.
  const sheet = page.getByRole('dialog', { name: 'Case file' })
  for (let i = 0; i < 90 && (await page.getByRole('dialog').count()) && !(await sheet.isVisible()); i++) {
    await page.keyboard.press('Enter')
    await page.waitForTimeout(350)
  }
  await expect(sheet).toBeVisible({ timeout: 15_000 })
  await expect(sheet).toContainText(/Solved|Not solved/)
  // The drawer already holds the case while its bench is still open.
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Closed cases' }).press('Enter')
  const shelf = page.getByRole('dialog', { name: 'Closed cases' })
  await expect(shelf.getByRole('listitem').first()).toContainText('USB-C power board')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'All cases' }).press('Enter')
  await expect(first).toBeVisible()
  expect(problems).toEqual([])
})

test('says so plainly when the server is down', async ({ page }) => {
  await page.route(/:\d+\/api\//, (route) => route.abort())
  await page.goto('/')
  await expect(page.getByRole('alertdialog')).toContainText('not answering')
  await page.unroute(/:\d+\/api\//)
  await page.getByRole('button', { name: 'Try again' }).press('Enter')
  await expect(page.getByRole('button', { name: /Open the USB-C power board/ })).toBeVisible()
})

test('a real board: readings are typed in and nothing is simulated', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Fix a real board' }).click()
  await page.getByLabel('What I plug into the header gets no power').check()
  await page.getByRole('button', { name: 'Open the case' }).click()
  const slip = page.getByRole('region', { name: 'What to do next' })
  await expect(slip).toBeVisible()
  if ((await slip.getAttribute('data-kind')) === 'cover') await page.keyboard.press('Enter')
  await expect(slip).toHaveAttribute('data-kind', 'enter')
  await slip.getByRole('button', { name: 'other tests' }).click()
  await page.getByRole('button', { name: /^Ohms across R1/ }).click()
  await page.getByLabel('Your meter shows').fill('5.1k')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('region', { name: 'Clues' })).toContainText('5.10 kΩ')
})

for (const [width, height] of [[390, 844], [820, 1180], [1280, 720], [1440, 900]]) {
  test(`nothing scrolls sideways at ${width} by ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await page.goto('/')
    await page.getByRole('button', { name: /Open the USB-C power board/ }).click()
    await expect(page.getByRole('region', { name: 'What to do next' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight)).toBe(true)
  })
}
