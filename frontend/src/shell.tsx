import { createContext, useContext, useEffect, useRef, useState } from "react"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom"

import { api, getToken, setToken, useQuery } from "./api.ts"
import { flushOutbox, outboxCount, rememberOnline, subscribeOutbox } from "./offline.ts"
import { Button } from "./components/ui/button.tsx"
import { formatDateTime } from "./format.ts"
import type { Meta, Notice, SessionUser } from "./types.ts"

const MetaContext = createContext<Meta | null>(null)

export function useMeta() {
  return useContext(MetaContext)
}

const MeContext = createContext<SessionUser | null>(null)

export function useMe() {
  return useContext(MeContext)
}

export function can(user: SessionUser | null, cap: string) {
  return Boolean(user?.capabilities.includes(cap))
}

type MenuId =
  | "summary"
  | "appeals"
  | "unassigned"
  | "orders"
  | "new-appeal"
  | "distribution"
  | "deals"
  | "calls"
  | "messages"
  | "contacts"
  | "logistics"
  | "directories"
  | "catalog"
  | "cash"
  | "kpi"

type MenuLink = { id: MenuId; to: string; label: string }

const MENU: MenuLink[] = [
  { id: "summary", to: "/", label: "Сводка" },
  { id: "appeals", to: "/appeals", label: "Обращения" },
  { id: "unassigned", to: "/appeals?unassigned=1", label: "Без агента" },
  { id: "orders", to: "/orders", label: "Заказы" },
  { id: "new-appeal", to: "/appeals/new", label: "Новая заявка" },
  { id: "distribution", to: "/distribution", label: "Распределение" },
  { id: "deals", to: "/deals", label: "Сделки" },
  { id: "calls", to: "/calls", label: "Звонки" },
  { id: "messages", to: "/messages", label: "Сообщения" },
  { id: "contacts", to: "/contacts", label: "Контакты" },
  { id: "logistics", to: "/logistics", label: "Логистика" },
  { id: "directories", to: "/directories", label: "Справочники" },
  { id: "catalog", to: "/catalog", label: "Каталог товаров и услуг" },
  { id: "cash", to: "/cash", label: "Моя касса" },
  { id: "kpi", to: "/kpi", label: "Показатели" },
]

const ROLE_MENU: Record<string, MenuId[]> = {
  dispatcher: [
    "summary",
    "orders",
    "new-appeal",
    "messages",
    "contacts",
    "directories",
  ],
  admin_logistician: ["summary", "orders", "logistics", "directories"],
  agent: ["orders"],
}

export function hasDirectorAccess(user: { roles: string[] } | null) {
  return Boolean(user?.roles.some((role) => role === "director" || role === "superadmin"))
}

export function agentOnly(user: SessionUser | null) {
  const roles = user?.roles ?? []
  return roles.includes("agent") && !hasDirectorAccess(user) && !roles.some((role) => role === "dispatcher" || role === "admin_logistician")
}

function withAgentLabels(item: MenuLink, user: SessionUser | null): MenuLink {
  if (!agentOnly(user)) return item
  if (item.id === "orders") return { ...item, label: "Мои заказы" }
  return item
}

export function menuFor(user: SessionUser | null): MenuLink[] {
  const roles = user?.roles ?? []
  if (hasDirectorAccess(user)) return MENU
  const ids: MenuId[] = []
  for (const role of ["dispatcher", "admin_logistician", "agent"]) {
    if (!roles.includes(role)) continue
    for (const id of ROLE_MENU[role] ?? []) {
      if (!ids.includes(id)) ids.push(id)
    }
  }
  return ids.flatMap((id) => {
    const item = MENU.find((link) => link.id === id)
    return item ? [withAgentLabels(item, user)] : []
  })
}

function menuActive(link: MenuLink, pathname: string, search: string) {
  const unassigned = new URLSearchParams(search).get("unassigned") === "1"
  if (link.id === "unassigned") return pathname === "/appeals" && unassigned
  if (link.id === "appeals") return (pathname === "/appeals" || /^\/appeals\/\d+/.test(pathname)) && !unassigned
  if (link.id === "new-appeal") return pathname === "/appeals/new"
  if (link.id === "summary") return pathname === "/"
  return pathname === link.to || pathname.startsWith(`${link.to}/`)
}

