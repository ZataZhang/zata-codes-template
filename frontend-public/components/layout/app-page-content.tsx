import type { ComponentProps } from "react"

import { cn } from "@/lib/utils"

/** 登录后常规页面的阅读宽度与响应式留白；配置页使用窄栏。 */
export function AppPageContent({
  width = "standard",
  className,
  ...props
}: ComponentProps<"div"> & { width?: "standard" | "narrow" }) {
  return (
    <div
      className={cn(
        "mx-auto w-full min-w-0 px-4 py-6 md:p-8",
        width === "narrow" ? "max-w-2xl" : "container",
        className
      )}
      {...props}
    />
  )
}
