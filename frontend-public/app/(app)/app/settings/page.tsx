"use client"

import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { useTranslations } from "next-intl"

import { AppPageContent } from "@/components/layout/app-page-content"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { getCurrentSession, logout, type UserSession } from "@/lib/api/auth"

/** 展示当前账号信息和退出登录操作。 */
export default function SettingsPage() {
  const router = useRouter()
  const t = useTranslations("settings")
  const tAuth = useTranslations("auth")
  const tCommon = useTranslations("common")
  const [user, setUser] = useState<UserSession | null>(null)
  const [logoutState, setLogoutState] = useState<"idle" | "pending" | "failed">(
    "idle"
  )

  useEffect(() => {
    getCurrentSession()
      .then(setUser)
      .catch(() => router.replace("/login"))
  }, [router])

  /** 退出成功后返回首页；失败时保留当前会话信息，允许再次尝试。 */
  async function handleLogout() {
    setLogoutState("pending")
    try {
      await logout()
      router.replace("/")
    } catch {
      setLogoutState("failed")
    }
  }

  if (!user) {
    return (
      <AppPageContent
        width="narrow"
        role="status"
        className="text-sm text-muted-foreground"
      >
        {tCommon("loading")}
      </AppPageContent>
    )
  }

  const accountFields = [
    [tAuth("displayNameLabel"), user.display_name],
    [tAuth("emailLabel"), user.email],
  ]

  return (
    <AppPageContent width="narrow" className="space-y-6">
      <Card role="region" aria-labelledby="account-details-heading">
        <CardHeader>
          <CardTitle>
            <h2 id="account-details-heading">{t("accountDetails")}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="divide-y">
            {accountFields.map(([label, value]) => (
              <div
                key={label}
                className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4"
              >
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="wrap-anywhere">{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
        <CardFooter className="flex-wrap gap-3">
          <Button
            type="button"
            variant="outline"
            loading={logoutState === "pending"}
            onClick={handleLogout}
          >
            {t("signOut")}
          </Button>
          {logoutState === "failed" && (
            <p role="alert" className="text-sm text-destructive">
              {t("signOutFailed")}
            </p>
          )}
        </CardFooter>
      </Card>

      <Card role="region" aria-labelledby="about-template-heading">
        <CardHeader>
          <CardTitle>
            <h2 id="about-template-heading">{t("aboutTitle")}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          {t("aboutBody")}
        </CardContent>
      </Card>
    </AppPageContent>
  )
}
