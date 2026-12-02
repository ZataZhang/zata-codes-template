"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { useTranslations } from "next-intl"
import {
  Bot,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
} from "lucide-react"

import { LanguageSwitcher } from "@/components/language-switcher"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export type AppNavItem = {
  href: string
  labelKey: string
  icon: typeof LayoutDashboard
}

export type AppNavGroup = {
  groupKey: "general" | "system"
  items: readonly AppNavItem[]
}

/** 侧边栏分组导航：派生项目按模块频率扩展分组，避免一级菜单扁平堆叠。 */
export const APP_NAV_GROUPS: readonly AppNavGroup[] = [
  {
    groupKey: "general",
    items: [
      { href: "/app/dashboard", labelKey: "dashboard", icon: LayoutDashboard },
      { href: "/app/agents", labelKey: "agents", icon: Bot },
    ],
  },
  {
    groupKey: "system",
    items: [{ href: "/app/settings", labelKey: "settings", icon: Settings }],
  },
]

export const APP_NAV_ITEMS: readonly AppNavItem[] = APP_NAV_GROUPS.flatMap(
  (group) => group.items
)

/** 判断导航项是否为当前路由最精确的激活项。 */
export function isAppNavItemActive(
  navEntry: AppNavItem,
  pathname: string | null
): boolean {
  if (!pathname) return false
  const isItemPathActive =
    pathname === navEntry.href || pathname.startsWith(`${navEntry.href}/`)
  if (!isItemPathActive) return false
  return !APP_NAV_ITEMS.some(
    (candidateNavItem) =>
      candidateNavItem.href !== navEntry.href &&
      candidateNavItem.href.startsWith(`${navEntry.href}/`) &&
      (pathname === candidateNavItem.href ||
        pathname.startsWith(`${candidateNavItem.href}/`))
  )
}

/** 应用主侧边栏（支持分组导航与用户手动折叠）。 */
export function AppSidebar({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean
  onToggleCollapse: () => void
}) {
  const pathname = usePathname()
  const t = useTranslations("nav")
  const tCommon = useTranslations("common")

  return (
    <aside
      className={cn(
        "flex h-svh shrink-0 flex-col border-r bg-sidebar transition-[width] duration-150",
        collapsed ? "w-16" : "w-60"
      )}
    >
      <div
        className={cn(
          "flex h-14 items-center border-b",
          collapsed ? "justify-center px-2" : "justify-between px-4"
        )}
      >
        {!collapsed ? (
          <div className="flex min-w-0 items-center gap-2">
            <span className="size-6 shrink-0 rounded-md bg-primary" />
            <span className="truncate font-semibold text-sidebar-foreground">
              {tCommon("appName")}
            </span>
          </div>
        ) : null}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={onToggleCollapse}
          aria-label={collapsed ? t("expandSidebar") : t("collapseSidebar")}
          title={collapsed ? t("expandSidebar") : t("collapseSidebar")}
          className="size-8 shrink-0 text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-foreground"
        >
          {collapsed ? (
            <PanelLeftOpen aria-hidden="true" className="size-4" />
          ) : (
            <PanelLeftClose aria-hidden="true" className="size-4" />
          )}
        </Button>
      </div>
      <nav
        className={cn(
          "min-h-0 flex-1 overflow-y-auto",
          collapsed ? "p-2" : "p-3"
        )}
      >
        <div className={collapsed ? "space-y-2" : "space-y-4"}>
          {APP_NAV_GROUPS.map((group, groupIndex) => (
            <div key={group.groupKey}>
              {collapsed ? (
                groupIndex > 0 ? (
                  <div
                    aria-hidden="true"
                    className="mx-1 mb-2 h-px bg-sidebar-border"
                  />
                ) : null
              ) : (
                <p className="mb-1 px-3 text-[11px] font-medium tracking-wide text-sidebar-foreground/55">
                  {t(`groups.${group.groupKey}`)}
                </p>
              )}
              <ul className="space-y-1">
                {group.items.map((navEntry) => {
                  const isActive = isAppNavItemActive(navEntry, pathname)
                  return (
                    <li key={navEntry.href}>
                      <Link
                        href={navEntry.href}
                        aria-label={collapsed ? t(navEntry.labelKey) : undefined}
                        title={collapsed ? t(navEntry.labelKey) : undefined}
                        className={cn(
                          "flex items-center rounded-lg py-2 text-sm font-medium transition-colors",
                          collapsed ? "justify-center px-0" : "gap-3 px-3",
                          isActive
                            ? "bg-sidebar-primary text-sidebar-primary-foreground"
                            : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                        )}
                      >
                        <navEntry.icon className="size-4 shrink-0" />
                        <span className={collapsed ? "sr-only" : undefined}>
                          {t(navEntry.labelKey)}
                        </span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </div>
          ))}
        </div>
      </nav>
      <div className="border-t p-3">
        <LanguageSwitcher />
      </div>
    </aside>
  )
}
