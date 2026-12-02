"use client"

import { useState } from "react"
import { useMediaQuery } from "@base-ui/react/unstable-use-media-query"
import { usePathname } from "next/navigation"
import { useTranslations } from "next-intl"

import {
  APP_NAV_ITEMS,
  AppSidebar,
  MobileAppNavigation,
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
  const isDesktop = useMediaQuery("(min-width: 48rem)", {})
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
      {isDesktop && (
        <AppSidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((collapsed) => !collapsed)}
        />
      )}
      <AppHeaderSlotProvider
        container={headerActionsContainer}
        topBarTitle={topBarTitle}
      >
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <header
            data-testid="app-top-bar"
            className="flex h-14 shrink-0 items-center gap-2 border-b bg-background px-4 md:gap-4 md:px-6"
          >
            {!isDesktop && <MobileAppNavigation key={pathname} />}
            <h1 className="min-w-0 flex-1 truncate text-base font-semibold tracking-tight text-foreground">
              {topBarTitle}
            </h1>
            <div
              ref={setHeaderActionsContainer}
              className="flex min-w-0 shrink-0 items-center gap-2"
            />
          </header>
          <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-auto">
            {children}
          </main>
        </div>
      </AppHeaderSlotProvider>
    </div>
  )
}
