import { expect, test, type Page } from '@playwright/test'

const demos = (page: Page) => page.getByRole('navigation', { name: 'Ways to start' }).getByRole('button', { name: 'Demos' })
const first = (page: Page) => page.getByRole('button', { name: 'Start with this one' })

test('a demo can be worked through with the keyboard alone', async ({ page }) => {
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  await page.goto('/')
  await demos(page).press('Enter')
  const start = first(page)
  await expect(start).toBeVisible()
  await start.focus()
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
  const docket = page.getByRole('dialog', { name: /Result|Findings/ })
  await expect(docket).toBeVisible()
  // Enter swaps the part, takes every reading again and closes the case.
  const sheet = page.getByRole('dialog', { name: 'Case file' })
  for (let i = 0; i < 90 && (await page.getByRole('dialog').count()) && !(await sheet.isVisible()); i++) {
    await page.keyboard.press('Enter')
    await page.waitForTimeout(350)
  }
  await expect(sheet).toBeVisible({ timeout: 15_000 })
  await expect(sheet).toContainText(/Fault found|Not found|Left open/)
  // The drawer already holds the case while its bench is still open.
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Closed cases' }).press('Enter')
  const shelf = page.getByRole('dialog', { name: 'Closed cases' })
  await expect(shelf.getByRole('listitem').first()).toContainText('USB-C power board')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'All boards' }).press('Enter')
  await expect(start).toBeVisible()
  expect(problems).toEqual([])
})

test('says so plainly when the server is down', async ({ page }) => {
  await page.route(/:\d+\/api\//, (route) => route.abort())
  await page.goto('/')
  await expect(page.getByRole('alertdialog')).toContainText('not answering')
  await page.unroute(/:\d+\/api\//)
  await page.getByRole('button', { name: 'Try again' }).press('Enter')
  await expect(page.getByRole('heading', { name: /Your board stopped working/ })).toBeVisible()
})

test('the drawer: type, walk with the arrows, and put a board on the bench', async ({ page }) => {
  await page.goto('/')
  const drawer = page.getByRole('region', { name: 'Board library' })
  await expect(drawer.getByRole('button', { name: /^Uno-style board/ })).toBeVisible()
  await page.keyboard.press('/')
  await page.keyboard.type('stm32 mini')
  await expect(drawer.getByRole('button', { name: /^Uno-style board/ })).toBeHidden()
  await expect(page.getByRole('complementary', { name: 'The board you picked' })).toContainText('STM32 mini controller')
  await page.keyboard.press('Escape')
  await page.keyboard.press('ArrowDown')
  const at = () => page.evaluate(() => document.activeElement?.getAttribute('data-lot'))
  const from = await at()
  expect(from).toBeTruthy()
  await page.keyboard.press('Home')
  const home = await at()
  await page.keyboard.press('ArrowRight')
  expect(await at()).not.toBe(home)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status').filter({ hasText: 'is on the workbench' })).toBeAttached({ timeout: 15_000 })
})

for (const [width, height] of [[390, 844], [820, 1180], [1280, 720], [1440, 900]]) {
  test(`nothing scrolls sideways at ${width} by ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await page.goto('/')
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight)
    await expect(page.getByRole('region', { name: 'Board library' })).toBeVisible()
    expect(await fits()).toBe(true)
    await demos(page).click()
    await first(page).click()
    await expect(page.getByRole('region', { name: 'What to do next' })).toBeVisible()
    expect(await fits()).toBe(true)
  })
}
