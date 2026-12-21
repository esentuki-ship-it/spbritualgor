import { useMemo, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"

import { ApiError, api, downloadFile, refreshCabinet, unwrap, useQuery, withQuery } from "../api.ts"
import { ContractorDesk } from "../components/contractor-desk.tsx"
import {
  CatalogDescription,
  ChoiceSelect,
  Empty,
  Field,
  FormError,
  FormSaved,
  LoadError,
  Loading,
  PageHeader,
  PersonSelect,
  OrderFactLines,
  RecordLink,
  RefSelect,
  StatusText,
  TestMark,
  toneFor,
} from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent } from "../components/ui/card.tsx"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "../components/ui/dialog.tsx"
import { Input } from "../components/ui/input.tsx"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime, formatDay, formatMoney, fromMoscowInput, toMoscowInput } from "../format.ts"
import { AgentDesk, AgentOrderPage } from "./agent-home.tsx"
import { agentOnly, can, hasDirectorAccess, useMe, useMeta } from "../shell.tsx"
import type {
  CatalogItem,
  Deceased,
  HistoryItem,
  OrderDetail,
  OrderListItem,
  Page,
  PlaceLists,
  StaffMember,
} from "../types.ts"

export function OrdersPage() {
  const me = useMe()
  if (agentOnly(me)) return <AgentDesk />
  return <StaffOrdersPage />
}

function directorOrderTint(order: OrderListItem) {
  if (order.settlement_status === "open") return "bg-[#efc0b8]"
  if (order.stage === "completed") return "bg-[#efd0b0]"
  if (order.settlement_status === "settled") return "bg-[#c5e3c8]"
  return ""
}

function StaffOrdersPage() {
  const [params, setParams] = useSearchParams()
  const [draft, setDraft] = useState(params.get("q") ?? "")
  const meta = useMeta()
  const me = useMe()
  const query = useQuery<Page<OrderListItem>>(
    withQuery("/api/orders/", {
      q: params.get("q") ?? "",
      stage: params.get("stage") ?? "",
      open: params.get("open") ?? "",
      unpaid: params.get("unpaid") ?? "",
      handed: params.get("handed") ?? "",
      transport: params.get("transport") ?? "",
      agent: params.get("agent") ?? "",
    }),
  )
  const listNote =
    params.get("open") === "1"
      ? "В работе: заказы, которые ещё не выполнены и не отменены."
      : params.get("unpaid") === "1"
        ? "Не оплачен: заказы без полной оплаты."
        : params.get("handed") === "1"
          ? "Передан подрядчику: заказы, переданные на товары."
          : params.get("transport") === "1"
            ? "Назначен транспорт: заказы с назначенным транспортом."
            : params.get("agent") && params.get("stage") === "completed"
              ? "Выполненные заказы выбранного агента."
              : params.get("agent")
                ? "Заказы выбранного агента."
                : ""
  const rows = query.data ? unwrap(query.data) : []
  const logisticianDesk = Boolean(me?.roles.includes("admin_logistician")) && !hasDirectorAccess(me)
  const showOrderFacts = hasDirectorAccess(me) || logisticianDesk
  const tintOrders = showOrderFacts
  return (
    <div>
      <PageHeader
        title={agentOnly(me) ? "Свои заказы" : "Заказы"}
        text={
          agentOnly(me)
            ? "В списке только заказы, где вы агент. Закрывает заказ директор."
            : "Этап исполнения и статус расчётов меняются отдельно."
        }
        action={
          can(me, "orders_write") || can(me, "order_intake") ? (
            <Button asChild>
              <Link to="/orders/new">Новый заказ</Link>
            </Button>
          ) : null
        }
      />
      <form
        className="mb-4 grid gap-3 md:grid-cols-[1fr_200px_auto]"
        onSubmit={(event) => {
          event.preventDefault()
          const next = new URLSearchParams(params)
          if (draft.trim()) next.set("q", draft.trim())
          else next.delete("q")
          setParams(next)
        }}
      >
        <Input value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Номер, заказчик или комментарий" />
        <ChoiceSelect
          value={params.get("stage") ?? ""}
          choices={meta?.order_stages ?? []}
          allowEmpty
          emptyLabel="Все этапы"
          onChange={(stage) => {
            const next = new URLSearchParams(params)
            next.delete("open")
            next.delete("unpaid")
            next.delete("handed")
            next.delete("transport")
            if (stage) next.set("stage", stage)
            else next.delete("stage")
            setParams(next)
          }}
        />
        <Button type="submit" variant="outline">
          Найти
        </Button>
      </form>
      {listNote ? <p className="mb-3 text-sm text-muted">{listNote}</p> : null}
      {query.loading ? <Loading /> : null}
      {query.error ? <LoadError message={query.error} onRetry={() => void query.reload()} /> : null}
      {!query.loading && rows.length === 0 ? <Empty title="Заказов нет" text="Заказ можно создать отсюда или из обращения." /> : null}
      <div className="space-y-2">
        {rows.map((order) => (
          <RecordLink
            key={order.id}
            to={`/orders/${order.id}`}
            prominent
            className={tintOrders ? directorOrderTint(order) : ""}
            title={order.deceased_name || "Усопший не указан"}
            meta={
              <span className="flex items-center gap-2">
                <TestMark on={order.is_test} />
                <StatusText label={order.stage_label} tone={toneFor(order.stage)} />
              </span>
            }
            text={`${order.customer_name || "Заказчик не указан"} · ${order.number}${order.settlement_label ? ` · ${order.settlement_label}` : ""} · ${order.agent?.name || "агент не назначен"}`}
          >
            {order.lines_total ? <p className="mt-2 text-sm">Сумма: {formatMoney(order.lines_total)} ₽</p> : null}
            {showOrderFacts ? (
              <OrderFactLines
                fio={order.deceased_name || order.customer_name || ""}
                phone={order.customer_phone}
                phoneHidden={order.phone_hidden}
                address={order.client_address}
                morgue={order.morgue?.name}
                deliveryAt={order.belongings_delivery_at}
                burialPlace={order.burial_place?.name}
                burialAt={order.farewell_departure_at}
              />
            ) : null}
          </RecordLink>
        ))}
      </div>
    </div>
  )
}