function NoticeBell() {
  const box = useQuery<{ unread: number; items: Notice[] }>("/api/notifications/", 20000)
  useEffect(() => {
    function refresh() {
      void box.reload(true)
    }
    window.addEventListener("ritual-refresh", refresh)
    return () => window.removeEventListener("ritual-refresh", refresh)
  }, [box.reload])
  const items = box.data?.items ?? []
  async function markRead(id: number) {
    await api("/api/notifications/", { method: "POST", body: { id } })
    await box.reload()
  }
  return (
    <div className="border-b border-line bg-cream px-4 py-2 text-sm md:px-8">
      <p>Уведомления{box.data?.unread ? `: ${box.data.unread} новых` : ""}</p>
      {items.length === 0 ? <p className="text-muted">Новых сообщений нет. Пуш и SMS не подключены.</p> : null}
      <div className="mt-1 space-y-1">
        {items.map((item) => (
          <p key={item.id} className="flex flex-wrap items-baseline gap-x-2">
            {item.order_id ? (
              <Link to={`/orders/${item.order_id}?tab=logistics`} className="underline">
                {item.text}
              </Link>
            ) : (
              item.text
            )}
            <span className="text-muted">· {formatDateTime(item.created_at)}</span>
            <button type="button" className="min-h-9 px-2 underline" onClick={() => void markRead(item.id)}>
              Прочитано
            </button>
          </p>
        ))}
      </div>
    </div>
  )
}

