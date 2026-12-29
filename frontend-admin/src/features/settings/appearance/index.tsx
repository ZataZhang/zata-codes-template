import { fonts } from '@/config/fonts'
import { useTranslation } from 'react-i18next'
import { useFont } from '@/context/font-provider'
import { buttonVariants } from '@/components/ui/button'
import { ThemeConfig } from '@/components/config-drawer'
import { AdminPageShell } from '@/features/shared/admin-page-shell'

/** 字体和主题直接保存到当前浏览器。 */
export function SettingsAppearance() {
  const { t } = useTranslation()
  const { font, setFont } = useFont()

  return (
    <AdminPageShell
      title={t('nav.appearance')}
      description={t('settings.description')}
    >
      <label className='flex flex-col items-start gap-2 text-sm font-medium'>
        {t('settings.font')}
        <select
          className={buttonVariants({ variant: 'outline' })}
          value={font}
          onChange={(event) => {
            const selectedFont = fonts.find(
              (name) => name === event.target.value
            )
            if (selectedFont) setFont(selectedFont)
          }}
        >
          {fonts.map((name) => (
            <option key={name} value={name}>
              {name === 'system' ? t('commandMenu.system') : name}
            </option>
          ))}
        </select>
      </label>
      <ThemeConfig />
    </AdminPageShell>
  )
}