export function OrderNewPage() {
  const navigate = useNavigate()
  const me = useMe()
  const assign = can(me, "assign_agent")
  const logistics = can(me, "logistics")
  const staff = useQuery<StaffMember[]>(assign || logistics ? "/api/staff/" : null)
  const directions = useQuery<Page<CatalogItem>>("/api/directories/directions/")
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [deceased, setDeceased] = useState("")
  const [directionId, setDirectionId] = useState("")
  const [agentId, setAgentId] = useState("")
  const [logisticianId, setLogisticianId] = useState("")
  const [comment, setComment] = useState("")
  const [isTest, setIsTest] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const created = await api<{ id: number }>("/api/orders/", {
        body: {
          new_customer_name: name,
          new_customer_phone: phone,
          new_deceased_name: deceased,
          direction_id: directionId ? Number(directionId) : null,
          agent_id: assign && agentId ? Number(agentId) : null,
          logistician_id: logistics && logisticianId ? Number(logisticianId) : null,
          comment,
          is_test: isTest,
        },
        idempotencyKey,
      })
      navigate(`/orders/${created.id}`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не создан.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <PageHeader
        title="Новый заказ"
        text={
          can(me, "orders_own") && !can(me, "orders_all")
            ? "Источник «Агент». Вы привлекатель и ответственный, статус сразу «В работе». Карточка видна логисту и директору, телефон остаётся у вас."
            : "Начинается со статуса «Создан». Если агент уже назначен и ещё не принял заявку, статус «Передан агенту»."
        }
      />
      <Card>
        <CardContent className="grid gap-3 md:grid-cols-2">
          <Field label="Заказчик">
            <Input value={name} onChange={(event) => setName(event.target.value)} />
          </Field>
          <Field label="Телефон заказчика">
            <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
          </Field>
          <Field label="ФИО усопшего" hint="Не обязательно при создании.">
            <Input value={deceased} onChange={(event) => setDeceased(event.target.value)} />
          </Field>
          <Field label="Направление услуги">
            <RefSelect value={directionId} onChange={setDirectionId} items={directions.data ? unwrap(directions.data) : []} emptyLabel="Не выбрано" />
          </Field>
          {assign ? (
            <Field label="Агент">
              <PersonSelect value={agentId} onChange={setAgentId} people={staff.data ?? []} emptyLabel="Не назначен" />
            </Field>
          ) : null}
          {logistics ? (
            <Field label="Администратор-логист">
              <PersonSelect value={logisticianId} onChange={setLogisticianId} people={staff.data ?? []} emptyLabel="Не назначен" />
            </Field>
          ) : null}
          <div className="md:col-span-2">
            <Field label="Комментарий">
              <Textarea value={comment} onChange={(event) => setComment(event.target.value)} />
            </Field>
          </div>
          <label className="flex items-center gap-2 text-sm md:col-span-2">
            <input type="checkbox" checked={isTest} onChange={(event) => setIsTest(event.target.checked)} />
            Пометить как ТЕСТ
          </label>
          <div className="md:col-span-2 space-y-3">
            <FormError message={error} />
            <Button disabled={pending} onClick={() => void submit()}>
              {pending ? "Создаю…" : "Создать заказ"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

export function OrderPage() {
  const me = useMe()
  if (agentOnly(me)) return <AgentOrderPage />
  return <StaffOrderPage />
}

function StaffOrderPage() {
  const { id } = useParams()
  const order = useQuery<OrderDetail>(id ? `/api/orders/${id}/` : null)
  if (order.loading) return <Loading />
  if (order.error || !order.data) return <LoadError message={order.error || "Заказ не найден."} onRetry={() => void order.reload()} />
  return <OrderEditor key={order.data.id} order={order.data} reload={() => void order.reload(true)} />
}

function OrderEditor({ order, reload }: { order: OrderDetail; reload: () => void }) {
  const meta = useMeta()
  const me = useMe()
  const access = order.access
  const directorAssigns = hasDirectorAccess(me)
  const needStaff = access.edit_logistics || can(me, "assign_agent") || directorAssigns
  const staff = useQuery<StaffMember[]>(needStaff ? "/api/staff/" : null)
  const directions = useQuery<Page<CatalogItem>>(access.edit_summary ? "/api/directories/directions/" : null)
  const places = useQuery<Page<CatalogItem>>(access.edit_logistics ? "/api/directories/places/" : null)
  const morgueList = useQuery<PlaceLists>("/api/orders/checkout/")
  const products = useQuery<Page<CatalogItem>>(access.add_lines || access.edit_lines ? "/api/directories/products/" : null)
  const serviceCatalog = useQuery<ServiceGroup[]>(
    hasDirectorAccess(me) && (access.add_lines || access.edit_lines) ? "/api/directories/services/" : null,
  )
  const contractors = useQuery<Page<CatalogItem>>(access.edit_logistics ? "/api/directories/contractors/" : null)
  const vehicles = useQuery<Page<CatalogItem>>(access.edit_logistics ? "/api/directories/vehicles/" : null)
  const crews = useQuery<Page<CatalogItem>>(access.edit_logistics ? "/api/directories/crews/" : null)
  const history = useQuery<HistoryItem[]>(withQuery("/api/history/", { order: String(order.id) }))
  const [params] = useSearchParams()
  const [stage, setStage] = useState(order.stage)
  const [agreed, setAgreed] = useState(order.agreed_cost ?? "")
  const [customerName, setCustomerName] = useState(order.customer_name)
  const [customerPhone, setCustomerPhone] = useState(order.customer_phone ?? "")
  const [deceasedName, setDeceasedName] = useState(order.deceased?.full_name ?? "")
  const [birthDate, setBirthDate] = useState(order.deceased?.birth_date ?? "")
  const [deathDate, setDeathDate] = useState(order.deceased?.death_date ?? "")
  const [deathPlace, setDeathPlace] = useState(order.deceased?.death_place ?? "")
  const [morgueId, setMorgueId] = useState(order.morgue ? String(order.morgue.id) : "")
  const [burialPlaceId, setBurialPlaceId] = useState(order.burial_place ? String(order.burial_place.id) : "")
  const [email, setEmail] = useState(order.client_email ?? "")
  const [address, setAddress] = useState(order.client_address ?? "")
  const [route, setRoute] = useState(order.route ?? "")
  const [burial, setBurial] = useState(order.burial_method ?? "")
  const [origin, setOrigin] = useState(order.origin_kind ?? "")
  const [payWhen, setPayWhen] = useState(order.pay_when ?? "")
  const [payCoverage, setPayCoverage] = useState(order.pay_coverage ?? "")
  const [deliveryAt, setDeliveryAt] = useState(toMoscowInput(order.belongings_delivery_at))
  const [farewellAt, setFarewellAt] = useState(toMoscowInput(order.farewell_departure_at))
  const [discount, setDiscount] = useState(order.discount_amount ?? "")
  const [large, setLarge] = useState(Boolean(order.large_order))
  const [comment, setComment] = useState(order.comment)
  const [firstContact, setFirstContact] = useState(order.first_contact ?? "")
  const [requestReason, setRequestReason] = useState("")
  const [annulReason, setAnnulReason] = useState(order.cancellation_reason ?? "")
  const [changeText, setChangeText] = useState("")
  const [agentId, setAgentId] = useState(order.agent ? String(order.agent.id) : "")
  const [logisticianId, setLogisticianId] = useState(order.logistician ? String(order.logistician.id) : "")
  const [directionId, setDirectionId] = useState(order.direction ? String(order.direction.id) : "")
  const [placeId, setPlaceId] = useState(order.planned_place ? String(order.planned_place.id) : "")
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [closeOpen, setCloseOpen] = useState(false)
  const [requestOpen, setRequestOpen] = useState(false)
  const [annulOpen, setAnnulOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const navigate = useNavigate()

  async function reassignAgent() {
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/`, {
        method: "PATCH",
        body: { agent_id: agentId ? Number(agentId) : null },
      })
      setSaved("Агент переназначен.")
      reload()
      void history.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Агент не переназначен.")
    } finally {
      setPending(false)
    }
  }

  async function save(forceClose = false) {
    if (stage === "closed" && !forceClose) {
      setCloseOpen(true)
      return
    }
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      const body: Record<string, unknown> = {
        comment,
        first_contact: firstContact,
        direction_id: directionId ? Number(directionId) : null,
        new_customer_name: customerName,
        ...(order.phone_hidden ? {} : { new_customer_phone: customerPhone }),
        new_deceased_name: deceasedName,
        birth_date: birthDate || null,
        death_date: deathDate || null,
        death_place: deathPlace,
        morgue_id: morgueId ? Number(morgueId) : null,
        burial_place_id: burialPlaceId ? Number(burialPlaceId) : null,
        belongings_delivery_at: fromMoscowInput(deliveryAt),
        farewell_departure_at: fromMoscowInput(farewellAt),
        client_email: email,
        client_address: address,
        route,
        burial_method: burial,
        origin_kind: origin,
        pay_when: payWhen,
        pay_coverage: payCoverage,
      }
      if (access.edit_stage) body.stage = stage
      if (access.see_money) body.agreed_cost = agreed === "" ? null : agreed
      if (access.set_discount) {
        body.discount_amount = discount === "" ? null : discount
        body.large_order = large
      }
      if (can(me, "assign_agent")) body.agent_id = agentId ? Number(agentId) : null
      if (access.edit_logistics) {
        body.logistician_id = logisticianId ? Number(logisticianId) : null
        body.planned_place_id = placeId ? Number(placeId) : null
      }
      await api(`/api/orders/${order.id}/`, { method: "PATCH", body })
      setSaved("Заказ сохранён.")
      setCloseOpen(false)
      reload()
      void history.reload()
    } catch (reason) {
      setSaved(null)
      setError(reason instanceof Error ? reason.message : "Заказ не сохранён.")
    } finally {
      setPending(false)
    }
  }

  async function closeOrder() {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/close/`, { method: "POST", body: {} })
      setCloseOpen(false)
      setSaved("Агенту отправлено: заказ выполнен.")
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не закрыт.")
    } finally {
      setPending(false)
    }
  }

  const people = staff.data ?? []
  const directionRows = directions.data ? unwrap(directions.data) : []
  const placeRows = places.data ? unwrap(places.data) : []
  const morgueRows = (morgueList.data?.morgues ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const cemeteryRows = (morgueList.data?.cemeteries ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const stages = (meta?.order_stages ?? []).filter((item) => {
    if (item.value === "cancelled") return false
    if (item.value === "completed") return access.close_order
    if (item.value === "handed_to_contractors" || item.value === "supplied") return Boolean(access.edit_logistics)
    return true
  })

  async function askCancellation() {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/cancellation-request/`, { method: "POST", body: { reason: requestReason } })
      setRequestOpen(false)
      setRequestReason("")
      setSaved("Запрос на аннуляцию отправлен директору.")
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Запрос не отправлен.")
    } finally {
      setPending(false)
    }
  }

  async function annulOrder() {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/annul/`, { method: "POST", body: { reason: annulReason } })
      setAnnulOpen(false)
      setSaved("Заказ аннулирован.")
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не аннулирован.")
    } finally {
      setPending(false)
    }
  }

  async function deleteOrder() {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/`, { method: "DELETE" })
      refreshCabinet()
      navigate("/orders")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не удалён.")
      setPending(false)
    }
  }
  const initialTab = params.get("tab") === "logistics" ? "logistics" : "summary"
  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow={order.number}
        title={order.deceased?.full_name || order.deceased_name || "Усопший не указан"}
        text={`${order.customer_name || "Заказчик не указан"} · ${order.appeal ? `из обращения ${order.appeal.number}` : "создан напрямую"}`}
        action={
          <span className="flex items-center gap-2">
            <TestMark on={order.is_test} />
            {access.see_settlement ? (
              <span
                className={`rounded-full px-3 py-1 text-sm ${
                  order.settlement_status === "settled" ? "bg-[#2f9e44] text-white" : "bg-[#ffe566] text-[#2b2508]"
                }`}
              >
                {order.settlement_status === "settled" ? "Оплачен" : "Не оплачен"}
              </span>
            ) : null}
            <StatusText label={order.stage_label} tone={toneFor(order.stage)} />
          </span>
        }
      />
      {order.appeal ? (
        <Link to={`/appeals/${order.appeal.id}`} className="text-sm underline">
          Открыть обращение {order.appeal.number}
        </Link>
      ) : null}
      {order.approval_state && order.approval_state !== "none" ? (
        <Card>
          <CardContent className="space-y-2 py-4 text-sm">
            <p>
              Утверждение: {order.approval_label}. Скидка {order.discount_amount ? formatMoney(order.discount_amount) : "не указана"}.
              {order.large_order ? " Отмечен как крупный заказ." : ""} Порог суммы не задан, пометку ставят вручную.
            </p>
            {order.approval_note ? <p className="text-muted">{order.approval_note}</p> : null}
            <p className="text-muted">Решение не переключает этап заказа.</p>
            {access.decide_approval ? (
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" onClick={() => void api(`/api/orders/${order.id}/approval/`, { body: { decision: "approved" } }).then(reload)}>
                  Утвердить
                </Button>
                <Button variant="outline" onClick={() => void api(`/api/orders/${order.id}/approval/`, { body: { decision: "rejected" } }).then(reload)}>
                  Не утверждать
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
      <Tabs defaultValue={initialTab}>
        <TabsList>
          {(access.see_money
            ? ["Сводка", "Контакты", "Усопший", "Состав", "Логистика", "Расчёты", "Документы", "История"]
            : ["Сводка", "Контакты", "Усопший", "Состав", "Логистика", "Документы", "История"]
          ).map((label) => {
            const agentDesk = can(me, "orders_own") && !can(me, "orders_all")
            const caption =
              !agentDesk
                ? label
                : label === "Расчёты"
                  ? "Оплата"
                  : label === "Логистика"
                    ? "Фаворит и транспорт"
                    : label === "Документы"
                      ? "Акт и фотоотчёт"
                      : label
            return (
            <TabsTrigger
              key={label}
              value={
                {
                  Сводка: "summary",
                  Контакты: "contacts",
                  Усопший: "deceased",
                  Состав: "lines",
                  Логистика: "logistics",
                  Расчёты: "payments",
                  Документы: "documents",
                  История: "history",
                }[label] ?? "summary"
              }
            >
              {caption}
            </TabsTrigger>
            )
          })}
        </TabsList>
        <TabsContent value="summary">
          {access.take_appeal ? (
            <div className="mb-3 space-y-2">
              <p className="text-sm">Заявка передана вам. Примите её — карточка перейдёт в «В работе».</p>
              <Button
                onClick={() =>
                  void api(`/api/orders/${order.id}/take/`, { method: "POST", body: {} })
                    .then(() => reload())
                    .catch((reason) => setError(reason instanceof Error ? reason.message : "Заявка не принята."))
                }
              >
                Принять заявку
              </Button>
            </div>
          ) : null}
          {order.accepted_at ? (
            <p className="mb-3 text-sm text-muted">
              Принят: {order.accepted_by?.name || "сотрудник"} · {formatDateTime(order.accepted_at)}
            </p>
          ) : access.accept_order && order.stage === "created" ? (
            <Button className="mb-3" variant="outline" onClick={() => void api(`/api/orders/${order.id}/accept/`, { method: "POST", body: {} }).then(reload)}>
              Принять заказ
            </Button>
          ) : null}
          {order.cancellation_state === "pending" ? (
            <p className="mb-3 text-sm">
              Запрос на аннуляцию: {order.cancellation_reason}
              {order.cancellation_requested_by ? ` · ${order.cancellation_requested_by.name}` : ""}
            </p>
          ) : null}
          {order.cancellation_state === "rejected" ? (
            <p className="mb-3 text-sm">Директор не аннулировал заказ. {order.cancellation_reason}</p>
          ) : null}
          {access.edit_summary ? (
          <fieldset className="grid gap-3 md:grid-cols-2">
            <Field label="Email">
              <Input value={email} onChange={(event) => setEmail(event.target.value)} />
            </Field>
            <Field label="Адрес клиента">
              <Input value={address} onChange={(event) => setAddress(event.target.value)} />
            </Field>
            <Field label="Источник">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={origin} onChange={(event) => setOrigin(event.target.value)}>
                <option value="">Не выбран</option>
                <option value="own">свой заказ</option>
                <option value="walk_in">пешеход</option>
                <option value="company">заказ компании</option>
              </select>
            </Field>
            <Field label="ФИО заказчика">
              <Input value={customerName} onChange={(event) => setCustomerName(event.target.value)} />
            </Field>
            <Field label="Телефон заказчика">
              {order.phone_hidden ? (
                <div className="space-y-2">
                  <p className="text-sm">Номер скрыт. Диспетчер передал заявку.</p>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() =>
                      void api(`/api/orders/${order.id}/will-call/`, { method: "POST", body: {} }).then(() => reload())
                    }
                  >
                    Позвонит
                  </Button>
                  {order.will_call_at ? (
                    <p className="text-xs text-muted">Отмечено {formatDateTime(order.will_call_at)}. Звонок из кабинета не уходит.</p>
                  ) : null}
                </div>
              ) : (
                <Input value={customerPhone} onChange={(event) => setCustomerPhone(event.target.value)} />
              )}
            </Field>
            <Field label="ФИО покойного">
              <Input value={deceasedName} onChange={(event) => setDeceasedName(event.target.value)} />
            </Field>
            <Field label="Дата рождения">
              <Input type="date" value={birthDate} onChange={(event) => setBirthDate(event.target.value)} />
            </Field>
            <Field label="Дата смерти">
              <Input type="date" value={deathDate} onChange={(event) => setDeathDate(event.target.value)} />
            </Field>
            <Field label="Место смерти">
              <Input value={deathPlace} onChange={(event) => setDeathPlace(event.target.value)} />
            </Field>
            <Field label="Способ захоронения">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={burial} onChange={(event) => setBurial(event.target.value)}>
                <option value="">Не выбран</option>
                <option value="burial">погребение</option>
                <option value="cremation">кремация</option>
                <option value="cargo_200">груз 200 - самолет</option>
                <option value="other_city_auto">другой город - авто</option>
              </select>
            </Field>
            <Field label="Название морга">
              <RefSelect value={morgueId} onChange={setMorgueId} items={morgueRows} emptyLabel="Не выбран" />
            </Field>
            <Field label="Место погребения">
              <RefSelect value={burialPlaceId} onChange={setBurialPlaceId} items={cemeteryRows} emptyLabel="Не выбрано" />
            </Field>
            <Field label="Маршрут">
              <Input value={route} onChange={(event) => setRoute(event.target.value)} />
            </Field>
            <Field label="Способ оплаты">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={payWhen} onChange={(event) => setPayWhen(event.target.value)}>
                <option value="">Не выбран</option>
                <option value="cash">наличные</option>
                <option value="card">карта</option>
                <option value="online">онлайн</option>
                <option value="sbp">СБП</option>
              </select>
            </Field>
            <Field label="Дата доставки в морг">
              <Input type="datetime-local" value={deliveryAt} onChange={(event) => setDeliveryAt(event.target.value)} />
            </Field>
            <Field label="Дата выезда">
              <Input type="datetime-local" value={farewellAt} onChange={(event) => setFarewellAt(event.target.value)} />
            </Field>
            <Field label="Первое общение" hint="Что сказал заказчик при первом разговоре.">
              <Textarea value={firstContact} onChange={(event) => setFirstContact(event.target.value)} />
            </Field>
            <Field label="Этап исполнения">
              {access.edit_stage ? (
                <ChoiceSelect value={stage} choices={stages} onChange={setStage} />
              ) : (
                <p className="text-sm">{order.stage_label}</p>
              )}
            </Field>
            <Field label="Тип оплаты" hint="Частичная или полная, как договорились с заказчиком.">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={payCoverage} onChange={(event) => setPayCoverage(event.target.value)}>
                <option value="">Не указан</option>
                <option value="partial">Частичная</option>
                <option value="full">Полная</option>
              </select>
            </Field>
            {access.see_settlement ? (
              <Field label="Статус оплаты" hint="Считается по составу и платежам. Кнопка «Оплачено» отмечает остаток и пишет агенту.">
                <p className="text-sm">{order.settlement_status === "settled" ? "Оплачено" : order.payment_made_label || "Не оплачено"}</p>
              </Field>
            ) : null}
            <Field label="Агент">
              {can(me, "assign_agent") ? (
                <PersonSelect value={agentId} onChange={setAgentId} people={people} emptyLabel="Не назначен" />
              ) : (
                <p className="text-sm">{order.agent?.name || "Не назначен"}</p>
              )}
            </Field>
            <Field label="Администратор-логист">
              {access.edit_logistics ? (
                <PersonSelect value={logisticianId} onChange={setLogisticianId} people={people} emptyLabel="Не назначен" />
              ) : (
                <p className="text-sm">{order.logistician?.name || "Не назначен"}</p>
              )}
            </Field>
            <Field label="Направление услуги">
              <RefSelect value={directionId} onChange={setDirectionId} items={directionRows} emptyLabel="Не выбрано" />
            </Field>
            <Field label="Плановое место, в том числе морг">
              {access.edit_logistics ? (
                <RefSelect value={placeId} onChange={setPlaceId} items={placeRows} emptyLabel="Не выбрано" />
              ) : (
                <p className="text-sm">{order.planned_place?.name || "Не выбрано"}</p>
              )}
            </Field>
            {access.set_discount ? (
              <>
                <Field label="Сумма скидки" hint="Пустое поле значит, что скидки нет. Процент не считается.">
                  <Input value={discount} onChange={(event) => setDiscount(event.target.value)} />
                </Field>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={large} onChange={(event) => setLarge(event.target.checked)} />
                  Крупный заказ. Порог суммы не задан, отметьте вручную.
                </label>
              </>
            ) : null}
            {order.cancel_reason ? (
              <div className="md:col-span-2">
                <Field label="Причина аннуляции">
                  <p className="text-sm">{order.cancel_reason}</p>
                </Field>
              </div>
            ) : null}
            <div className="md:col-span-2">
              <Field label="Комментарий">
                <Textarea value={comment} onChange={(event) => setComment(event.target.value)} />
              </Field>
            </div>
          </fieldset>
          ) : (
            <LockedOrderFacts order={order} />
          )}
          {access.see_money && order.totals ? (
            <div className="mt-3 rounded-lg bg-paper p-3 text-sm">
              <p>Сумма по каталогу: {formatMoney(order.totals.lines_total)}</p>
              <p className={Number(order.totals.paid) > 0 ? "font-medium text-[#1f7a32]" : undefined}>
                Оплачено: {formatMoney(order.totals.paid)}
              </p>
              <p>Остаток: {formatMoney(order.totals.remainder)}</p>
              {order.stage === "completed" ? <p>Заказ выполнен</p> : null}
            </div>
          ) : null}
        </TabsContent>
        <TabsContent value="contacts">
          <ContactsTab order={order} reload={reload} />
        </TabsContent>
        <TabsContent value="deceased">
          <DeceasedTab order={order} reload={reload} />
        </TabsContent>
        <TabsContent value="lines">
          <LinesTab
            order={order}
            products={products.data ? unwrap(products.data) : []}
            services={serviceCatalog.data ?? []}
            servicesError={serviceCatalog.error}
            director={hasDirectorAccess(me)}
            contractors={contractors.data ? unwrap(contractors.data) : []}
            reload={reload}
          />
        </TabsContent>
        <TabsContent value="logistics">
          <LogisticsTab
            order={order}
            people={people}
            vehicles={vehicles.data ? unwrap(vehicles.data) : []}
            crews={crews.data ? unwrap(crews.data) : []}
            places={placeRows}
            contractors={contractors.data ? unwrap(contractors.data) : []}
            reload={reload}
          />
        </TabsContent>
        <TabsContent value="payments">
          <PaymentsTab order={order} agreed={agreed} setAgreed={setAgreed} reload={reload} />
        </TabsContent>
        <TabsContent value="documents">
          <DocumentsTab order={order} reload={reload} />
        </TabsContent>
        <TabsContent value="history">
          {history.loading ? <Loading /> : null}
          {history.error ? <LoadError message={history.error} onRetry={() => void history.reload()} /> : null}
          <div className="space-y-3">
            {(history.data ?? []).length === 0 ? <Empty title="История пуста" text="Изменения стоимости, этапа и состава появятся здесь." /> : null}
            {(history.data ?? []).map((item) => (
              <div key={item.id} className="rounded-lg border border-line bg-card px-3 py-2 text-sm">
                <p>
                  {item.field_label}: {item.old_value || "пусто"} → {item.new_value || "пусто"}
                </p>
                <p className="text-muted">
                  {item.actor_name || "Сотрудник"} · {formatDateTime(item.created_at)}
                </p>
              </div>
            ))}
          </div>
        </TabsContent>
      </Tabs>
      {access.annul_order && order.change_requests.length ? (
        <section className="space-y-2 rounded-xl border border-line bg-card p-4">
          <h2 className="text-sm font-medium">Запросы на правку</h2>
          {order.change_requests.map((item) => (
            <div key={item.id} className="text-sm">
              <p>
                {item.author_name || "Агент"}: {item.text}
              </p>
              <p className="text-muted">{item.state_label}</p>
              {item.state === "pending" ? (
                <Button
                  className="mt-2"
                  variant="outline"
                  disabled={pending}
                  onClick={() =>
                    void api(`/api/orders/${order.id}/change-request/${item.id}/read/`, { method: "POST", body: {} }).then(reload)
                  }
                >
                  Прочитано
                </Button>
              ) : null}
            </div>
          ))}
        </section>
      ) : null}
      {directorAssigns ? (
        <section className="grid gap-3 rounded-xl border border-line bg-card p-4 md:grid-cols-[1fr_auto] md:items-end">
          <Field label="Переназначить агента" hint="Снять заказ с агента и передать другому может директор или диспетчер.">
            <PersonSelect value={agentId} onChange={setAgentId} people={people} emptyLabel="Не назначен" />
          </Field>
          <Button variant="outline" disabled={pending} onClick={() => void reassignAgent()}>
            {pending ? "Сохраняю…" : "Переназначить"}
          </Button>
        </section>
      ) : null}
      <FormError message={error} />
      <FormSaved message={saved} />
      <div className="flex flex-wrap gap-2">
        {access.request_change ? (
          <section className="w-full space-y-2 rounded-xl border border-line bg-card p-4">
            <Field label="Запрос директору" hint="Состав и прочие правки заказа директор видит как уведомление.">
              <Textarea value={changeText} onChange={(event) => setChangeText(event.target.value)} placeholder="Что изменить в заказе" />
            </Field>
            <Button
              variant="outline"
              disabled={pending || !changeText.trim()}
              onClick={() => {
                setError(null)
                setPending(true)
                void api(`/api/orders/${order.id}/change-request/`, { method: "POST", body: { text: changeText.trim() } })
                  .then(() => {
                    setChangeText("")
                    setSaved("Запрос отправлен директору.")
                    reload()
                  })
                  .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Запрос не отправлен."))
                  .finally(() => setPending(false))
              }}
            >
              Отправить запрос
            </Button>
          </section>
        ) : null}
        {access.mark_ready ? (
          <>
            <Button
              variant="outline"
              disabled={pending || Boolean(order.assembled_at)}
              onClick={() => {
                setError(null)
                setPending(true)
                void api(`/api/orders/${order.id}/ready/`, { method: "POST", body: { kind: "assembled" } })
                  .then(() => {
                    setSaved("Агенту отправлено: заказ собран.")
                    reload()
                  })
                  .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Отметка не сохранена."))
                  .finally(() => setPending(false))
              }}
            >
              {order.assembled_at ? `Заказ собран · ${formatDateTime(order.assembled_at)}` : "Заказ собран"}
            </Button>
            <Button
              variant="outline"
              disabled={pending || Boolean(order.transport_marked_at)}
              onClick={() => {
                setError(null)
                setPending(true)
                void api(`/api/orders/${order.id}/ready/`, { method: "POST", body: { kind: "transport" } })
                  .then(() => {
                    setSaved("Агенту отправлено: транспорт назначен.")
                    reload()
                  })
                  .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Отметка не сохранена."))
                  .finally(() => setPending(false))
              }}
            >
              {order.transport_marked_at ? `Транспорт назначен · ${formatDateTime(order.transport_marked_at)}` : "Транспорт назначен"}
            </Button>
          </>
        ) : null}
        {access.finish_checkout ? (
          <Button
            disabled={pending}
            onClick={() => {
              setError(null)
              setPending(true)
              void api(`/api/orders/${order.id}/finish/`, { method: "POST", body: {} })
                .then(() => {
                  setSaved("Заказ оформлен. Форма скрыта, правки идут запросом директору.")
                  reload()
                })
                .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Заказ не оформлен."))
                .finally(() => setPending(false))
            }}
          >
            {pending ? "Оформляю…" : "Оформить заказ"}
          </Button>
        ) : null}
        {access.open_editing ? (
          <Button
            disabled={pending}
            onClick={() => {
              setError(null)
              setPending(true)
              void api(`/api/orders/${order.id}/editing/`, { method: "POST", body: { open: true } })
                .then(() => {
                  setSaved("Заказ открыт.")
                  reload()
                })
                .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Заказ не открыт."))
                .finally(() => setPending(false))
            }}
          >
            Открыть заказ
          </Button>
        ) : null}
        {access.close_editing ? (
          <Button
            variant="outline"
            disabled={pending}
            onClick={() => {
              setError(null)
              setPending(true)
              void api(`/api/orders/${order.id}/editing/`, { method: "POST", body: { open: false } })
                .then(() => {
                  setSaved("Редактирование закрыто.")
                  reload()
                })
                .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Редактирование не закрыто."))
                .finally(() => setPending(false))
            }}
          >
            Закрыть редактирование
          </Button>
        ) : null}
        {access.edit_summary ? (
          <Button disabled={pending} onClick={() => void save(false)}>
            {pending ? "Сохраняю…" : "Сохранить заказ"}
          </Button>
        ) : (
          <p className="text-sm text-muted">
            {order.checked_out
              ? "Заказ оформлен. Агент, диспетчер и логист правят его запросом директору."
              : "Для этой роли карточка открыта для просмотра."}
          </p>
        )}
        {access.close_order && order.stage !== "cancelled" ? (
          <Button
            variant="outline"
            disabled={pending || order.settlement_status === "settled"}
            onClick={() => {
              if (order.settlement_status === "settled") return
              setError(null)
              setPending(true)
              void api(`/api/orders/${order.id}/paid/`, { method: "POST", body: {} })
                .then(() => {
                  setSaved("Агенту отправлено: заказ оплачен.")
                  reload()
                })
                .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Оплата не отмечена."))
                .finally(() => setPending(false))
            }}
          >
            {order.settlement_status === "settled" ? "Оплачено" : "Оплачено"}
          </Button>
        ) : null}
        {access.close_order && order.stage !== "completed" && order.stage !== "cancelled" ? (
          <Button variant="outline" disabled={pending} onClick={() => setCloseOpen(true)}>
            Заказ выполнен
          </Button>
        ) : null}
        {access.close_order && order.stage === "completed" ? (
          <Button variant="outline" disabled>
            Заказ выполнен
          </Button>
        ) : null}
        {access.request_cancellation && order.stage !== "cancelled" ? (
          <Button variant="outline" disabled={pending} onClick={() => setRequestOpen(true)}>
            Запросить аннуляцию
          </Button>
        ) : null}
        {access.annul_order && order.stage !== "cancelled" ? (
          <Button variant="outline" disabled={pending} onClick={() => setAnnulOpen(true)}>
            Аннулировать
          </Button>
        ) : null}
        {access.annul_order && order.cancellation_state === "pending" ? (
          <Button
            variant="ghost"
            disabled={pending}
            onClick={() => void api(`/api/orders/${order.id}/cancellation-request/reject/`, { method: "POST", body: {} }).then(reload)}
          >
            Не аннулировать
          </Button>
        ) : null}
        {access.delete_order ? (
          <Button variant="danger" disabled={pending} onClick={() => setDeleteOpen(true)}>
            Удалить заказ
          </Button>
        ) : null}
      </div>
      <Dialog open={closeOpen} onOpenChange={setCloseOpen}>
        <DialogContent>
          <DialogTitle>Перед закрытием</DialogTitle>
          <DialogDescription>Это напоминание, не запрет. Заказ закроется только после подтверждения.</DialogDescription>
          <div className="mt-3 space-y-2 text-sm">
            <p>Оплата: {order.close_hints.settlement_label || "скрыта для этой роли"}.</p>
            <p>Остаток: {order.totals ? formatMoney(order.totals.remainder) : "сумма скрыта"}.</p>
            <p>{order.close_hints.act_attached ? "Акт приложен." : "Акт ещё не приложен."}</p>
            {order.close_hints.unfinished_assignments.length === 0 ? <p>Незавершённых заданий нет.</p> : <p>Незавершённые задания:</p>}
            {order.close_hints.unfinished_assignments.map((item) => (
              <p key={item.id}>
                {item.work_type} · {item.status_label}
              </p>
            ))}
            <Button disabled={pending} onClick={() => void closeOrder()}>
              Всё равно закрыть
            </Button>
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={requestOpen} onOpenChange={setRequestOpen}>
        <DialogContent>
          <DialogTitle>Запрос на аннуляцию</DialogTitle>
          <DialogDescription>Заказ не аннулируется сразу. Директор увидит причину и решит сам.</DialogDescription>
          <Textarea className="mt-3" value={requestReason} onChange={(event) => setRequestReason(event.target.value)} placeholder="Почему заказ нужно аннулировать" />
          <Button className="mt-3" disabled={pending || !requestReason.trim()} onClick={() => void askCancellation()}>
            Отправить директору
          </Button>
        </DialogContent>
      </Dialog>
      <Dialog open={annulOpen} onOpenChange={setAnnulOpen}>
        <DialogContent>
          <DialogTitle>Аннулировать заказ</DialogTitle>
          <DialogDescription>Заказ останется в списке со статусом «Отменён».</DialogDescription>
          <Textarea className="mt-3" value={annulReason} onChange={(event) => setAnnulReason(event.target.value)} placeholder="Причина аннуляции" />
          <Button className="mt-3" disabled={pending || !annulReason.trim()} onClick={() => void annulOrder()}>
            Аннулировать
          </Button>
        </DialogContent>
      </Dialog>
      <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <DialogContent>
          <DialogTitle>Удалить заказ</DialogTitle>
          <DialogDescription>Заказ пропадёт из кабинета. Это может сделать только директор.</DialogDescription>
          <Button className="mt-3" variant="danger" disabled={pending} onClick={() => void deleteOrder()}>
            Удалить
          </Button>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function ContactsTab({ order, reload }: { order: OrderDetail; reload: () => void }) {
  const meta = useMeta()
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [role, setRole] = useState("additional")
  const [error, setError] = useState<string | null>(null)

  async function add() {
    setError(null)
    try {
      await api(`/api/orders/${order.id}/contacts/`, {
        body: { full_name: name, phone, role },
        idempotencyKey,
      })
      setName("")
      setPhone("")
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Контакт не добавлен.")
    }
  }

  return (
    <div className="space-y-3">
      {order.contacts.map((link) => (
        <div key={link.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-card px-3 py-2">
          <Link to={`/contacts/${link.contact.id}`} className="underline">
            {link.contact.full_name || link.contact.phone || "Контакт"} · {link.role_label}
          </Link>
          {link.role === "customer" && order.access.edit_contacts ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() => void api(`/api/orders/${order.id}/contacts/${link.id}/`, { method: "PATCH", body: { role: "additional" } }).then(reload)}
            >
              Сделать дополнительным
            </Button>
          ) : null}
        </div>
      ))}
      {order.access.edit_contacts ? (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="ФИО" />
            <Input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="Телефон" />
            <ChoiceSelect value={role} choices={meta?.contact_roles ?? []} onChange={setRole} />
          </div>
          <FormError message={error} />
          <Button variant="outline" onClick={() => void add()}>
            Добавить контакт
          </Button>
        </>
      ) : null}
    </div>
  )
}

function DeceasedTab({ order, reload }: { order: OrderDetail; reload: () => void }) {
  const [query, setQuery] = useState("")
  const [name, setName] = useState("")
  const found = useQuery<Page<Deceased>>(withQuery("/api/deceased/", { q: query }))
  const [error, setError] = useState<string | null>(null)

  async function choose(id: number | null, newName = "") {
    setError(null)
    try {
      await api(`/api/orders/${order.id}/`, {
        method: "PATCH",
        body: newName ? { new_deceased_name: newName } : { deceased_id: id },
      })
      setName("")
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Данные усопшего не сохранены.")
    }
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2 text-sm">
        {[
          ["ФИО", order.deceased?.full_name || "не указано"],
          ["Дата рождения", order.deceased?.birth_date ? formatDay(order.deceased.birth_date) : "не указана"],
          ["Дата смерти", order.deceased?.death_date ? formatDay(order.deceased.death_date) : "не указана"],
          ["Место смерти", order.deceased?.death_place || "не указано"],
          [
            "Место погребения",
            order.burial_place
              ? order.burial_place.address
                ? `${order.burial_place.name} — ${order.burial_place.address}`
                : order.burial_place.name
              : "не указано",
          ],
        ].map(([label, value]) => (
          <p key={label}>
            <span className="text-muted">{label}: </span>
            {value}
          </p>
        ))}
      </div>
      <p className="text-sm text-muted">На первом обращении ФИО не обязательно.</p>
      {order.access.edit_deceased ? (
      <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Найти существующее ФИО" />
      </div>
      <div className="space-y-1">
        {(found.data ? unwrap(found.data) : []).map((item) => (
          <button key={item.id} type="button" className="block text-sm underline" onClick={() => void choose(item.id)}>
            {item.full_name}
          </button>
        ))}
      </div>
      <div className="flex gap-2">
        <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Новое ФИО" />
        <Button variant="outline" onClick={() => void choose(null, name)}>
          Сохранить ФИО
        </Button>
      </div>
      {order.deceased ? (
        <Button variant="ghost" onClick={() => void choose(null)}>
          Убрать связь, запись усопшего не удалять
        </Button>
      ) : null}
      <FormError message={error} />
      </div>
      ) : null}
    </div>
  )
}

function LockedOrderFacts({ order }: { order: OrderDetail }) {
  const rows = [
    ["Заказчик", order.customer_name || "не указан"],
    ["Телефон", order.phone_hidden ? "номер скрыт" : order.customer_phone || "не указан"],
    ["Усопший", order.deceased?.full_name || order.deceased_name || "не указан"],
    ["Адрес", order.client_address || "не указан"],
    ["Морг", order.morgue ? (order.morgue.address ? `${order.morgue.name} — ${order.morgue.address}` : order.morgue.name) : "не выбран"],
    ["Место погребения", order.burial_place ? (order.burial_place.address ? `${order.burial_place.name} — ${order.burial_place.address}` : order.burial_place.name) : "не выбрано"],
    ["Доставка принадлежностей", formatDateTime(order.belongings_delivery_at)],
    ["Отъезд на прощание", formatDateTime(order.farewell_departure_at)],
    ["Комментарий", order.comment || "нет"],
  ]
  return (
    <div className="space-y-2 text-sm">
      <p className="text-muted">Оформление заказа скрыто. Чтобы снова менять поля и состав, директор открывает заказ.</p>
      {rows.map(([label, value]) => (
        <p key={label}>
          <span className="text-muted">{label}: </span>
          {value}
        </p>
      ))}
    </div>
  )
}

type ServiceOffer = { name: string; price: string; unit: string }
type ServiceGroup = { title: string; items: ServiceOffer[] }

function LineDraft({
  line,
  order,
  director,
  reload,
}: {
  line: OrderDetail["lines"][number]
  order: OrderDetail
  director: boolean
  reload: () => void
}) {
  const [quantity, setQuantity] = useState(line.quantity)
  const [price, setPrice] = useState(line.price)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function save() {
    setError(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/lines/${line.id}/`, {
        method: "PATCH",
        body: director ? { quantity, price } : { quantity },
      })
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Позиция не сохранена.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="mt-2 space-y-2">
      <div className="grid gap-2 sm:grid-cols-[8rem_8rem_auto]">
        <Field label="Количество">
          <Input value={quantity} onChange={(event) => setQuantity(event.target.value)} />
        </Field>
        {director ? (
          <Field label={line.unit === "км" ? "Цена за км" : "Цена"}>
            <Input value={price} onChange={(event) => setPrice(event.target.value)} />
          </Field>
        ) : null}
        <div className="flex items-end">
          <Button variant="outline" disabled={pending} onClick={() => void save()}>
            {pending ? "Сохраняю…" : "Сохранить"}
          </Button>
        </div>
      </div>
      <FormError message={error} />
    </div>
  )
}

function LinesTab({
  order,
  products,
  services,
  servicesError,
  director,
  contractors,
  reload,
}: {
  order: OrderDetail
  products: CatalogItem[]
  services: ServiceGroup[]
  servicesError: string | null
  director: boolean
  contractors: CatalogItem[]
  reload: () => void
}) {
  const meta = useMeta()
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [productId, setProductId] = useState("")
  const [name, setName] = useState("")
  const [quantity, setQuantity] = useState("1")
  const [unit, setUnit] = useState("")
  const [price, setPrice] = useState("")
  const [contractorId, setContractorId] = useState("")
  const [catalogQuery, setCatalogQuery] = useState("")
  const [color, setColor] = useState("")
  const [height, setHeight] = useState("")
  const [size, setSize] = useState("")
  const [length, setLength] = useState("")
  const [inscription, setInscription] = useState("")
  const [serviceQuery, setServiceQuery] = useState("")
  const [openServiceGroups, setOpenServiceGroups] = useState<string[]>([])
  const [collapsedDuringSearch, setCollapsedDuringSearch] = useState<string[]>([])
  const [serviceName, setServiceName] = useState("")
  const [serviceQuantity, setServiceQuantity] = useState("1")
  const [servicePrice, setServicePrice] = useState("")
  const [error, setError] = useState<string | null>(null)
  const picked = products.find((item) => String(item.id) === productId)
  const options = picked?.options
  const catalog = catalogQuery.trim()
    ? products
        .filter((item) => `${item.name} ${item.sku ?? ""}`.toLowerCase().includes(catalogQuery.trim().toLowerCase()))
        .slice(0, 12)
    : []
  const query = serviceQuery.trim().toLowerCase()
  const serviceGroups = services
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => `${group.title} ${item.name}`.toLowerCase().includes(query)),
    }))
    .filter((group) => group.items.length > 0)
  const selectedService = services.flatMap((group) => group.items).find((item) => item.name === serviceName) ?? null

  function applyProduct(id: string) {
    setProductId(id)
    setColor("")
    setHeight("")
    setSize("")
    setLength("")
    setInscription("")
    const product = products.find((item) => String(item.id) === id)
    if (!product) return
    setName(product.name)
    setUnit(product.unit ?? "")
    if (product.default_price) setPrice(product.default_price)
  }

  async function add() {
    setError(null)
    try {
      await api(`/api/orders/${order.id}/lines/`, {
        body: {
          product_id: productId ? Number(productId) : null,
          name,
          quantity,
          unit,
          price: order.access.see_money && price !== "" ? price : undefined,
          color: color || undefined,
          height: height || undefined,
          size: size || undefined,
          length: length || undefined,
          inscription: inscription || undefined,
          contractor_id: contractorId ? Number(contractorId) : null,
        },
        idempotencyKey,
      })
      setName("")
      setPrice("")
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Позиция не добавлена.")
    }
  }

  function serviceGroupOpen(title: string) {
    if (openServiceGroups.includes(title)) return true
    return Boolean(query) && !collapsedDuringSearch.includes(title)
  }

  function toggleServiceGroup(title: string) {
    if (serviceGroupOpen(title)) {
      setOpenServiceGroups((current) => current.filter((item) => item !== title))
      if (query) setCollapsedDuringSearch((current) => (current.includes(title) ? current : [...current, title]))
      return
    }
    setOpenServiceGroups((current) => (current.includes(title) ? current : [...current, title]))
    setCollapsedDuringSearch((current) => current.filter((item) => item !== title))
  }

  function pickService(item: ServiceOffer) {
    const group = services.find((entry) => entry.items.some((row) => row.name === item.name))
    if (group) setOpenServiceGroups((current) => (current.includes(group.title) ? current : [...current, group.title]))
    setServiceName(item.name)
    setServicePrice(item.price)
    setServiceQuantity("1")
    setError(null)
  }

  async function addService() {
    if (!selectedService) {
      setError("Выберите услугу из каталога.")
      return
    }
    setError(null)
    try {
      await api(`/api/orders/${order.id}/lines/`, {
        body: {
          name: selectedService.name,
          quantity: serviceQuantity,
          unit: selectedService.unit || undefined,
          price: director && order.access.see_money ? servicePrice : undefined,
        },
        idempotencyKey,
      })
      setServiceName("")
      setServicePrice("")
      setServiceQuantity("1")
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Услуга не добавлена.")
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Сумма позиции считается на сервере: количество × цена. Итог заказа — сумма позиций, включая катафалк.</p>
      {!order.access.add_lines && order.access.request_change ? (
        <p className="text-sm text-muted">Состав заказа меняется запросом директору на вкладке «Сводка».</p>
      ) : null}
      {order.lines.map((line) => (
        <div key={line.id} className="grid gap-2 rounded-lg border border-line bg-card p-3 md:grid-cols-[1.4fr_0.6fr_0.6fr_0.8fr]">
          <div>
            <p>{line.name}</p>
            <p className="text-sm text-muted">
              {line.quantity} {line.unit} × {formatMoney(line.price)} = {formatMoney(line.amount)}
            </p>
            <p className="text-sm text-muted">{line.contractor?.name || "Исполнитель не указан"}</p>
            {line.delivery_label ? <p className="text-sm text-muted">Доставка: {line.delivery_label}</p> : null}
            {order.access.add_lines ? (
              <Button
                className="mt-2"
                variant="outline"
                onClick={() =>
                  void api(`/api/orders/${order.id}/lines/${line.id}/`, { method: "DELETE" }).then(reload)
                }
              >
                Убрать
              </Button>
            ) : null}
            {order.access.edit_lines ? (
              <LineDraft key={`${line.id}-${line.quantity}-${line.price}`} line={line} order={order} director={director && order.access.see_money} reload={reload} />
            ) : null}
            {order.access.edit_logistics ? (
              <div className="mt-2 max-w-xs">
                <ChoiceSelect
                  value={line.delivery || ""}
                  choices={meta?.line_deliveries ?? []}
                  allowEmpty
                  emptyLabel="Доставка не назначена"
                  onChange={(delivery) =>
                    void api(`/api/orders/${order.id}/lines/${line.id}/`, { method: "PATCH", body: { delivery } }).then(reload)
                  }
                />
              </div>
            ) : null}
          </div>
          {order.access.edit_lines ? (
            <ChoiceSelect
              value={line.status}
              choices={meta?.line_statuses ?? []}
              onChange={(status) => void api(`/api/orders/${order.id}/lines/${line.id}/`, { method: "PATCH", body: { status } }).then(reload)}
            />
          ) : (
            <StatusText label={line.status_label} tone={toneFor(line.status)} />
          )}
        </div>
      ))}
      {order.lines.length === 0 ? <Empty title="Состав пуст" text="Добавьте товар или услугу. Цену можно не указывать." /> : null}
      {order.access.add_lines ? (
        <div className="space-y-3 rounded-lg border border-line bg-card p-3">
          <p className="text-sm font-medium">Каталог</p>
          <Field label="Найти товар">
            <Input value={catalogQuery} onChange={(event) => setCatalogQuery(event.target.value)} placeholder="Название или артикул" />
          </Field>
          <Field label="Количество">
            <Input value={quantity} onChange={(event) => setQuantity(event.target.value)} />
          </Field>
          {!catalogQuery.trim() ? <p className="text-sm text-muted">Введите название, чтобы выбрать позицию из каталога.</p> : null}
          <div className="grid gap-2 sm:grid-cols-2">
            {catalog.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`rounded-lg border px-3 py-2 text-left text-sm ${String(item.id) === productId ? "border-[#1f6b3a] bg-[#e7f0eb]" : "border-line bg-white"}`}
                onClick={() => applyProduct(String(item.id))}
              >
                <span className="block">{item.name}</span>
                {item.options?.crematorium ? (
                  <span className="mt-1 inline-block rounded-full bg-[#e7f2ea] px-2 py-0.5 text-xs text-[#1d6b3a]">Подходит в крематорий</span>
                ) : null}
                <CatalogDescription text={item.options?.description} compact />
                <span className="block text-muted">{item.default_price ? `${formatMoney(item.default_price)} ₽` : "цена в карточке"}</span>
              </button>
            ))}
          </div>
          {catalogQuery.trim() && catalog.length === 0 ? <p className="text-sm text-muted">В каталоге ничего не найдено.</p> : null}
          {options?.colors?.length ? (
            <Field label="Цвет">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={color} onChange={(event) => setColor(event.target.value)}>
                <option value="">Выберите</option>
                {options.colors.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </Field>
          ) : null}
          {options?.heights?.length ? (
            <Field label="Высота">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={height} onChange={(event) => setHeight(event.target.value)}>
                <option value="">Выберите</option>
                {options.heights.map((item) => (
                  <option key={item.name} value={item.name}>{item.name} · {formatMoney(item.price)} ₽</option>
                ))}
              </select>
            </Field>
          ) : null}
          {options?.sizes?.length ? (
            <Field label="Полнота">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={size} onChange={(event) => setSize(event.target.value)}>
                <option value="">Выберите</option>
                {options.sizes.map((item) => (
                  <option key={item.name} value={item.name}>{item.name} · {formatMoney(item.price)} ₽</option>
                ))}
              </select>
            </Field>
          ) : null}
          {options?.lengths?.length ? (
            <Field label="Длина">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={length} onChange={(event) => setLength(event.target.value)}>
                <option value="">Выберите</option>
                {options.lengths.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </Field>
          ) : null}
          {options?.inscriptions?.length ? (
            <Field label="Надпись">
              <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={inscription} onChange={(event) => setInscription(event.target.value)}>
                <option value="">Выберите</option>
                {options.inscriptions.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </Field>
          ) : null}
        </div>
      ) : null}
      {director && order.access.add_lines ? (
        <div className="space-y-3 rounded-lg border border-line bg-card p-3">
          <p className="text-sm font-medium">Каталог услуг</p>
          <Field label="Найти услугу">
            <Input
              value={serviceQuery}
              onChange={(event) => {
                setServiceQuery(event.target.value)
                setCollapsedDuringSearch([])
              }}
              placeholder="Маршрут, бригада или пакет"
            />
          </Field>
          {servicesError ? <p className="text-sm text-amber">{servicesError}</p> : null}
          {serviceGroups.map((group) => {
            const open = serviceGroupOpen(group.title)
            return (
              <div key={group.title} className="space-y-2">
                <button
                  type="button"
                  className="flex w-full items-center justify-between rounded-lg border border-line bg-white px-3 py-2 text-left text-sm"
                  aria-expanded={open}
                  onClick={() => toggleServiceGroup(group.title)}
                >
                  <span>{group.title}</span>
                  <span className="text-muted">{open ? "Свернуть" : `Открыть · ${group.items.length}`}</span>
                </button>
                {open ? (
                  <div className="grid gap-2 sm:grid-cols-2">
                    {group.items.map((item) => (
                      <button
                        key={item.name}
                        type="button"
                        className={`rounded-lg border px-3 py-2 text-left text-sm ${item.name === serviceName ? "border-[#1f6b3a] bg-[#e7f0eb]" : "border-line bg-white"}`}
                        onClick={() => pickService(item)}
                      >
                        <span className="block">{item.name}</span>
                        <span className="text-muted">{item.unit === "км" ? `${formatMoney(item.price)} ₽/км` : `${formatMoney(item.price)} ₽`}</span>
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            )
          })}
          {services.length > 0 && serviceGroups.length === 0 ? <p className="text-sm text-muted">В каталоге услуг ничего не найдено.</p> : null}
          {selectedService ? (
            <div className="grid gap-3 md:grid-cols-2">
              <Field label={selectedService.unit === "км" ? "Километры" : "Количество"}>
                <Input value={serviceQuantity} onChange={(event) => setServiceQuantity(event.target.value)} />
              </Field>
              {order.access.see_money ? (
                <Field label={selectedService.unit === "км" ? "Цена за км" : "Цена"}>
                  <Input value={servicePrice} onChange={(event) => setServicePrice(event.target.value)} />
                </Field>
              ) : null}
            </div>
          ) : (
            <p className="text-sm text-muted">Выберите услугу, затем укажите количество. Цену может изменить директор.</p>
          )}
          <Button variant="outline" onClick={() => void addService()}>
            Добавить услугу
          </Button>
        </div>
      ) : null}
      {order.access.edit_lines && order.access.see_money ? (
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Из справочника">
          <RefSelect value={productId} onChange={applyProduct} items={products} emptyLabel="Без справочника" />
        </Field>
        <Field label="Наименование">
          <Input value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Количество">
          <Input value={quantity} onChange={(event) => setQuantity(event.target.value)} />
        </Field>
        <Field label="Единица">
          <Input value={unit} onChange={(event) => setUnit(event.target.value)} />
        </Field>
        <Field label="Цена">
          <Input value={price} onChange={(event) => setPrice(event.target.value)} placeholder="Можно пустой" />
        </Field>
        {order.access.edit_logistics ? (
          <Field label="Подрядчик">
            <RefSelect value={contractorId} onChange={setContractorId} items={contractors} emptyLabel="Не указан" />
          </Field>
        ) : null}
      </div>
      ) : null}
      <FormError message={error} />
      {order.access.add_lines ? (
        <Button variant="outline" onClick={() => void add()}>
          Добавить из каталога
        </Button>
      ) : null}
    </div>
  )
}

function LogisticsTab({
  order,
  people,
  vehicles,
  crews,
  places,
  contractors,
  reload,
}: {
  order: OrderDetail
  people: StaffMember[]
  vehicles: CatalogItem[]
  crews: CatalogItem[]
  places: CatalogItem[]
  contractors: CatalogItem[]
  reload: () => void
}) {
  const meta = useMeta()
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [workType, setWorkType] = useState("")
  const [assigneeId, setAssigneeId] = useState("")
  const [vehicleId, setVehicleId] = useState("")
  const [crewId, setCrewId] = useState("")
  const [placeId, setPlaceId] = useState("")
  const [contractorId, setContractorId] = useState("")
  const [start, setStart] = useState("")
  const [end, setEnd] = useState("")
  const [comment, setComment] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [conflicts, setConflicts] = useState<OrderDetail["assignments"][number]["conflicts"]>([])

  async function add(acknowledge: boolean) {
    setError(null)
    try {
      await api(`/api/orders/${order.id}/assignments/`, {
        body: {
          work_type: workType,
          assignee_id: assigneeId ? Number(assigneeId) : null,
          vehicle_id: vehicleId ? Number(vehicleId) : null,
          crew_id: crewId ? Number(crewId) : null,
          place_id: placeId ? Number(placeId) : null,
          contractor_id: contractorId ? Number(contractorId) : null,
          planned_start: fromMoscowInput(start),
          planned_end: fromMoscowInput(end),
          comment,
          acknowledge_overlap: acknowledge,
        },
        idempotencyKey,
      })
      setConflicts([])
      setWorkType("")
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409 && reason.payload && typeof reason.payload === "object") {
        const found = (reason.payload as { conflicts?: OrderDetail["assignments"][number]["conflicts"] }).conflicts ?? []
        setConflicts(found)
        setError("Есть пересечение. Задание не создано.")
        return
      }
      setError(reason instanceof Error ? reason.message : "Задание не создано.")
    }
  }

  return (
    <div className="space-y-4">
      <ContractorDesk order={order} reload={reload} />
      {order.assignments.filter((item) => item.kind !== "goods" && item.kind !== "transport").map((item) => (
        <div key={item.id} className="rounded-lg border border-line bg-card p-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-medium">{item.work_type}</p>
            <StatusText label={item.status_label} tone={toneFor(item.status)} />
          </div>
          <p className="text-muted">
            {formatDateTime(item.planned_start)} — {formatDateTime(item.planned_end)}
          </p>
            <p className="text-muted">
            {[item.contractor?.name, item.assignee?.name, item.vehicle?.name, item.crew?.name, item.place?.name].filter(Boolean).join(" · ") || "Ресурсы не выбраны"}
          </p>
          {item.conflicts.map((conflict) => (
            <p key={`${conflict.assignment_id}-${conflict.resource}`} className="text-clay">
              Пересечение: {conflict.resource_label} {conflict.resource_name}, заказ {conflict.order_number}
            </p>
          ))}
        </div>
      ))}
      {order.access.edit_logistics ? (
      <>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Тип работы">
          <Input value={workType} onChange={(event) => setWorkType(event.target.value)} />
        </Field>
        <Field label="Ответственный">
          <PersonSelect value={assigneeId} onChange={setAssigneeId} people={people} emptyLabel="Не назначен" />
        </Field>
        <Field label="Транспорт">
          <RefSelect value={vehicleId} onChange={setVehicleId} items={vehicles} emptyLabel="Не выбран" />
        </Field>
        <Field label="Бригада">
          <RefSelect value={crewId} onChange={setCrewId} items={crews} emptyLabel="Не выбрана" />
        </Field>
        <Field label="Подрядчик">
          <RefSelect value={contractorId} onChange={setContractorId} items={contractors} emptyLabel="Не выбран" />
        </Field>
        <Field label="Место">
          <RefSelect value={placeId} onChange={setPlaceId} items={places} emptyLabel="Не выбрано" />
        </Field>
        <Field label="Начало">
          <Input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} />
        </Field>
        <Field label="Окончание">
          <Input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} />
        </Field>
      </div>
      <Textarea value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Комментарий к заданию" />
      <FormError message={error} />
      {conflicts.length ? (
        <Button variant="danger" onClick={() => void add(true)}>
          Всё равно сохранить
        </Button>
      ) : (
        <Button variant="outline" onClick={() => void add(false)}>
          Добавить задание
        </Button>
      )}
      </>
      ) : null}
      <p className="text-xs text-muted">Справочник статусов задания: {(meta?.assignment_statuses ?? []).map((item) => item.label).join(", ")}.</p>
    </div>
  )
}

function PaymentsTab({
  order,
  agreed,
  setAgreed,
  reload,
}: {
  order: OrderDetail
  agreed: string
  setAgreed: (value: string) => void
  reload: () => void
}) {
  const meta = useMeta()
  const me = useMe()
  const agentPaysCash = agentOnly(me)
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [amount, setAmount] = useState("")
  const [paidOn, setPaidOn] = useState(new Date().toISOString().slice(0, 10))
  const [method, setMethod] = useState("cash")
  const [confirm, setConfirm] = useState("recorded")
  const [note, setNote] = useState("")
  const [receipt, setReceipt] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const cashless = ["terminal", "link", "qr", "card", "transfer"].includes(method)

  async function add() {
    setError(null)
    try {
      if (method === "cash") {
        const form = new FormData()
        form.set("amount", amount)
        form.set("paid_on", paidOn)
        form.set("method", method)
        form.set("note", note)
        if (order.access.confirm_payment) form.set("confirm_status", confirm)
        if (receipt) form.set("confirmation_file", receipt)
        await api(`/api/orders/${order.id}/payments/`, { form, idempotencyKey })
      } else {
        await api(`/api/orders/${order.id}/payments/`, {
          body: {
            amount,
            paid_on: paidOn,
            method,
            note,
            ...(order.access.confirm_payment ? { confirm_status: confirm } : {}),
          },
          idempotencyKey,
        })
      }
      setAmount("")
      setReceipt(null)
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Оплата не сохранена.")
    }
  }

  return (
    <div className="space-y-4">
      {order.totals ? (
        <div className="grid gap-2 rounded-lg bg-paper p-3 text-sm md:grid-cols-2">
          <p>Сумма позиций: {formatMoney(order.totals.lines_total)}</p>
          <p className={Number(order.totals.paid) > 0 ? "font-medium text-[#1f7a32]" : undefined}>
            Оплачено: {formatMoney(order.totals.paid)}
          </p>
          <p>Остаток: {formatMoney(order.totals.remainder)}</p>
          <p>{order.settlement_label || "Не оплачено"}</p>
        </div>
      ) : null}
      {order.access.see_money ? (
        <>
          <Field label="Согласованная стоимость" hint="Сохраняется кнопкой «Сохранить заказ» на сводке и попадает в историю.">
            <Input value={agreed} onChange={(event) => setAgreed(event.target.value)} disabled={!order.access.edit_summary} />
          </Field>
          {order.access.edit_summary && order.totals ? (
            <Button variant="outline" onClick={() => setAgreed(order.totals?.lines_total ?? "")}>
              Подставить сумму позиций
            </Button>
          ) : null}
        </>
      ) : null}
      {order.payments.map((payment) => (
        <div key={payment.id} className="rounded-lg border border-line bg-card p-3 text-sm">
          <p>
            {formatMoney(payment.amount)} · {formatDay(payment.paid_on)} · {payment.method_label}
          </p>
          <p className="text-muted">
            {payment.confirm_label}
            {payment.awaiting_provider ? " · ждёт эквайринг, в остаток не входит" : ""}
            {payment.reconciled ? " · сверено" : " · не сверено"}
            {payment.created_by ? ` · создал ${payment.created_by.name}` : ""}
            {payment.confirmed_by ? ` · подтвердил ${payment.confirmed_by.name}` : ""}
          </p>
          {order.access.reconcile_payment && !payment.reconciled ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() => void api(`/api/orders/${order.id}/payments/${payment.id}/reconcile/`, { method: "POST", body: {} }).then(reload)}
            >
              {payment.method === "cash" ? "Сверить при сдаче кассы" : "Сверить с банком"}
            </Button>
          ) : null}
          {order.access.confirm_payment && payment.confirm_status !== "confirmed" ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                void api(`/api/orders/${order.id}/payments/${payment.id}/`, { method: "PATCH", body: { confirm_status: "confirmed" } }).then(reload)
              }
            >
              Подтвердить оплату
            </Button>
          ) : null}
          {payment.download_url ? (
            <button type="button" className="underline" onClick={() => void downloadFile(payment.download_url!, "payment")}>
              Файл
            </button>
          ) : null}
        </div>
      ))}
      {order.access.record_payment ? (
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Сумма">
          <Input value={amount} onChange={(event) => setAmount(event.target.value)} />
        </Field>
        <Field label="Дата">
          <Input type="date" value={paidOn} onChange={(event) => setPaidOn(event.target.value)} />
        </Field>
        <Field label="Способ">
          <ChoiceSelect value={method} choices={meta?.payment_methods ?? []} onChange={setMethod} />
        </Field>
        {order.access.confirm_payment ? (
          <Field label="Подтверждение">
            <ChoiceSelect value={confirm} choices={meta?.payment_confirms ?? []} onChange={setConfirm} />
          </Field>
        ) : null}
        {method === "cash" && agentPaysCash ? (
          <p className="text-sm text-muted md:col-span-2">Укажите сумму, которую получили на руки. Фото чека агенту не нужно.</p>
        ) : null}
        {method === "cash" && !agentPaysCash ? (
          <Field label="Фото чека" hint="Для наличных файл обязателен.">
            <Input type="file" accept="image/*,.pdf" onChange={(event) => setReceipt(event.target.files?.[0] ?? null)} />
          </Field>
        ) : null}
      </div>
      ) : null}
      {order.access.record_payment && cashless ? (
        <p className="text-sm text-muted">Терминал, ссылка и QR фиксируются как ожидание. Эквайринг не подключён, сумма не становится оплаченной, пока банк не подтвердит платёж.</p>
      ) : null}
      {order.access.record_payment ? (
        <>
          <Input value={note} onChange={(event) => setNote(event.target.value)} placeholder="Заметка, без юридического текста" />
          <FormError message={error} />
          <Button variant="outline" onClick={() => void add()}>
            Добавить оплату
          </Button>
        </>
      ) : null}
    </div>
  )
}

