"use client"

import { useState } from "react"
import { usePathname } from "next/navigation"
import { useTranslations } from "next-intl"

import {
  APP_NAV_ITEMS,
  AppSidebar,
  isAppNavItemActive,
} from "./app-sidebar"
import { AppHeaderSlotProvider } from "./page-header-context"

interface AppShellProps {
  children: React.ReactNode
}

/** 主应用外壳：左侧分组侧边栏 + 右侧与 Logo 栏等高的统一 56px 顶栏。 */
export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname()
  const tNav = useTranslations("nav")
  const tCommon = useTranslations("common")
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [headerActionsContainer, setHeaderActionsContainer] =
    useState<HTMLDivElement | null>(null)

  const activeNavEntry = APP_NAV_ITEMS.find((navEntry) =>
    isAppNavItemActive(navEntry, pathname)
  )
  const topBarTitle = activeNavEntry
    ? tNav(activeNavEntry.labelKey)
    : tCommon("appName")

  return (
    <div className="flex h-svh overflow-hidden bg-muted/30">
      <AppSidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((collapsed) => !collapsed)}
      />
      <AppHeaderSlotProvider
        container={headerActionsContainer}
        topBarTitle={topBarTitle}
      >
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <header
            data-testid="app-top-bar"
            className="flex h-14 shrink-0 items-center justify-between gap-4 border-b bg-background px-6"
          >
            <h1 className="min-w-0 truncate text-base font-semibold tracking-tight text-foreground">
              {topBarTitle}
            </h1>
            <div
              ref={setHeaderActionsContainer}
              className="flex min-w-0 shrink-0 items-center gap-2"
            />
          </header>
          <main className="min-h-0 flex-1 overflow-auto">
            <div className="container mx-auto p-6 md:p-8">{children}</div>
          </main>
        </div>
      </AppHeaderSlotProvider>
    </div>
  )
}
