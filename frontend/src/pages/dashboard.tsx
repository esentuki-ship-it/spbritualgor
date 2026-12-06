import { useState } from "react"
import { Link } from "react-router-dom"

import { api, useQuery } from "../api.ts"
import { Empty, FormError, FormSaved, Loading, LoadError, PageHeader, StatusText, toneFor } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { formatDateTime, formatMoney } from "../format.ts"
import { agentOnly, can, hasDirectorAccess, menuFor, useMe } from "../shell.tsx"
import type { AutomationSetting, Dashboard } from "../types.ts"

export function DashboardPage() {
  const me = useMe()
  const live = can(me, "appeals_all") || can(me, "appeals_pool")
  const board = useQuery<Dashboard>("/api/dashboard/", live ? 20000 : 0)
  const settings = useQuery<AutomationSetting[]>(can(me, "settings") ? "/api/automation/" : null)

  if (board.loading) return <Loading />
  if (board.error || !board.data) return <LoadError message={board.error || "Сводка не загрузилась."} onRetry={() => void board.reload()} />

  const data = board.data
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Сейчас"
        title={hasDirectorAccess(me) ? "Отчёт" : "Сводка"}
        text={
          hasDirectorAccess(me)
            ? "Все разделы кабинета на одной странице. Цвет показывает, где есть ожидание."
            : agentOnly(me)
              ? "В меню агента: свои сделки, каталог и свои заказы."
              : can(me, "appeals_all")
                ? "Список обращений обновляется сам. Суммы видны только тем, у кого есть финансы."
                : "Сводка по доступным вам записям."
        }
        action={
          menuFor(me).some((item) => item.id === "new-appeal") ? (
            <Button asChild>
              <Link to="/appeals/new">Новая заявка</Link>
            </Button>
          ) : null
        }
      />
      {hasDirectorAccess(me) ? <DirectorBoard data={data} /> : null}
      {hasDirectorAccess(me) ? null : (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {data.appeals ? <Metric label="Новые обращения" value={data.appeals.new} to="/appeals?status=new" /> : null}
        {data.appeals && can(me, "appeals_all") ? (
          <Metric label="Без агента" value={data.appeals.unassigned} to="/appeals?unassigned=1" />
        ) : null}
        <Metric label="Открытые задачи" value={data.tasks_open} hint={data.tasks_overdue ? `Просрочено: ${data.tasks_overdue}` : "Просроченных нет"} />
        {data.overlap_count !== null ? <Metric label="Пересечения в расписании" value={data.overlap_count} to="/logistics" /> : null}
      </div>
      )}
      {!hasDirectorAccess(me) && data.sources.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Источники, в том числе сайты</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 sm:grid-cols-2">
            {data.sources.map((source) => (
              <div key={source.id} className="rounded-lg bg-paper px-3 py-2">
                <p className="text-2xl">{source.count}</p>
                <p className="text-sm text-muted">{source.name}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {hasDirectorAccess(me) ? null : (
      <div className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
        {data.orders_by_stage.length ? (
          <Card>
            <CardHeader>
              <CardTitle>Заказы по этапам</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {data.orders_by_stage.map((item) => (
                <Link key={item.value} to={`/orders?stage=${item.value}`} className="rounded-lg bg-paper px-3 py-2">
                  <p className="text-2xl">{item.count}</p>
                  <p className="text-sm text-muted">{item.label}</p>
                </Link>
              ))}
            </CardContent>
          </Card>
        ) : null}
        {data.totals ? (
          <Card>
            <CardHeader>
              <CardTitle>Расчёты</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <Row label="Сумма заказов" value={formatMoney(data.totals.lines_total)} />
              <Row label="Оплачено" value={formatMoney(data.totals.paid)} />
              <Row label="Остаток" value={formatMoney(data.totals.remainder)} />
              <Row label="Наличные не сверены" value={`${formatMoney(data.totals.unreconciled_cash)} · ${data.totals.unreconciled_cash_count}`} />
              <Row label="Безнал не сверен" value={`${formatMoney(data.totals.unreconciled_cashless)} · ${data.totals.unreconciled_cashless_count}`} />
              <p className="text-xs text-muted">
                Оплата не переключает этап. Безнал в ожидании банка: {data.totals.awaiting_provider_count}. Эквайринг не подключён.
              </p>
            </CardContent>
          </Card>
        ) : null}
      </div>
      )}
      {data.change_requests?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Запросы на правку</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.change_requests.map((item) => (
              <Link key={item.id} to={`/orders/${item.order_id}`} className="block rounded-lg border border-line px-3 py-2 text-sm">
                {item.number}: {item.text}
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {data.cancellation_requests?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Запросы на аннуляцию</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.cancellation_requests.map((item) => (
              <Link key={item.id} to={`/orders/${item.id}`} className="block rounded-lg border border-line px-3 py-2 text-sm">
                {item.number}: {item.reason}
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {data.split_queue.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Заказы без передачи подрядчику</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.split_queue.map((item) => (
              <Link key={item.id} to={`/logistics?order=${item.id}`} className="block rounded-lg border border-line px-3 py-2 text-sm">
                {item.number}
                {item.needs_goods ? " · нет товаров Фавориту" : ""}
                {item.needs_transport ? " · нет транспорта" : ""}
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>Задания на сегодня</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {data.assignments_today.length === 0 ? (
            <Empty title="На сегодня заданий нет" text="Плановые выезды на другие дни видны в логистике." />
          ) : (
            data.assignments_today.map((item) => (
              <Link key={item.id} to={`/orders/${item.order}`} className="block rounded-lg border border-line px-3 py-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p>{item.work_type}</p>
                  <StatusText label={item.status_label} tone={toneFor(item.status)} />
                </div>
                <p className="text-sm text-muted">
                  {item.order_number} · {formatDateTime(item.planned_start)}
                  {item.conflicts.length ? ` · пересечений: ${item.conflicts.length}` : ""}
                </p>
              </Link>
            ))
          )}
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Последние изменения</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.recent_changes.length === 0 ? <p className="text-sm text-muted">История пока пуста.</p> : null}
            {data.recent_changes.map((item) => (
              <div key={item.id} className="text-sm">
                <p>
                  {item.field_label}: {item.old_value || "пусто"} → {item.new_value || "пусто"}
                </p>
                <p className="text-muted">
                  {item.actor_name || "Система"} · {formatDateTime(item.created_at)}
                </p>
              </div>
            ))}
          </CardContent>
        </Card>
        {can(me, "settings") ? (
          <SettingsCard settings={settings.data} error={settings.error} reload={() => void settings.reload()} />
        ) : null}
      </div>
    </div>
  )
}

const STAGE_TONE: Record<string, string> = {
  created: "bg-[#e7e5e4]",
  handed_to_agent: "bg-[#dbeafe]",
  in_work: "bg-[#f8f1df]",
  paid: "bg-[#d1fae5]",
  handed_to_contractors: "bg-[#ede9fe]",
  supplied: "bg-[#cffafe]",
  completed: "bg-[#e7f0eb]",
  cancelled: "bg-[#f8ebe6]",
}

function DirectorBoard({ data }: { data: Dashboard }) {
  const orderCount = data.orders_by_stage.reduce((sum, item) => sum + item.count, 0)
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Tile tone="bg-[#dbeafe]" title="Обращения" to="/appeals" value={data.appeals?.new ?? 0} hint="новые" />
      <Tile tone="bg-[#fde68a]" title="Без агента" to="/appeals?unassigned=1" value={data.appeals?.unassigned ?? 0} hint="ждут назначения" />
      <Tile tone="bg-[#e0e7ff]" title="В работе" to="/appeals?status=in_progress" value={data.appeals?.in_progress ?? 0} hint="обращения" />
      <Tile tone="bg-[#ffedd5]" title="Задачи" to="/" value={data.tasks_open} hint={data.tasks_overdue ? `просрочено ${data.tasks_overdue}` : "открытые"} />
      <Tile tone="bg-[#f8f1df]" title="Заказы" to="/orders" value={orderCount} hint="все этапы" />
      <Tile tone="bg-[#d1fae5]" title="Оплачено" to="/cash" value={data.totals?.paid ?? "0"} hint={data.totals ? `остаток ${data.totals.remainder}` : "суммы скрыты"} />
      <Tile tone="bg-[#cffafe]" title="Логистика" to="/logistics" value={data.overlap_count ?? data.assignments_today.length} hint={data.overlap_count ? "пересечения" : "заданий сегодня"} />
      <Tile tone="bg-[#f8ebe6]" title="Аннуляции" to="/orders?stage=cancelled" value={data.cancellation_requests.length} hint="ждут решения" />
      <Tile tone="bg-[#ede9fe]" title="Правки" to="/orders" value={data.change_requests.length} hint="запросы директору" />
      <Tile tone="bg-[#fce7f3]" title="Источники" to="/appeals" value={data.sources.length} hint="сайты и каналы" />
      <Tile tone="bg-[#fbcfe8]" title="Сделки" to="/deals" value="воронка" hint="передача агенту" />
      <Tile tone="bg-[#e7f0eb]" title="Каталог" to="/catalog" value="товары" hint="разделы и цены" />
      <Tile tone="bg-[#f6f1e8]" title="Справочники" to="/directories" value="база" hint="места, бригады, подрядчики" />
      <div className="rounded-xl bg-white p-3 sm:col-span-2 xl:col-span-4">
        <p className="mb-2 text-sm text-muted">Заказы по этапам</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {data.orders_by_stage.map((item) => (
            <Link key={item.value} to={`/orders?stage=${item.value}`} className={`rounded-lg px-3 py-2 ${STAGE_TONE[item.value] ?? "bg-paper"}`}>
              <p className="text-2xl">{item.count}</p>
              <p className="text-sm">{item.label}</p>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}

function Tile({
  tone,
  title,
  to,
  value,
  hint,
}: {
  tone: string
  title: string
  to: string
  value: number | string
  hint: string
}) {
  return (
    <Link to={to} className={`block rounded-xl px-4 py-4 ${tone}`}>
      <p className="text-sm">{title}</p>
      <p className="text-3xl">{value}</p>
      <p className="text-xs text-muted">{hint}</p>
    </Link>
  )
}

function Metric({ label, value, to, hint }: { label: string; value: number; to?: string; hint?: string }) {
  const body = (
    <Card className="h-full">
      <CardContent className="py-4">
        <p className="text-3xl">{value}</p>
        <p className="text-sm text-muted">{label}</p>
        {hint ? <p className="mt-1 text-xs text-amber">{hint}</p> : null}
      </CardContent>
    </Card>
  )
  return to ? <Link to={to}>{body}</Link> : body
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-muted">{label}</span>
      <span>{value}</span>
    </div>
  )
}

function SettingsCard({
  settings,
  error,
  reload,
}: {
  settings: AutomationSetting[] | null
  error: string | null
  reload: () => void
}) {
  const [hours, setHours] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const rows = settings ?? []

  async function save() {
    setFormError(null)
    setSaved(null)
    setPending(true)
    try {
      await api("/api/automation/", {
        method: "PATCH",
        body: {
          items: rows.map((row) =>
            row.code === "agent_accept_minutes" || row.code === "contractor_accept_minutes"
              ? { code: row.code, minutes: (hours[row.code] ?? (row.minutes ? String(row.minutes) : "")).trim() || null }
              : { code: row.code, hours: (hours[row.code] ?? (row.hours ? String(row.hours) : "")).trim() || null },
          ),
        },
      })
      setSaved("Сроки сохранены. Пустое поле означает, что норматив не задан.")
      reload()
    } catch (reason) {
      setSaved(null)
      setFormError(reason instanceof Error ? reason.message : "Сроки не сохранились.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Сроки задач</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted">
          Поля пустые, пока вы сами не зададите срок. Срок принятия заявки агентом и минуты подтверждения подрядчика задаются в
          минутах. Пока поле пустое, просрочка не считается: заявка не переназначается, напоминание логисту не уходит.
        </p>
        {error ? <LoadError message={error} onRetry={reload} /> : null}
        {rows.map((row) => {
          const stored =
            row.code === "agent_accept_minutes" || row.code === "contractor_accept_minutes" ? row.minutes : row.hours
          return (
          <label key={row.code} className="block space-y-1 text-sm">
            <span className="text-muted">{row.title}</span>
            <Input
              inputMode="numeric"
              placeholder="Не задан"
              value={hours[row.code] ?? (stored ? String(stored) : "")}
              onChange={(event) => setHours((current) => ({ ...current, [row.code]: event.target.value }))}
            />
          </label>
          )
        })}
        <FormError message={formError} />
        <FormSaved message={saved} />
        <Button disabled={pending || rows.length === 0} onClick={() => void save()}>
          {pending ? "Сохраняю…" : "Сохранить сроки"}
        </Button>
      </CardContent>
    </Card>
  )
}
