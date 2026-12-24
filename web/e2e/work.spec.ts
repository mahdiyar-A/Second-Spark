import { expect, test, type Page } from '@playwright/test'

const cites = [
  { n: 1, kind: 'part', label: 'U1, the regulator', detail: '', url: '', parts: ['U1'], nets: [] },
  { n: 2, kind: 'web', label: 'AP2112K datasheet', detail: '', url: 'https://example.com/ap2112k.pdf', parts: [], nets: [] },
]

async function lay(page: Page, board = 'usbc-power') {
  await page.addInitScript(() => localStorage.setItem('second-spark.tips-seen', '1'))
  await page.route('**/boards/*/notes', (route) => route.fulfill({ json: { source: 'rule-based', notes: [{ text: 'U1 makes the 3.3 V rail [1].', cites }] } }))
  await page.route('**/boards/*/ask', (route) => route.fulfill({ json: {
    text: 'U1 turns 5 V into 3.3 V [1]. It can pass 600 mA [2].', source: 'rule-based', cites, steps: ['Read the netlist'], follow: ['How do I test C2?'],
    blocked: [{ text: 'U9 is burnt.', reasons: ['There is no U9 on this board.'] }],
  } }))
  await page.goto(`/#board=${board}`)
  await expect(page.getByLabel('My meter shows')).toBeVisible({ timeout: 20_000 })
}
const readings = (page: Page) => page.getByRole('region', { name: 'My readings' })
async function type(page: Page, value: string, count: number) {
  await page.keyboard.type(value)
  await page.keyboard.press('Enter')
  await expect(readings(page).getByRole('listitem')).toHaveCount(count)
}

test('two readings by keyboard show what is off, and the step by step search starts from them', async ({ page }) => {
  await lay(page)
  await expect(page.getByText('Start here')).toBeVisible()
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('My meter shows')).toBeFocused()
  await type(page, '60k', 1)
  await type(page, '1.2', 2)
  await expect(readings(page).getByText('Fine')).toBeVisible()
  await expect(readings(page).getByText('Too low')).toBeVisible()
  await expect(page.getByRole('region', { name: 'What it could be' }).getByRole('listitem').first()).toContainText('%')
  await page.getByRole('button', { name: 'Find the fault step by step' }).focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#case=/)
  await page.getByRole('button', { name: 'Back to the workbench' }).click()
  await expect(readings(page).getByRole('listitem')).toHaveCount(2)
})

test('the work is still there after a reload, and an older step can be taken up again', async ({ page }) => {
  await lay(page)
  await page.keyboard.press('Enter')
  await type(page, '60k', 1)
  await type(page, 'OL', 2)
  await page.waitForTimeout(600) // written to the browser's store a moment later
  await page.reload()
  await expect(readings(page).getByRole('listitem')).toHaveCount(2)
  await page.getByRole('group', { name: 'Saved steps' }).getByRole('button', { name: /^Go back to/ }).last().click()
  await expect(readings(page).getByRole('listitem')).toHaveCount(1)
})

test('a part is found by name, looked at, and asked about', async ({ page }) => {
  await lay(page)
  await page.keyboard.press('/')
  await page.keyboard.type('u1')
  await page.keyboard.press('Enter')
  const tag = page.getByRole('dialog', { name: 'U1, details' })
  await expect(tag).toContainText('3.3 V rail')
  await tag.getByRole('button', { name: 'Ask about it' }).click()
  await page.keyboard.type('What does it do?')
  const sent = page.waitForRequest('**/boards/*/ask')
  await page.keyboard.press('Enter')
  expect((await sent).postDataJSON()).toMatchObject({ question: 'What does it do?', part: 'U1', outside: true })
  await expect(page.getByText('It can pass 600 mA')).toBeVisible()
  await expect(page.getByText('There is no U9 on this board.')).toBeAttached()
  await expect(page.getByRole('link', { name: /AP2112K datasheet/ }).first()).toHaveAttribute('href', 'https://example.com/ap2112k.pdf')
})

test('a board that lives in another browser is explained', async ({ page }) => {
  await page.goto('/#board=own-0123456789')
  await expect(page.getByText(/kept only in the browser it was opened in/).first()).toBeVisible({ timeout: 20_000 })
})

test('what is half typed stays when the fault finder answers late', async ({ page }) => {
  await lay(page)
  await page.route('**/boards/*/check', async (route) => { await new Promise((go) => setTimeout(go, 900)); await route.continue() })
  await page.keyboard.press('Enter')
  const checked = page.waitForResponse('**/boards/*/check')
  await type(page, '60k', 1)
  await page.keyboard.type('1.')
  await checked
  await page.waitForTimeout(300)
  await type(page, '2', 2)
  await expect(readings(page)).toContainText('1.2 Ω')
})

test('what happened, in plain words, becomes signs and readings to confirm', async ({ page }) => {
  await page.goto('/#board=esp32-dev')
  await page.getByRole('button', { name: /What is wrong with it/ }).click()
  await page.getByRole('textbox', { name: 'Say it in your own words' }).fill('The power light is off. 3.3 V only reads 0.4 V')
  await page.keyboard.press('Enter')
  const heard = page.getByRole('group', { name: 'What was understood' })
  await expect(heard.getByRole('checkbox')).toHaveCount(2)
  await heard.getByRole('checkbox', { name: /power light/ }).uncheck()
  await heard.getByRole('button', { name: 'Put it down' }).click()
  await expect(page.getByRole('region', { name: 'My readings' })).toContainText('0.40 V')
  await expect(page.getByRole('button', { name: /What is wrong with it/ })).toContainText('Say it or tick it')
})
