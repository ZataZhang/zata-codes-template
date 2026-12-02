"use client"

import type { ReactNode } from "react"

import { cn } from "@/lib/utils"

type EmptyStateProps = {
  icon?: ReactNode
  title?: ReactNode
  description?: ReactNode
  action?: ReactNode
  className?: string
}

/** 统一空态占位组件（图标 + 可选标题 + 说明文案 + 可选主操作按钮）。 */
export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps): React.JSX.Element {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center px-6 py-14 text-center text-muted-foreground",
        className
      )}
    >
      {icon ? (
        <div className="mb-3 text-muted-foreground/70 [&>svg]:size-10">
          {icon}
        </div>
      ) : null}
      {title ? (
        <h2 className="text-base font-semibold text-foreground">{title}</h2>
      ) : null}
      {description ? (
        <p className="mt-1.5 max-w-sm text-sm text-muted-foreground">
          {description}
        </p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  )
}