function DocumentsTab({ order, reload }: { order: OrderDetail; reload: () => void }) {
  const meta = useMeta()
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [docType, setDocType] = useState("")
  const [number, setNumber] = useState("")
  const [docDate, setDocDate] = useState("")
  const [version, setVersion] = useState("1")
  const [approval, setApproval] = useState("draft")
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function add() {
    setError(null)
    try {
      const form = new FormData()
      form.set("doc_type", docType)
      form.set("number", number)
      if (docDate) form.set("doc_date", docDate)
      form.set("version", version)
      form.set("approval_status", approval)
      form.set("is_test", order.is_test ? "true" : "false")
      if (file) form.set("file", file)
      await api(`/api/orders/${order.id}/documents/`, { form, idempotencyKey })
      setDocType("")
      setFile(null)
      setIdempotencyKey(crypto.randomUUID())
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Документ не сохранён.")
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Система не составляет юридический текст. Фотоотчёт и акт — это файл, который прикладывает сотрудник.</p>
      {order.documents.map((document) => (
        <div key={document.id} className="rounded-lg border border-line bg-card p-3 text-sm">
          <p>
            {document.doc_type} · версия {document.version} · {document.approval_label}
          </p>
          <p className="text-muted">
            {document.number || "без номера"} · {formatDay(document.doc_date)}
          </p>
          {document.download_url ? (
            <button type="button" className="underline" onClick={() => void downloadFile(document.download_url!, document.number || "document")}>
              Скачать файл
            </button>
          ) : (
            <p className="text-muted">Файл не приложен.</p>
          )}
        </div>
      ))}
      {order.access.edit_documents ? (
      <>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => setDocType("Фотоотчёт")}>
          Фотоотчёт
        </Button>
        <Button type="button" variant="outline" onClick={() => setDocType("Акт")}>
          Акт
        </Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Тип">
          <Input value={docType} onChange={(event) => setDocType(event.target.value)} />
        </Field>
        <Field label="Номер">
          <Input value={number} onChange={(event) => setNumber(event.target.value)} />
        </Field>
        <Field label="Дата">
          <Input type="date" value={docDate} onChange={(event) => setDocDate(event.target.value)} />
        </Field>
        <Field label="Версия">
          <Input value={version} onChange={(event) => setVersion(event.target.value)} />
        </Field>
        <Field label="Согласование">
          <ChoiceSelect value={approval} choices={meta?.document_approvals ?? []} onChange={setApproval} />
        </Field>
        <Field label="Файл">
          <Input type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        </Field>
      </div>
      <FormError message={error} />
      <Button variant="outline" onClick={() => void add()}>
        Добавить документ
      </Button>
      </>
      ) : null}
    </div>
  )
}
