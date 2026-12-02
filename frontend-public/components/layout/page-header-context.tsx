"use client"

import { createContext, useContext, type ReactNode } from "react"
import { createPortal } from "react-dom"

type AppHeaderContextValue = {
  container: HTMLDivElement | null
  topBarTitle: string | null
}

const AppHeaderSlotContext = createContext<AppHeaderContextValue>({
  container: null,
  topBarTitle: null,
})

/** 为 AppShell 统一顶栏提供当前标题与右侧操作区 Portal 容器上下文。 */
export function AppHeaderSlotProvider({
  container,
  topBarTitle,
  children,
}: {
  container: HTMLDivElement | null
  topBarTitle: string
  children: ReactNode
}): React.JSX.Element {
  return (
    <AppHeaderSlotContext.Provider value={{ container, topBarTitle }}>
      {children}
    </AppHeaderSlotContext.Provider>
  )
}

/** 读取 AppShell 统一顶栏的上下文（供子页头组件判断是否省略重复标题）。 */
export function useAppHeaderContext(): AppHeaderContextValue {
  return useContext(AppHeaderSlotContext)
}

/** 将当前页面的主操作或状态控件挂载到 AppShell 统一顶栏右侧。 */
export function AppHeaderSlot({
  children,
}: {
  children: ReactNode
}): React.JSX.Element | null {
  const { container } = useContext(AppHeaderSlotContext)
  if (!container) return null
  return createPortal(children, container)
}