export function Shell() {
  const navigate = useNavigate()
  const location = useLocation()
  const landingPath = useRef<string | null>(null)
  const [me, setMe] = useState<SessionUser | null>(null)
  // Finish the session check before loading dictionaries and background counters.
  const meta = useQuery<Meta>(me ? "/api/meta/" : null)
  const [reportSettled, setReportSettled] = useState(false)
  const [queued, setQueued] = useState(0)
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine)

  useEffect(() => {
    const sync = () => setQueued(outboxCount())
    sync()
    const stop = subscribeOutbox(sync)
    const on = () => {
      setOnline(true)
      void flushOutbox().then(sync)
    }
    const off = () => setOnline(false)
    window.addEventListener("online", on)
    window.addEventListener("offline", off)
    rememberOnline(on)
    return () => {
      stop()
      window.removeEventListener("online", on)
      window.removeEventListener("offline", off)
    }
  }, [])

  useEffect(() => {
    // The automatic landing route was selected using the profile we just loaded.
    // Consume this exception once, and recheck the profile on normal navigation.
    const landing = landingPath.current
    landingPath.current = null
    if (!getToken()) {
      navigate("/login", { replace: true })
      return
    }
    if (landing === location.pathname) return
    api<SessionUser>("/api/me/")
      .then((user) => setMe(user))
      .catch(() => {
        setToken(null)
        navigate("/login", { replace: true })
      })
  }, [navigate, location.pathname])
  const visibleLinks = menuFor(me)
  const waitForReport = location.pathname === "/" && hasDirectorAccess(me) && !reportSettled
  const showCounters = me && meta.data && !agentOnly(me) && !waitForReport
  const menuCounts = useQuery<Partial<Record<MenuId, number>>>(showCounters ? "/api/menu-counts/" : null, 20000)
  useEffect(() => {
    function refresh() {
      void menuCounts.reload(true)
    }
    window.addEventListener("ritual-refresh", refresh)
    return () => window.removeEventListener("ritual-refresh", refresh)
  }, [menuCounts.reload])

  useEffect(() => {
    if (!me) return
    const openLanding = (path: string) => {
      landingPath.current = path
      navigate(path, { replace: true })
    }
    if (agentOnly(me)) {
      const card = /^\/orders\/\d+$/.test(location.pathname)
      if (location.pathname !== "/orders" && !card) openLanding("/orders")
      return
    }
    if (location.pathname !== "/") return
    const links = menuFor(me)
    if (links.some((item) => item.id === "summary") || links.length === 0) return
    openLanding(links[0].to)
  }, [me, location.pathname, navigate])

  async function logout() {
    try {
      await api("/api/auth/logout/", { method: "POST", body: {} })
    } finally {
      setToken(null)
      navigate("/login", { replace: true })
    }
  }

  const desk = Boolean(me && agentOnly(me))

  return (
    <MetaContext.Provider value={meta.data}>
      <MeContext.Provider value={me}>
      <div className={desk ? "min-h-screen" : "min-h-screen md:grid md:grid-cols-[232px_1fr]"}>
        {desk ? null : (
        <aside className="hidden bg-pine text-cream md:flex md:flex-col">
          <div className="px-5 py-6">
            <img src="/brand-mark.png" alt="" width={48} height={48} className="h-12 w-12 rounded-md bg-white object-contain" />
            <p className="mt-3 text-[11px] tracking-[0.18em] uppercase text-cream/70">Ритуальная служба</p>
            <p className="mt-1 font-serif text-3xl">Кабинет</p>
          </div>
          <nav className="flex flex-1 flex-col gap-1 px-3">
            {visibleLinks.map((link) => (
              <NavLink
                key={link.id}
                to={link.to}
                end={link.id === "summary"}
                className={() =>
                  `rounded-lg px-3 py-2 text-sm ${menuActive(link, location.pathname, location.search) ? "bg-white/15 text-white" : "text-cream/80 hover:bg-white/10"}`
                }
              >
                <span className="flex items-center justify-between gap-2">
                  <span>{link.label}</span>
                  {menuCounts.data?.[link.id] ? (
                    <span className="rounded-full bg-white/20 px-1.5 text-xs tabular-nums">{menuCounts.data[link.id]}</span>
                  ) : null}
                </span>
              </NavLink>
            ))}
          </nav>
          <div className="px-5 py-4 text-sm text-cream/80">
            <p>{me?.name || "Сотрудник"}</p>
            <p className="text-cream/60">{me?.role_labels.join(", ") || "Роль не назначена"}</p>
            <button type="button" className="mt-2 text-cream underline" onClick={() => void logout()}>
              Выйти
            </button>
          </div>
        </aside>
        )}
        <div className="min-w-0">
          {desk ? null : (
          <header className="border-b border-line bg-pine pt-[env(safe-area-inset-top)] text-cream md:hidden">
            <div className="flex items-center justify-between px-4 py-3">
              <p className="flex items-center gap-2 font-serif text-2xl">
                <img src="/brand-mark.png" alt="" width={32} height={32} className="h-8 w-8 rounded-md bg-white object-contain" />
                Кабинет
              </p>
              <button type="button" className="text-sm underline" onClick={() => void logout()}>
                Выйти
              </button>
            </div>
            <nav className="flex gap-1 overflow-x-auto px-3 pb-3">
              {visibleLinks.map((link) => (
                <NavLink
                  key={link.id}
                  to={link.to}
                  end={link.id === "summary"}
                  className={() =>
                    `shrink-0 rounded-full px-3 py-1 text-sm ${menuActive(link, location.pathname, location.search) ? "bg-white text-pine" : "text-cream/80"}`
                  }
                >
                  {link.label}
                  {menuCounts.data?.[link.id] ? ` ${menuCounts.data[link.id]}` : ""}
                </NavLink>
              ))}
            </nav>
          </header>
          )}
          {showCounters ? <NoticeBell /> : null}
          {!online || queued ? (
            <div className="border-b border-line bg-amber-soft px-4 py-2 text-sm text-amber md:px-8">
              {!online ? "Связи нет. " : ""}
              {queued
                ? `На устройстве ждёт отправки: ${queued}. Данные уйдут, когда появится связь.`
                : "Открытые экраны остаются из последней загрузки."}
            </div>
          ) : null}
          {desk ? null : (
          <div className="border-b border-line bg-paper px-4 py-2 text-sm text-ink md:px-8">
            {!me
              ? "Загружаю кабинет…"
              : me.role_labels.length
                ? `Доступ: ${me.role_labels.join(", ")}. Разделы, которых нет в меню, для этой роли закрыты.`
                : "Роль не назначена. Доступ к разделам закрыт."}
          </div>
          )}
          <main className={desk ? "min-h-screen bg-[#ebe6dc]" : "px-4 py-5 md:px-8 md:py-7"}>
            {meta.loading || !me ? <p className="text-sm text-muted">Загружаю кабинет…</p> : null}
            {meta.error ? (
              <div role="alert" className="text-sm text-clay">
                Не удалось открыть кабинет. {meta.error}
                <Button className="mt-3" variant="outline" onClick={() => void meta.reload()}>
                  Повторить
                </Button>
              </div>
            ) : null}
            {meta.data && me ? <Outlet context={setReportSettled} /> : null}
          </main>
        </div>
      </div>
      </MeContext.Provider>
    </MetaContext.Provider>
  )
}
