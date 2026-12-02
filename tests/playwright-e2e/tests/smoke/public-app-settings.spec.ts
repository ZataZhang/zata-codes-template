import { expect, test } from '@playwright/test'

test.use({ locale: 'en-US' })

test('settings keeps the collapsed desktop navigation usable across routes', async ({ page }) => {
  await page.goto('/app/dashboard')
  await page.getByRole('button', { name: 'Collapse sidebar' }).click()
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Settings')
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()

  const languageOption = page.getByRole('button', { name: 'Chinese', exact: true })
  const sidebar = page.getByRole('complementary')
  // 语言按钮即使超出折叠栏也可能还在视口里，必须比较它与侧栏自身的边界。
  await expect.poll(async () => {
    const [buttonBounds, sidebarBounds] = await Promise.all([
      languageOption.boundingBox(),
      sidebar.boundingBox(),
    ])
    if (!buttonBounds || !sidebarBounds) return false
    const buttonRight = buttonBounds.x + buttonBounds.width
    const sidebarRight = sidebarBounds.x + sidebarBounds.width
    return buttonBounds.x >= sidebarBounds.x && buttonRight <= sidebarRight
  }).toBe(true)
  await languageOption.click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'zh')
})

test('mobile navigation releases the content area and restores keyboard focus', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/app/dashboard')
  const navigationTrigger = page.getByRole('button', { name: 'Open navigation' })
  const navigationDialog = page.getByRole('dialog', { name: 'Navigation' })
  await navigationTrigger.focus()
  await page.keyboard.press('Enter')
  await expect(navigationDialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(navigationDialog).toBeHidden()
  await expect(navigationTrigger).toBeFocused()

  await navigationTrigger.click()
  await navigationDialog.getByRole('link', { name: 'Settings' }).click()
  await expect(navigationDialog).toBeHidden()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Settings')
  const contentBounds = await page.getByRole('main').boundingBox()
  expect(contentBounds?.x).toBe(0)
  expect(contentBounds?.width).toBe(page.viewportSize()?.width)
})
