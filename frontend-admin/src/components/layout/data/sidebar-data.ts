import { type TFunction } from 'i18next'
import {
  Palette,
  Settings,
  UserCog,
  Users,
  Activity,
  Building2,
  UserRoundCog,
  Bot,
  ShieldCheck,
} from 'lucide-react'
import type { AdminRole } from '@/api/auth'
import { type NavGroup } from '../types'

/**
 * 构造随语言变化的侧边栏导航分组。
 *
 * 标题不再写死在数据里，而是通过 i18next 的 `t` 读取 `nav` 命名空间，因此语言
 * 切换后侧边栏会随组件重渲染一起更新。调用方每次渲染都重新构造即可——这里只是
 * 组装对象字面量，没有需要缓存的昂贵计算。
 *
 * @param t - i18next 翻译函数（默认命名空间为 `translation`）。
 * @returns 已按当前语言翻译的导航分组。
 */
export function createNavGroups(
  t: TFunction,
  role: AdminRole | null = null
): NavGroup[] {
  if (role === 'org' || role === null) {
    return [
      {
        title: t('nav.general'),
        items: [
          { title: t('nav.agents'), url: '/agents', icon: Bot },
          { title: t('nav.users'), url: '/users', icon: Users },
        ],
      },
    ]
  }

  return [
    {
      title: t('nav.general'),
      items: [
        {
          title: t('nav.users'),
          url: '/users',
          icon: Users,
        },
        {
          title: t('nav.registration'),
          url: '/registration',
          icon: UserRoundCog,
        },
        {
          title: t('nav.organizations'),
          url: '/organizations',
          icon: Building2,
        },
        {
          title: t('nav.admins'),
          url: '/admins',
          icon: UserCog,
        },
        {
          title: t('nav.runTracing'),
          url: '/run-tracing',
          icon: Activity,
        },
        {
          title: t('nav.a2aApprovals'),
          url: '/a2a-approvals',
          icon: ShieldCheck,
        },
      ],
    },
    {
      title: t('nav.other'),
      items: [
        {
          title: t('nav.settings'),
          icon: Settings,
          items: [
            {
              title: t('nav.appearance'),
              url: '/settings/appearance',
              icon: Palette,
            },
          ],
        },
      ],
    },
  ]
}
