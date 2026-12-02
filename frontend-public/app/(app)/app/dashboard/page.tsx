"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { useTranslations } from "next-intl"
import { AppPageContent } from "@/components/layout/app-page-content"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { getCurrentSession, type UserSession } from "@/lib/api/auth"
import { Bot } from "lucide-react"

/** 展示当前工作区概览和账户设置入口。 */
export default function DashboardPage() {
  const t = useTranslations("dashboard")
  const tCommon = useTranslations("common")
  const [user, setUser] = useState<UserSession | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getCurrentSession()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <AppPageContent role="status" className="text-sm text-muted-foreground">
        {tCommon("loading")}
      </AppPageContent>
    )
  }

  return (
    <AppPageContent className="space-y-6">
      <div>
        <h2 className="text-base font-semibold">{t("title")}</h2>
        <p className="mt-1 text-sm wrap-anywhere text-muted-foreground">
          {user ? `${user.display_name} · ${user.email}` : t("signedIn")}
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot aria-hidden="true" className="size-5 text-muted-foreground" />
            {t("gettingStartedTitle")}
          </CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          {t("gettingStartedBody")}
        </CardContent>
      </Card>

      <div>
        <Button asChild variant="outline" size="sm">
          <Link href="/app/settings">{t("accountSettings")}</Link>
        </Button>
      </div>
    </AppPageContent>
  )
}
