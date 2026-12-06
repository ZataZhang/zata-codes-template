import { expect, test } from '@playwright/test'
import { getAdminBaseUrl } from '../../support/env'
import { expectReadable } from '../../support/text-contrast'

for (const theme of ['light', 'dark'] as const) {
  test(`后台登录表单在 ${theme} 主题下文字可读`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' })
    await page.goto(`${getAdminBaseUrl()}/sign-in`)
    await expect(page.locator('html')).toHaveClass(new RegExp(theme))
    const identifier = page.getByTestId('admin-login-identifier-input')
    const password = page.getByTestId('admin-login-password-input')
    const submit = page.getByTestId('admin-login-submit-button')
    const form = page.locator('form').filter({ has: identifier })
    await expectReadable(form.getByText('Username / Email', { exact: true }), '账号标签')
    await expectReadable(identifier, '账号占位文字', '::placeholder')
    await expectReadable(password, '密码占位文字', '::placeholder')
    await identifier.fill('contrast@example.org')
    await expectReadable(identifier, '输入的账号')
    await expectReadable(submit, '登录按钮')
    await submit.click()
    const error = form.locator('[data-slot="form-message"]')
    await expect(error).toHaveText('Please enter your password')
    await expectReadable(error, '密码必填提示')
  })
}
