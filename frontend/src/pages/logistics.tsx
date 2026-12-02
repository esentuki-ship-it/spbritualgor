import { useState } from "react"
import { Link, useSearchParams } from "react-router-dom"

import { ApiError, api, unwrap, useQuery, withQuery } from "../api.ts"
import { ContractorDesk } from "../components/contractor-desk.tsx"
import { Empty, Field, FormError, LoadError, Loading, PageHeader, PersonSelect, RefSelect, StatusText, toneFor } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Input } from "../components/ui/input.tsx"
import { addDays, formatDateTime, formatDay, fromMoscowInput, moscowDayKey, todayInput } from "../format.ts"
import type { Assignment, CatalogItem, LogisticsBoard, LogisticsDeskOrder, OrderDetail, OrderListItem, Page, StaffMember } from "../types.ts"

export function LogisticsPage() {
  const [params, setParams] = useSearchParams()
  const selected = params.get("order") ?? ""
  const [from, setFrom] = useState(todayInput())
  const to = addDays(from, 7)
  const board = useQuery<LogisticsBoard>(withQuery("/api/logistics/", { from, to }))
  const opened = useQuery<OrderDetail>(selected ? `/api/orders/${selected}/` : null)
  const orders = useQuery<Page<OrderListItem>>("/api/orders/")
  const places = useQuery<Page<CatalogItem>>("/api/directories/places/")
  const staff = useQuery<StaffMember[]>("/api/staff/")
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [orderId, setOrderId] = useState("")
  const [workType, setWorkType] = useState("")
  const [vehicleId, setVehicleId] = useState("")
  const [crewId, setCrewId] = useState("")
  const [placeId, setPlaceId] = useState("")
  const [assigneeId, setAssigneeId] = useState("")
  const [start, setStart] = useState("")
  const [end, setEnd] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [acknowledge, setAcknowledge] = useState(false)

  async function createAssignment(force: boolean) {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${orderId}/assignments/`, {
        body: {
          work_type: workType,
          vehicle_id: vehicleId ? Number(vehicleId) : null,
          crew_id: crewId ? Number(crewId) : null,
          place_id: placeId ? Number(placeId) : null,
          assignee_id: assigneeId ? Number(assigneeId) : null,
          planned_start: fromMoscowInput(start),
          planned_end: fromMoscowInput(end),
          acknowledge_overlap: force,
        },
        idempotencyKey,
      })
      setAcknowledge(false)
      setWorkType("")
      setIdempotencyKey(crypto.randomUUID())
      await board.reload()
      if (selected) await opened.reload()
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        setAcknowledge(true)
        setError(reason.message)
        return
      }
      setError(reason instanceof Error ? reason.message : "Задание не создано.")
    } finally {
      setPending(false)
    }
  }

  function openOrder(id: number) {
    const next = new URLSearchParams(params)
    next.set("order", String(id))
    setParams(next, { replace: true })
  }

  const groups = new Map<string, Assignment[]>()
  for (const item of board.data?.assignments ?? []) {
    if (!item.planned_start) continue
    const key = moscowDayKey(item.planned_start)
    groups.set(key, [...(groups.get(key) ?? []), item])
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Рабочее место логиста"
        text="Новые заказы, передача товаров в «Фаворит» и транспорта в ТК 1 или ТК 2, затем контроль статусов."
        action={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setFrom(addDays(from, -7))}>
              Назад
            </Button>
            <Button variant="outline" onClick={() => setFrom(addDays(from, 7))}>
              Дальше
            </Button>
          </div>
        }
      />
      <section className="grid gap-4 lg:grid-cols-[minmax(240px,320px)_minmax(0,1fr)]">
        <div className="space-y-2">
          <h2 className="font-serif text-xl">Новые заказы</h2>
          {(board.data?.desk?.new_orders.length ?? 0) === 0 && !board.loading ? (
            <Empty title="Новых заказов нет" text="Здесь остаются заказы, которым ещё не переданы товары или транспорт." />
          ) : null}
          {board.data?.desk?.new_orders.map((item) => (
            <NewOrderRow key={item.id} item={item} active={selected === String(item.id)} onOpen={() => openOrder(item.id)} />
          ))}
        </div>
        <div className="space-y-3">
          {!selected ? <Empty title="Откройте заказ" text="Кнопки передачи появятся в карточке." /> : null}
          {opened.loading ? <Loading /> : null}
          {opened.error ? <LoadError message={opened.error} onRetry={() => void opened.reload()} /> : null}
          {opened.data ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-serif text-2xl">{opened.data.number}</h2>
                  <p className="text-sm text-muted">{opened.data.stage_label}</p>
                </div>
                <Link to={`/orders/${opened.data.id}?tab=logistics`} className="text-sm underline">
                  Карточка заказа
                </Link>
              </div>
              <ContractorDesk
                order={opened.data}
                limitMinutes={board.data?.desk?.accept_limit_minutes}
                reload={() => {
                  void board.reload()
                  void opened.reload()
                }}
              />
            </div>
          ) : null}
        </div>
      </section>
      <section className="space-y-2">
        <h2 className="font-serif text-xl">Контроль статусов</h2>
        {(board.data?.desk?.control.length ?? 0) === 0 ? (
          <p className="text-sm text-muted">Переданных заданий пока нет.</p>
        ) : (
          <div className="space-y-2">
            {board.data?.desk?.control.map((item) => (
              <button
                key={item.id}
                type="button"
                className="block w-full rounded-lg border border-line bg-card px-3 py-2 text-left text-sm"
                onClick={() => openOrder(item.order)}
              >
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    {item.order_number} · {item.work_type}
                  </span>
                  <StatusText label={item.accept_state_label || item.status_label} tone={toneFor(item.accept_state || item.status)} />
                </span>
                <span className="mt-1 block text-muted">
                  {item.status_label}
                  {item.contractor?.name ? ` · ${item.contractor.name}` : ""}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>
      <h2 className="font-serif text-xl">Расписание</h2>
      <p className="text-sm text-muted">
        {formatDay(from)} — {formatDay(addDays(to, -1))}. Транспорт и бригады — записи справочника. Пересечение времени показывается до сохранения.
      </p>
      {board.loading ? <Loading /> : null}
      {board.error ? <LoadError message={board.error} onRetry={() => void board.reload()} /> : null}
      <div className="grid gap-3 lg:grid-cols-2">
        {[...(groups.entries())].map(([day, items]) => (
          <section key={day} className="rounded-xl border border-line bg-card p-3">
            <h2 className="font-serif text-xl">{formatDay(day)}</h2>
            <div className="mt-2 space-y-2">
              {items.map((item) => (
                <AssignmentCard key={item.id} item={item} />
              ))}
            </div>
          </section>
        ))}
      </div>
      {!board.loading && groups.size === 0 ? <Empty title="На эти дни заданий нет" text="Добавьте задание ниже или сдвиньте неделю." /> : null}
      {(board.data?.unscheduled.length ?? 0) > 0 ? (
        <section>
          <h2 className="mb-2 font-serif text-xl">Без времени</h2>
          <div className="space-y-2">
            {board.data?.unscheduled.map((item) => (
              <AssignmentCard key={item.id} item={item} />
            ))}
          </div>
        </section>
      ) : null}
      <section className="rounded-xl border border-line bg-card p-4">
        <h2 className="font-serif text-xl">Новое задание</h2>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <Field label="Заказ">
            <RefSelect
              value={orderId}
              onChange={setOrderId}
              items={(orders.data ? unwrap(orders.data) : []).map((order) => ({ id: order.id, name: order.number }))}
              emptyLabel="Выберите заказ"
            />
          </Field>
          <Field label="Тип работы">
            <Input value={workType} onChange={(event) => setWorkType(event.target.value)} />
          </Field>
          <Field label="Транспорт">
            <RefSelect value={vehicleId} onChange={setVehicleId} items={board.data?.vehicles ?? []} emptyLabel="Не выбран" />
          </Field>
          <Field label="Бригада">
            <RefSelect value={crewId} onChange={setCrewId} items={board.data?.crews ?? []} emptyLabel="Не выбрана" />
          </Field>
          <Field label="Место">
            <RefSelect value={placeId} onChange={setPlaceId} items={places.data ? unwrap(places.data) : []} emptyLabel="Не выбрано" />
          </Field>
          <Field label="Ответственный">
            <PersonSelect value={assigneeId} onChange={setAssigneeId} people={staff.data ?? []} emptyLabel="Не назначен" />
          </Field>
          <Field label="Начало">
            <Input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} />
          </Field>
          <Field label="Окончание">
            <Input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} />
          </Field>
        </div>
        <div className="mt-3 space-y-3">
          <FormError message={error} />
          {acknowledge ? (
            <Button variant="danger" disabled={pending || !orderId} onClick={() => void createAssignment(true)}>
              Всё равно сохранить
            </Button>
          ) : (
            <Button disabled={pending || !orderId} onClick={() => void createAssignment(false)}>
              {pending ? "Проверяю…" : "Поставить в расписание"}
            </Button>
          )}
        </div>
      </section>
    </div>
  )
}

function NewOrderRow({ item, active, onOpen }: { item: LogisticsDeskOrder; active: boolean; onOpen: () => void }) {
  const missing = [item.needs_goods ? "товары в «Фаворит»" : "", item.needs_transport ? "транспорт" : ""].filter(Boolean).join(", ")
  return (
    <button
      type="button"
      onClick={onOpen}
      className={`block w-full rounded-lg border px-3 py-2 text-left text-sm ${active ? "border-ink bg-paper" : "border-line bg-card"}`}
    >
      <span className="font-medium">{item.number}</span>
      <span className="mt-1 block text-muted">
        {item.stage_label}
        {item.agent_name ? ` · ${item.agent_name}` : ""}
        {item.morgue ? ` · ${item.morgue}` : ""}
      </span>
      <span className="mt-1 block text-muted">Не передано: {missing}</span>
    </button>
  )
}

function AssignmentCard({ item }: { item: Assignment }) {
  return (
    <Link
      to={item.kind === "goods" || item.kind === "transport" ? `/logistics?order=${item.order}` : `/orders/${item.order}`}
      className="block rounded-lg bg-paper px-3 py-2 text-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <p>
          {item.order_number} · {item.work_type}
        </p>
        <StatusText label={item.status_label} tone={toneFor(item.status)} />
      </div>
      <p className="text-muted">
        {formatDateTime(item.planned_start)}
        {item.vehicle ? ` · ${item.vehicle.name}` : ""}
        {item.crew ? ` · ${item.crew.name}` : ""}
      </p>
      {item.conflicts.map((conflict) => (
        <p key={`${conflict.assignment_id}-${conflict.resource}`} className="text-clay">
          {conflict.resource_label} {conflict.resource_name} пересекается с {conflict.order_number}
        </p>
      ))}
    </Link>
  )
}
