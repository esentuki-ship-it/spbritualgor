import { useEffect, useState } from "react"
import { Link, useOutletContext } from "react-router-dom"

import { api, useQuery } from "../api.ts"
import { Empty, FormError, FormSaved, Loading, LoadError, PageHeader, StatusText, toneFor } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { formatDateTime, formatMoney } from "../format.ts"
import { agentOnly, can, hasDirectorAccess, menuFor, useMe } from "../shell.tsx"
import type { AgentRating, AutomationSetting, Dashboard, DeskOrder } from "../types.ts"

export function DashboardPage() {
  const me = useMe()
  const live = can(me, "appeals_all") || can(me, "appeals_pool")
  const setReportSettled = useOutletContext<(done: boolean) => void>()
  const board = useQuery<Dashboard>("/api/dashboard/", live ? 20000 : 0, { timeoutMs: 15000 })
  const settings = useQuery<AutomationSetting[]>(board.data && can(me, "settings") ? "/api/automation/" : null)
  useEffect(() => {
    if (!board.loading) setReportSettled(true)
  }, [board.loading, setReportSettled])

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
            ? "Список заказов и рейтинг агентов на одной странице. Цвет ячейки — статус заказа, цвет строки — результат агента."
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
      {!hasDirectorAccess(me) ? <SplitQueue items={data.split_queue} /> : null}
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
                <Link
                  key={item.value}
                  to={`/orders?${item.query || `stage=${item.value}`}`}
                  className="rounded-lg bg-paper px-3 py-2"
                >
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
              <Row label="Оплачено" value={formatMoney(data.totals.paid)} paid />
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
      {hasDirectorAccess(me) ? <SplitQueue items={data.split_queue} /> : null}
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

const ROW_TONE: Record<string, string> = {
  red: "bg-[#f23b3b] text-white",
  yellow: "bg-[#ffe566] text-[#2b2508]",
  green: "bg-[#8fd14f] text-[#16320c]",
  dark: "bg-[#2f9e44] text-white",
  gray: "bg-[#d5d5d5] text-[#2b2b2b]",
}

function DirectorBoard({ data }: { data: Dashboard }) {
  const orders = data.desk_orders ?? []
  const rating = data.agent_rating ?? []
  const average = data.agent_rating_average
  return (
    <div className="space-y-6">
      <section className="overflow-hidden rounded-xl border border-line bg-white">
        <div className="flex flex-wrap items-end justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="font-serif text-2xl">Список заказов [{orders.length}]</h2>
          <Link to="/orders" className="text-sm underline">
            Все заказы
          </Link>
        </div>
        <div className="space-y-2 p-3 md:hidden">
          {orders.length === 0 ? <p className="text-sm text-muted">Заказов нет.</p> : null}
          {orders.map((order) => (
            <Link key={order.id} to={`/orders/${order.id}`} className="block rounded-lg border border-line px-3 py-2 text-sm">
              <span className="flex items-start justify-between gap-2">
                <span className="font-medium">{order.number}</span>
                <span className={`rounded px-1.5 py-0.5 text-xs ${ROW_TONE[order.tone] ?? ROW_TONE.yellow}`}>{order.stage_label}</span>
              </span>
              <span className="mt-1 block">Покойный: {order.deceased_short || "не указан"}</span>
              <span className="block text-muted">{formatDateTime(order.created_at)}</span>
              <span className="block">Морг: {order.morgue}</span>
              <span className="block text-muted">
                {order.agent_name} · {order.dispatcher_name}
              </span>
              <span className="block">
                Сумма {formatMoney(order.total)} · оплачено {formatMoney(order.paid)}
              </span>
            </Link>
          ))}
        </div>
        <div className="hidden md:block">
          <table className="w-full table-fixed border-collapse text-xs">
            <thead className="bg-[#f6f1e8] text-left text-[11px] uppercase tracking-wide text-muted">
              <tr>
                <th className="w-[5.6rem] px-1.5 py-1.5 font-medium">Номер</th>
                <th className="w-[6.4rem] px-1.5 py-1.5 font-medium">Дата</th>
                <th className="w-[7.2rem] px-1.5 py-1.5 font-medium">Покойный</th>
                <th className="px-1.5 py-1.5 font-medium">Морг</th>
                <th className="w-[7.6rem] px-1.5 py-1.5 font-medium">Статус</th>
                <th className="w-[7.4rem] px-1.5 py-1.5 font-medium">Агент</th>
                <th className="w-[7.2rem] px-1.5 py-1.5 font-medium">Диспетчер</th>
                <th className="w-[5.4rem] px-1.5 py-1.5 text-right font-medium">Сумма</th>
                <th className="w-[5.4rem] px-1.5 py-1.5 text-right font-medium">Оплачено</th>
              </tr>
            </thead>
            <tbody>
              {orders.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-1.5 py-4 text-muted">
                    Заказов нет.
                  </td>
                </tr>
              ) : null}
              {orders.map((order) => (
                <OrderLine key={order.id} order={order} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="overflow-hidden rounded-xl border border-line bg-white">
        <div className="border-b border-line px-4 py-3">
          <h2 className="font-serif text-2xl">Рейтинг агентов</h2>
        </div>
        <div className="space-y-2 p-3 md:hidden">
          {rating.length === 0 ? <p className="text-sm text-muted">Агентов нет.</p> : null}
          {rating.map((agent, index) => (
            <RatingCard key={agent.agent_id} agent={agent} index={index} />
          ))}
          {average ? (
            <p className="text-sm">
              Средние: выручка {formatMoney(average.revenue)}, чек {formatMoney(average.average)}, успешность{" "}
              {average.rate === null ? "—" : `${average.rate}%`}
            </p>
          ) : null}
        </div>
        <div className="hidden md:block">
          <table className="w-full table-fixed border-collapse text-xs">
            <thead className="bg-[#f6f1e8] text-left text-[11px] text-muted">
              <tr>
                <th className="w-8 px-1 py-1.5 font-medium">№</th>
                <th className="px-1 py-1.5 font-medium">Имя</th>
                <th className="w-[4.5rem] px-1 py-1.5 font-medium">Стаж</th>
                <th className="px-1 py-1.5 text-right font-medium">Выручка</th>
                <th className="px-1 py-1.5 text-right font-medium">Средний чек</th>
                <th className="px-1 py-1.5 text-right font-medium">Успешно</th>
                <th className="px-1 py-1.5 text-right font-medium">До 10 000 ₽</th>
                <th className="px-1 py-1.5 text-right font-medium">Неудачно</th>
                <th className="px-1 py-1.5 text-right font-medium">Своих</th>
                <th className="px-1 py-1.5 text-right font-medium">Всего</th>
                <th className="px-1 py-1.5 text-right font-medium">Успешность</th>
              </tr>
            </thead>
            <tbody>
              {rating.length === 0 ? (
                <tr>
                  <td colSpan={11} className="px-3 py-6 text-muted">
                    Агентов нет.
                  </td>
                </tr>
              ) : null}
              {rating.map((agent, index) => (
                <tr key={agent.agent_id} className={ROW_TONE[agent.tone] ?? ROW_TONE.gray}>
                  <td className="px-1 py-1">{index + 1}</td>
                  <td className="px-1 py-1 font-medium break-words">{agent.name}</td>
                  <td className="px-1 py-1">{agent.tenure}</td>
                  <td className="px-1 py-1 text-right whitespace-nowrap">{formatMoney(agent.revenue)}</td>
                  <td className="px-1 py-1 text-right whitespace-nowrap">{formatMoney(agent.average)}</td>
                  <td className="px-1 py-1 text-right">{agent.success}</td>
                  <td className="px-1 py-1 text-right">{agent.small}</td>
                  <td className="px-1 py-1 text-right">{agent.failed}</td>
                  <td className="px-1 py-1 text-right">{agent.own}</td>
                  <td className="px-1 py-1 text-right">{agent.total}</td>
                  <td className="px-1 py-1 text-right">{agent.rate === null ? "—" : `${agent.rate}%`}</td>
                </tr>
              ))}
              {average ? (
                <tr className="bg-white font-medium">
                  <td className="px-1 py-1" colSpan={3}>
                    * Средние значения *
                  </td>
                  <td className="px-1 py-1 text-right whitespace-nowrap">{formatMoney(average.revenue)}</td>
                  <td className="px-1 py-1 text-right whitespace-nowrap">{formatMoney(average.average)}</td>
                  <td className="px-1 py-1 text-right">{average.success}</td>
                  <td className="px-1 py-1 text-right">{average.small}</td>
                  <td className="px-1 py-1 text-right">{average.failed}</td>
                  <td className="px-1 py-1 text-right">{average.own}</td>
                  <td className="px-1 py-1 text-right">{average.total}</td>
                  <td className="px-1 py-1 text-right">{average.rate === null ? "—" : `${average.rate}%`}</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

function RatingCard({ agent, index }: { agent: AgentRating; index: number }) {
  return (
    <div className={`rounded-lg px-3 py-2 text-sm ${ROW_TONE[agent.tone] ?? ROW_TONE.gray}`}>
      <p className="font-medium">
        {index + 1}. {agent.name}
      </p>
      <p>
        Стаж {agent.tenure} · выручка {formatMoney(agent.revenue)} · чек {formatMoney(agent.average)}
      </p>
      <p>
        Успешно {agent.success} · до 10 000 ₽ {agent.small} · неудачно {agent.failed} · своих {agent.own} · всего {agent.total} ·{" "}
        {agent.rate === null ? "—" : `${agent.rate}%`}
      </p>
    </div>
  )
}

function OrderLine({ order }: { order: DeskOrder }) {
  return (
    <tr className="border-t border-line">
      <td className="px-1.5 py-1">
        <Link to={`/orders/${order.id}`} className="underline">
          {order.number}
        </Link>
      </td>
      <td className="px-1.5 py-1 whitespace-nowrap">{formatDateTime(order.created_at)}</td>
      <td className="truncate px-1.5 py-1" title={order.deceased_short || "не указан"}>
        {order.deceased_short || "не указан"}
      </td>
      <td className="truncate px-1.5 py-1" title={order.morgue}>
        {order.morgue}
      </td>
      <td className={`px-1.5 py-1 font-medium ${ROW_TONE[order.tone] ?? ROW_TONE.yellow}`}>{order.stage_label}</td>
      <td className="px-1.5 py-1 break-words">{order.agent_name}</td>
      <td className="px-1.5 py-1 break-words">{order.dispatcher_name}</td>
      <td className="px-1.5 py-1 text-right whitespace-nowrap">{formatMoney(order.total)}</td>
      <td className={`px-1.5 py-1 text-right whitespace-nowrap ${Number(order.paid) > 0 ? "font-medium text-[#1f7a32]" : ""}`}>
        {formatMoney(order.paid)}
      </td>
    </tr>
  )
}

function SplitQueue({ items }: { items: Dashboard["split_queue"] }) {
  if (!items.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Заказы без передачи подрядчику</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {items.map((item) => (
          <Link key={item.id} to={`/logistics?order=${item.id}`} className="block rounded-lg border border-line px-3 py-2 text-sm">
            {item.number}
            {item.needs_goods ? " · нет товаров Фавориту" : ""}
            {item.needs_transport ? " · нет транспорта" : ""}
          </Link>
        ))}
      </CardContent>
    </Card>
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

function Row({ label, value, paid = false }: { label: string; value: string; paid?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-muted">{label}</span>
      <span className={paid ? "font-medium text-[#1f7a32]" : undefined}>{value}</span>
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
