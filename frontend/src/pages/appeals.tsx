import { useEffect, useMemo, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"

import { api, downloadFile, refreshCabinet, unwrap, useQuery, withQuery } from "../api.ts"
import {
  ChoiceSelect,
  Empty,
  Field,
  FormError,
  FormSaved,
  LoadError,
  Loading,
  PageHeader,
  PersonSelect,
  RecordLink,
  RefSelect,
  StatusText,
  TestMark,
  toneFor,
} from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "../components/ui/dialog.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime, fromMoscowInput } from "../format.ts"
import { can, hasDirectorAccess, useMe, useMeta } from "../shell.tsx"
import type { Appeal, CallLog, CatalogItem, Contact, Matches, OrderAccess, OrderListItem, Page, PlaceLists, StaffMember, Task } from "../types.ts"

export function AppealsPage() {
  const [params, setParams] = useSearchParams()
  const [draft, setDraft] = useState(params.get("q") ?? "")
  const [deleteTarget, setDeleteTarget] = useState<Appeal | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const meta = useMeta()
  const me = useMe()
  const query = useQuery<Page<Appeal>>(
    withQuery("/api/appeals/", {
      q: params.get("q") ?? "",
      status: params.get("status") ?? "",
      unassigned: can(me, "appeals_all") || can(me, "appeals_pool") ? (params.get("unassigned") ?? "") : "",
    }),
    can(me, "appeals_all") ? 20000 : 0,
  )
  const rows = query.data ? unwrap(query.data) : []

  return (
    <div>
      <PageHeader
        title="Обращения"
        text={
          can(me, "appeals_all")
            ? "Новый звонок остаётся отдельной записью. Если номер уже есть в базе, заявка помечается «Повторное» и рядом видна история заказов."
            : "Вам видны свои обращения и пул нераспределённых заявок. Чужие заявки и заказы скрыты."
        }
        action={
          can(me, "appeals_write") ? (
            <Button asChild>
              <Link to="/appeals/new">Новое обращение</Link>
            </Button>
          ) : null
        }
      />
      <form
        className="mb-4 grid gap-3 md:grid-cols-[1fr_180px_auto_auto]"
        onSubmit={(event) => {
          event.preventDefault()
          const next = new URLSearchParams(params)
          if (draft.trim()) next.set("q", draft.trim())
          else next.delete("q")
          setParams(next)
        }}
      >
        <Input value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Номер, имя, телефон или суть" />
        <ChoiceSelect
          value={params.get("status") ?? ""}
          choices={meta?.appeal_statuses ?? []}
          allowEmpty
          emptyLabel="Все статусы"
          onChange={(status) => {
            const next = new URLSearchParams(params)
            if (status) next.set("status", status)
            else next.delete("status")
            setParams(next)
          }}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={params.get("unassigned") === "1"}
            onChange={(event) => {
              const next = new URLSearchParams(params)
              if (event.target.checked) next.set("unassigned", "1")
              else next.delete("unassigned")
              setParams(next)
            }}
          />
          {can(me, "appeals_pool") && !can(me, "appeals_all") ? "Пул заявок" : "Без агента"}
        </label>
        <Button type="submit" variant="outline">
          Найти
        </Button>
      </form>
      {query.loading ? <Loading /> : null}
      {query.error ? <LoadError message={query.error} onRetry={() => void query.reload()} /> : null}
      {!query.loading && rows.length === 0 ? (
        <Empty
          title="Обращений нет"
          text={
            can(me, "appeals_all")
              ? "Создайте первое обращение. Для проверки оставьте пометку ТЕСТ."
              : "Создайте обращение у заказчика. Для проверки оставьте пометку ТЕСТ."
          }
        />
      ) : (
        <div className="space-y-2">
          {rows.map((appeal) => (
            <div key={appeal.id} className="flex flex-col gap-2 sm:flex-row sm:items-stretch">
              <div className="min-w-0 flex-1">
                <RecordLink
                  to={`/appeals/${appeal.id}`}
                  title={`${appeal.number} · ${appeal.person_name || "Имя не указано"}`}
                  meta={
                    <span className="flex items-center gap-2">
                      <TestMark on={appeal.is_test} />
                      <StatusText label={appeal.status_label} tone={toneFor(appeal.status)} />
                    </span>
                  }
                  text={`${appeal.phone_hidden ? "Номер скрыт" : appeal.phone || "Телефон не указан"} · ${appeal.source?.name || "источник не указан"} · ${appeal.summary || "Суть не заполнена"} · ${appeal.agent ? appeal.agent.name : "агент не назначен"}`}
                />
              </div>
              {appeal.can_delete ? (
                <Button
                  type="button"
                  variant="danger"
                  className="sm:self-center"
                  onClick={() => {
                    setDeleteError(null)
                    setDeleteTarget(appeal)
                  }}
                >
                  Удалить
                </Button>
              ) : null}
            </div>
          ))}
        </div>
      )}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => { if (!open) setDeleteTarget(null) }}>
        <DialogContent>
          <DialogTitle>Удалить обращение?</DialogTitle>
          <DialogDescription>
            {deleteTarget ? `${deleteTarget.number} пропадёт у всех ролей. Запись и история останутся в базе.` : ""}
          </DialogDescription>
          <FormError message={deleteError} />
          <Button
            className="mt-3"
            variant="danger"
            disabled={pending || !deleteTarget}
            onClick={() => {
              if (!deleteTarget) return
              setPending(true)
              setDeleteError(null)
              void api(`/api/appeals/${deleteTarget.id}/`, { method: "DELETE" })
                .then(() => {
                  setDeleteTarget(null)
                  refreshCabinet()
                  void query.reload()
                })
                .catch((reason: unknown) => {
                  setDeleteError(reason instanceof Error ? reason.message : "Обращение не удалено.")
                })
                .finally(() => setPending(false))
            }}
          >
            Удалить
          </Button>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export function AppealNewPage() {
  const navigate = useNavigate()
  const meta = useMeta()
  const me = useMe()
  const staff = useQuery<StaffMember[]>("/api/staff/")
  const morgueList = useQuery<PlaceLists>("/api/orders/checkout/")
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const [phone, setPhone] = useState("")
  const [matches, setMatches] = useState<Matches | null>(null)
  const [personName, setPersonName] = useState("")
  const [summary, setSummary] = useState("")
  const [channel, setChannel] = useState("call")
  const [sourceId, setSourceId] = useState("")
  const [dispatcherId, setDispatcherId] = useState("")
  const [agentId, setAgentId] = useState("")
  const [morgueId, setMorgueId] = useState("")
  const [burialPlaceId, setBurialPlaceId] = useState("")
  const [nextStep, setNextStep] = useState("")
  const [isTest, setIsTest] = useState(false)
  const [kind, setKind] = useState("company")
  const [pulled, setPulled] = useState("")
  const [recommenderName, setRecommenderName] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  useEffect(() => {
    if (kind !== "repeat") return
    let cancelled = false
    void api<{
      id: number | null
      number: string
      customer_name: string
      customer_phone: string
      phone_hidden: boolean
    }>("/api/orders/previous-customer/")
      .then((row) => {
        if (cancelled) return
        if (!row.id) {
          setPulled("Предыдущего заказа нет. Укажите заказчика вручную.")
          return
        }
        setPersonName(row.customer_name)
        if (!row.phone_hidden) setPhone(row.customer_phone)
        setPulled(`Из ${row.number} подтянуты данные заказчика.`)
      })
      .catch(() => {
        if (!cancelled) setPulled("Данные предыдущего заказа не подтянулись.")
      })
    return () => {
      cancelled = true
    }
  }, [kind])

  async function lookup(value: string) {
    if (value.replace(/\D/g, "").length < 6) {
      setMatches(null)
      return
    }
    try {
      setMatches(await api<Matches>(withQuery("/api/matches/", { phone: value })))
    } catch {
      setMatches(null)
    }
  }

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const created = await api<Appeal>("/api/appeals/", {
        body: {
          phone,
          person_name: personName,
          summary,
          channel,
          source_id: sourceId ? Number(sourceId) : null,
          dispatcher_id: dispatcherId ? Number(dispatcherId) : null,
          agent_id: agentId ? Number(agentId) : null,
          morgue_id: morgueId ? Number(morgueId) : null,
          burial_place_id: burialPlaceId ? Number(burialPlaceId) : null,
          next_step: nextStep,
          declared_kind: kind,
          recommender_name: kind === "recommendation" ? recommenderName : "",
          is_test: isTest,
        },
        idempotencyKey,
      })
      navigate(`/appeals/${created.id}`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Обращение не создано.")
    } finally {
      setPending(false)
    }
  }

  const people = staff.data ?? []
  const dispatchers = people.filter((person) => person.roles.includes("dispatcher") || hasDirectorAccess(person))
  const morgueRows = (morgueList.data?.morgues ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const cemeteryRows = (morgueList.data?.cemeteries ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const sourceRows = sources.data ? unwrap(sources.data) : []
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Новая заявка"
        text="Повторная отправка этой формы не создаст вторую запись. На новое обращение ставится задача перезвонить в течение 10 минут и открывается сделка."
      />
      {can(me, "appeals_write") ? (
      <Card>
        <CardContent className="space-y-4">
          <Field label="Какая заявка">
            <div className="grid gap-2 sm:grid-cols-3">
              {(
                [
                  ["company", "Заказ компании"],
                  ["recommendation", "Рекомендация"],
                  ["repeat", "Повторная"],
                ] as const
              ).map(([value, label]) => (
                <Button key={value} type="button" variant={kind === value ? "default" : "outline"} onClick={() => {
                  setKind(value)
                  if (value !== "repeat") setPulled("")
                }}>
                  {label}
                </Button>
              ))}
            </div>
            {kind === "repeat" && pulled ? <p className="text-sm text-[#3d5c32]">{pulled}</p> : null}
          </Field>
          {kind === "recommendation" ? (
            <Field label="Кто порекомендовал">
              <Input value={recommenderName} onChange={(event) => setRecommenderName(event.target.value)} />
            </Field>
          ) : null}
          <Field label="Телефон" hint="Совпадения показываются рядом и не сливаются автоматически.">
            <Input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              onBlur={() => void lookup(phone)}
              placeholder="+7 000 000-00-00"
            />
          </Field>
          <MatchList matches={matches} />
          <Field label="Имя">
            <Input value={personName} onChange={(event) => setPersonName(event.target.value)} />
          </Field>
          <Field label="Суть запроса">
            <Textarea value={summary} onChange={(event) => setSummary(event.target.value)} />
          </Field>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Канал">
              <ChoiceSelect value={channel} choices={meta?.appeal_channels ?? []} onChange={setChannel} />
            </Field>
            <Field label="Источник">
              <RefSelect value={sourceId} onChange={setSourceId} items={sourceRows} emptyLabel="Не выбран" />
            </Field>
            <Field label="Название морга">
              <RefSelect value={morgueId} onChange={setMorgueId} items={morgueRows} emptyLabel="Не выбран" />
            </Field>
            <Field label="Место погребения">
              <RefSelect value={burialPlaceId} onChange={setBurialPlaceId} items={cemeteryRows} emptyLabel="Не выбрано" />
            </Field>
            <Field label="Диспетчер">
              <PersonSelect value={dispatcherId} onChange={setDispatcherId} people={dispatchers} emptyLabel="Не назначен" />
            </Field>
            <Field label="Агент">
              <PersonSelect value={agentId} onChange={setAgentId} people={people} emptyLabel="Не назначен" />
            </Field>
          </div>
          <Field label="Следующий шаг">
            <Input value={nextStep} onChange={(event) => setNextStep(event.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={isTest} onChange={(event) => setIsTest(event.target.checked)} />
            Пометить как ТЕСТ. Не вводите реальные персональные данные.
          </label>
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void submit()}>
            {pending ? "Сохраняю…" : "Создать обращение"}
          </Button>
        </CardContent>
      </Card>
      ) : (
        <p className="text-sm text-muted">Создавать заявку могут агент, диспетчер и директор.</p>
      )}
    </div>
  )
}

export function AppealPage() {
  const { id } = useParams()
  const appeal = useQuery<Appeal>(id ? `/api/appeals/${id}/` : null)
  if (appeal.loading) return <Loading />
  if (appeal.error || !appeal.data) return <LoadError message={appeal.error || "Обращение не найдено."} onRetry={() => void appeal.reload()} />
  return (
    <AppealEditor
      key={appeal.data.id}
      appeal={appeal.data}
      onSaved={(next) => appeal.setData(next)}
      onOrdersChanged={() => {
        refreshCabinet()
        void appeal.reload(true)
      }}
    />
  )
}

function AppealEditor({
  appeal,
  onSaved,
  onOrdersChanged,
}: {
  appeal: Appeal
  onSaved: (appeal: Appeal) => void
  onOrdersChanged: () => void
}) {
  const meta = useMeta()
  const me = useMe()
  const assign = can(me, "assign_agent")
  const mine = appeal.agent?.id === me?.id
  const writable = can(me, "appeals_write") && (can(me, "appeals_all") || mine)
  const canAccept =
    can(me, "appeals_pool") &&
    !can(me, "appeals_all") &&
    !appeal.accepted_at &&
    (!appeal.agent || appeal.agent.id === me?.id)
  const canCreateOrder = (can(me, "orders_write") || can(me, "order_intake")) && (can(me, "orders_all") || mine)
  const seeOrders = can(me, "orders_all") || can(me, "orders_own")
  const staff = useQuery<StaffMember[]>(writable || assign ? "/api/staff/" : null)
  const morgueList = useQuery<PlaceLists>(writable ? "/api/orders/checkout/" : null)
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const tasks = useQuery<Page<Task>>(withQuery("/api/tasks/", { appeal: String(appeal.id) }))
  const [callbackTitle, setCallbackTitle] = useState("Перезвонить")
  const [callbackDue, setCallbackDue] = useState("")
  const [phone, setPhone] = useState(appeal.phone)
  const [personName, setPersonName] = useState(appeal.person_name)
  const [summary, setSummary] = useState(appeal.summary)
  const [channel, setChannel] = useState(appeal.channel)
  const [sourceId, setSourceId] = useState(appeal.source ? String(appeal.source.id) : "")
  const [dispatcherId, setDispatcherId] = useState(appeal.dispatcher ? String(appeal.dispatcher.id) : "")
  const [morgueId, setMorgueId] = useState(appeal.morgue ? String(appeal.morgue.id) : "")
  const [burialPlaceId, setBurialPlaceId] = useState(appeal.burial_place ? String(appeal.burial_place.id) : "")
  const [agentId, setAgentId] = useState(appeal.agent ? String(appeal.agent.id) : "")
  const [recommenderId, setRecommenderId] = useState(appeal.recommender ? String(appeal.recommender.id) : "")
  const [status, setStatus] = useState(appeal.status)
  const [nextStep, setNextStep] = useState(appeal.next_step)
  const [reason, setReason] = useState(appeal.reason)
  const [duplicateOf, setDuplicateOf] = useState(appeal.duplicate_of ? String(appeal.duplicate_of.id) : "")
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [orderOpen, setOrderOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const navigate = useNavigate()

  async function save() {
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      const updated = await api<Appeal>(`/api/appeals/${appeal.id}/`, {
        method: "PATCH",
        body: {
          ...(appeal.phone_hidden ? {} : { phone }),
          person_name: personName,
          summary,
          channel,
          source_id: sourceId ? Number(sourceId) : null,
          dispatcher_id: dispatcherId ? Number(dispatcherId) : null,
          agent_id: agentId ? Number(agentId) : null,
          morgue_id: morgueId ? Number(morgueId) : null,
          burial_place_id: burialPlaceId ? Number(burialPlaceId) : null,
          recommender_id: recommenderId ? Number(recommenderId) : null,
          status,
          next_step: nextStep,
          reason,
          duplicate_of_id: duplicateOf ? Number(duplicateOf) : null,
        },
      })
      onSaved(updated)
      setSaved("Обращение сохранено.")
    } catch (reasonCaught) {
      setSaved(null)
      setError(reasonCaught instanceof Error ? reasonCaught.message : "Обращение не сохранено.")
    } finally {
      setPending(false)
    }
  }

  const people = staff.data ?? []
  const dispatchers = people.filter((person) => person.roles.includes("dispatcher") || hasDirectorAccess(person))
  const morgueRows = (morgueList.data?.morgues ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const cemeteryRows = (morgueList.data?.cemeteries ?? []).map((item) => ({
    id: item.id,
    name: item.address ? `${item.name} — ${item.address}` : item.name,
  }))
  const sourceRows = sources.data ? unwrap(sources.data) : []
  const taskRows = tasks.data ? unwrap(tasks.data) : []
  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow={appeal.number}
        title={personName || "Без имени"}
        text={`${formatDateTime(appeal.created_at)}${appeal.deal ? ` · Сделка ${appeal.deal.number}: ${appeal.deal.stage_label}` : ""}`}
        action={
          <span className="flex flex-wrap items-center gap-2">
            <TestMark on={appeal.is_test} />
            <StatusText label={appeal.status_label} tone={toneFor(status)} />
            {appeal.can_delete ? (
              <Button type="button" variant="danger" size="sm" onClick={() => setDeleteOpen(true)}>
                Удалить
              </Button>
            ) : null}
          </span>
        }
      />
      {appeal.is_repeat ? (
        <p className="rounded-lg bg-amber-soft px-3 py-2 text-sm text-amber">Повторное. Ниже история прошлых заказов по этому номеру.</p>
      ) : null}
      <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <DialogContent>
          <DialogTitle>Удалить обращение?</DialogTitle>
          <DialogDescription>{appeal.number} пропадёт у всех ролей. Запись и история останутся в базе.</DialogDescription>
          <FormError message={deleteError} />
          <Button
            className="mt-3"
            variant="danger"
            disabled={pending}
            onClick={() => {
              setPending(true)
              setDeleteError(null)
              void api(`/api/appeals/${appeal.id}/`, { method: "DELETE" })
                .then(() => {
                  refreshCabinet()
                  navigate("/appeals")
                })
                .catch((reason: unknown) => {
                  setDeleteError(reason instanceof Error ? reason.message : "Обращение не удалено.")
                  setPending(false)
                })
            }}
          >
            Удалить
          </Button>
        </DialogContent>
      </Dialog>
      {canAccept ? (
        <Button
          onClick={() =>
            void api<Appeal>(`/api/appeals/${appeal.id}/accept/`, { method: "POST", body: {} }).then((updated) => {
              onSaved(updated)
              setAgentId(String(updated.agent?.id ?? ""))
            })
          }
        >
          Принять заявку
        </Button>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
        <Card>
          <CardContent className="space-y-4">
            <fieldset disabled={!writable} className="space-y-4 disabled:opacity-80">
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Телефон">
                {appeal.phone_hidden ? (
                  <WillCall appealId={appeal.id} willCallAt={appeal.will_call_at} onDone={onSaved} />
                ) : (
                  <>
                    <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
                    {appeal.phone_withheld ? (
                      <span className="block text-xs text-muted">
                        Агенту номер не виден.
                        {appeal.will_call_at ? ` Позвонит: ${formatDateTime(appeal.will_call_at)}.` : " Кнопку «Позвонит» ещё не нажимали."}
                      </span>
                    ) : null}
                  </>
                )}
              </Field>
              <Field label="Имя">
                <Input value={personName} onChange={(event) => setPersonName(event.target.value)} />
              </Field>
            </div>
            <Field label="Суть запроса">
              <Textarea value={summary} onChange={(event) => setSummary(event.target.value)} />
            </Field>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Канал">
                <ChoiceSelect value={channel} choices={meta?.appeal_channels ?? []} onChange={setChannel} />
              </Field>
              <Field label="Статус">
                <ChoiceSelect value={status} choices={meta?.appeal_statuses ?? []} onChange={setStatus} />
              </Field>
              <Field label="Источник">
                <RefSelect value={sourceId} onChange={setSourceId} items={sourceRows} emptyLabel="Не выбран" />
              </Field>
              <Field label="Название морга">
                <RefSelect value={morgueId} onChange={setMorgueId} items={morgueRows} emptyLabel="Не выбран" />
              </Field>
              <Field label="Место погребения">
                <RefSelect value={burialPlaceId} onChange={setBurialPlaceId} items={cemeteryRows} emptyLabel="Не выбрано" />
              </Field>
              <Field label="Диспетчер">
                <PersonSelect value={dispatcherId} onChange={setDispatcherId} people={dispatchers} emptyLabel="Не назначен" />
              </Field>
              <Field label="Агент">
                {assign ? (
                  <PersonSelect value={agentId} onChange={setAgentId} people={people} emptyLabel="Не назначен" />
                ) : (
                  <p className="text-sm">{appeal.agent?.name || "Не назначен"}</p>
                )}
              </Field>
              {assign ? (
                <Field label="Рекомендатель" hint="Если клиента порекомендовали, выберите человека из базы. Источник станет «Рекомендация».">
                  <RecommenderField value={recommenderId} onChange={setRecommenderId} initialLabel={appeal.recommender?.name || ""} />
                </Field>
              ) : appeal.recommender ? (
                <Field label="Рекомендатель">
                  <p className="text-sm">{appeal.recommender.name}</p>
                </Field>
              ) : null}
              <Field label="Следующий шаг">
                <Input value={nextStep} onChange={(event) => setNextStep(event.target.value)} />
              </Field>
            </div>
            <Field label="Причина отказа, отмены или дубля" hint="Нужна для статусов «Отказ», «Отмена» и «Дубль».">
              <Textarea value={reason} onChange={(event) => setReason(event.target.value)} />
            </Field>
            <Field label="Исходное обращение для дубля">
              <SelectDuplicates value={duplicateOf} onChange={setDuplicateOf} matches={appeal.possible_matches} current={appeal.duplicate_of} />
            </Field>
            </fieldset>
            <FormError message={error} />
            <FormSaved message={saved} />
            <div className="flex flex-wrap gap-2">
              {writable ? (
                <Button disabled={pending} onClick={() => void save()}>
                  {pending ? "Сохраняю…" : "Сохранить"}
                </Button>
              ) : null}
              {canCreateOrder ? (
                <Button variant="outline" onClick={() => setOrderOpen(true)}>
                  Создать заказ
                </Button>
              ) : null}
            </div>
          </CardContent>
        </Card>
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Возможные совпадения</CardTitle>
            </CardHeader>
            <CardContent>
              <MatchList matches={appeal.possible_matches} />
            </CardContent>
          </Card>
          {seeOrders ? <AppealOrderList appealId={appeal.id} onChanged={onOrdersChanged} /> : null}
          {can(me, "calls") || can(me, "reports") ? <AppealCallNote appealId={appeal.id} phone={appeal.phone} personName={appeal.person_name} isTest={appeal.is_test} /> : null}
          {can(me, "tasks_callback") ? (
            <Card>
              <CardHeader>
                <CardTitle>Перезвонить</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <Input value={callbackTitle} onChange={(event) => setCallbackTitle(event.target.value)} />
                <Input type="datetime-local" value={callbackDue} onChange={(event) => setCallbackDue(event.target.value)} />
                <Button
                  variant="outline"
                  onClick={() =>
                    void api("/api/tasks/", {
                      body: {
                        title: callbackTitle,
                        kind: "callback",
                        appeal: appeal.id,
                        assignee_id: appeal.agent?.id ?? null,
                        due_at: fromMoscowInput(callbackDue),
                        is_test: appeal.is_test,
                      },
                    }).then(() => tasks.reload())
                  }
                >
                  Поставить задачу
                </Button>
              </CardContent>
            </Card>
          ) : null}
          <Card>
            <CardHeader>
              <CardTitle>Задачи</CardTitle>
            </CardHeader>
            <CardContent className="pb-0 text-sm text-muted">
              На каждое новое обращение ставится задача «Перезвонить» со сроком 10 минут.
              {appeal.deal ? (
                <>
                  {" "}
                  <Link to={`/deals/${appeal.deal.id}`} className="underline">
                    Открыть сделку
                  </Link>
                </>
              ) : null}
            </CardContent>
            <CardContent className="space-y-2">
              {taskRows.map((task) => (
                <div key={task.id} className="flex items-center justify-between gap-2 text-sm">
                  <span>
                    {task.title}
                    <span className="block text-muted">{task.due_at ? formatDateTime(task.due_at) : "Срок не задан"}</span>
                  </span>
                  {task.status === "open" && (can(me, "appeals_write") || can(me, "tasks_callback") || can(me, "settings")) ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        void api(`/api/tasks/${task.id}/`, { method: "PATCH", body: { status: "done" } }).then(() => tasks.reload())
                      }
                    >
                      Готово
                    </Button>
                  ) : (
                    <StatusText label={task.status_label} tone={toneFor(task.status)} />
                  )}
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
      <CreateOrderDialog appeal={appeal} open={orderOpen} onOpenChange={setOrderOpen} />
    </div>
  )
}

function SelectDuplicates({
  value,
  onChange,
  matches,
  current,
}: {
  value: string
  onChange: (value: string) => void
  matches: Matches
  current: { id: number; number: string } | null
}) {
  const options = [...matches.appeals]
  if (current && !options.some((item) => item.id === current.id)) {
    options.unshift({
      id: current.id,
      number: current.number,
      person_name: "",
      status: "",
      status_label: "",
      created_at: "",
    })
  }
  return (
    <select
      className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm"
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">Не указано</option>
      {options.map((item) => (
        <option key={item.id} value={item.id}>
          {item.number} {item.person_name}
        </option>
      ))}
    </select>
  )
}

type AppealOrder = OrderListItem & {
  access?: Pick<OrderAccess, "delete_order" | "request_change" | "request_cancellation">
}

function AppealOrderList({ appealId, onChanged }: { appealId: number; onChanged: () => void }) {
  const orders = useQuery<Page<AppealOrder>>(withQuery("/api/orders/", { appeal: String(appealId) }))
  const rows = orders.data ? unwrap(orders.data) : []
  const [deleteTarget, setDeleteTarget] = useState<AppealOrder | null>(null)
  const [ask, setAsk] = useState<{ order: AppealOrder; kind: "change" | "cancel" } | null>(null)
  const [text, setText] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function remove(order: AppealOrder) {
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      await api(`/api/orders/${order.id}/`, { method: "DELETE" })
      setDeleteTarget(null)
      setSaved("Заказ удалён и пропал из кабинета.")
      orders.reload()
      onChanged()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не удалён.")
    } finally {
      setPending(false)
    }
  }

  async function sendAsk() {
    if (!ask) return
    const note = text.trim()
    if (!note) return
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      if (ask.kind === "change") {
        await api(`/api/orders/${ask.order.id}/change-request/`, { method: "POST", body: { text: note } })
        setSaved("Запрос на изменение отправлен директору.")
      } else {
        await api(`/api/orders/${ask.order.id}/cancellation-request/`, { method: "POST", body: { reason: note } })
        setSaved("Запрос на аннуляцию отправлен директору.")
      }
      setAsk(null)
      setText("")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Запрос не отправлен.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Заказы</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {orders.loading ? <Loading /> : null}
        {orders.error ? <LoadError message={orders.error} onRetry={() => void orders.reload()} /> : null}
        {!orders.loading && rows.length === 0 ? <p className="text-sm text-muted">Заказ из этого обращения ещё не создан.</p> : null}
        {rows.map((order) => (
          <div key={order.id} className="flex flex-wrap items-center justify-between gap-2">
            <Link to={`/orders/${order.id}`} className="text-sm underline">
              {order.number} · {order.stage_label}
            </Link>
            <span className="flex flex-wrap gap-2">
              {order.access?.delete_order ? (
                <Button size="sm" variant="danger" disabled={pending} onClick={() => setDeleteTarget(order)}>
                  Удалить заказ
                </Button>
              ) : null}
              {!order.access?.delete_order && order.access?.request_change && order.stage !== "cancelled" && order.stage !== "completed" ? (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={pending}
                  onClick={() => {
                    setText("")
                    setAsk({ order, kind: "change" })
                  }}
                >
                  Запросить изменение
                </Button>
              ) : null}
              {!order.access?.delete_order && order.access?.request_cancellation && order.stage !== "cancelled" ? (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={pending}
                  onClick={() => {
                    setText("")
                    setAsk({ order, kind: "cancel" })
                  }}
                >
                  Запросить аннуляцию
                </Button>
              ) : null}
            </span>
          </div>
        ))}
        <FormError message={error} />
        <FormSaved message={saved} />
      </CardContent>
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => { if (!open) setDeleteTarget(null) }}>
        <DialogContent>
          <DialogTitle>Удалить заказ</DialogTitle>
          <DialogDescription>
            {deleteTarget ? `${deleteTarget.number} пропадёт из обращения и из всех разделов. Удаляет только директор.` : ""}
          </DialogDescription>
          <Button className="mt-3" variant="danger" disabled={pending || !deleteTarget} onClick={() => deleteTarget && void remove(deleteTarget)}>
            {pending ? "Удаляю…" : "Удалить"}
          </Button>
        </DialogContent>
      </Dialog>
      <Dialog
        open={ask !== null}
        onOpenChange={(open) => {
          if (!open) {
            setAsk(null)
            setText("")
          }
        }}
      >
        <DialogContent>
          <DialogTitle>{ask?.kind === "cancel" ? "Запросить аннуляцию" : "Запросить изменение"}</DialogTitle>
          <DialogDescription>
            {ask?.kind === "cancel"
              ? "Директор решит, аннулировать заказ или оставить. Сами заказ не удаляете."
              : "Директор увидит, что нужно поправить. Сами заказ не удаляете."}
          </DialogDescription>
          <Textarea className="mt-3" value={text} onChange={(event) => setText(event.target.value)} placeholder={ask?.kind === "cancel" ? "Причина аннуляции" : "Что изменить в заказе"} />
          <Button className="mt-3" variant="outline" disabled={pending || !text.trim()} onClick={() => void sendAsk()}>
            {pending ? "Отправляю…" : "Отправить директору"}
          </Button>
        </DialogContent>
      </Dialog>
    </Card>
  )
}

function MatchList({ matches }: { matches: Matches | null }) {
  const orders = matches?.orders ?? []
  if (!matches || (matches.appeals.length === 0 && matches.contacts.length === 0 && orders.length === 0)) {
    return <p className="text-sm text-muted">Совпадений по телефону нет.</p>
  }
  return (
    <div className="space-y-2 rounded-lg bg-amber-soft px-3 py-3 text-sm">
      <p className="text-amber">{orders.length ? "Повторное. История прошлых заказов по этому номеру." : "Похожие записи. Они не объединяются сами."}</p>
      {orders.map((item) => (
        <Link key={item.id} to={`/orders/${item.id}`} className="block underline">
          {item.number} · {item.stage_label}
        </Link>
      ))}
      {matches.appeals.map((item) => (
        <Link key={item.id} to={`/appeals/${item.id}`} className="block underline">
          {item.number} · {item.person_name || "без имени"} · {item.status_label}
        </Link>
      ))}
      {matches.contacts.map((item) => (
        <Link key={item.id} to={`/contacts/${item.id}`} className="block underline">
          Контакт {item.full_name || item.phone}
        </Link>
      ))}
    </div>
  )
}

function RecommenderField({
  value,
  onChange,
  initialLabel,
}: {
  value: string
  onChange: (id: string) => void
  initialLabel: string
}) {
  const [query, setQuery] = useState(initialLabel)
  const found = useQuery<Page<Contact>>(query.trim().length > 1 ? withQuery("/api/contacts/", { q: query.trim() }) : null)
  const rows = found.data ? unwrap(found.data) : []
  return (
    <div className="space-y-2">
      <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Имя или телефон рекомендателя" />
      {value ? <p className="text-xs text-muted">Выбран контакт {value}</p> : null}
      {rows.slice(0, 5).map((contact) => (
        <button
          key={contact.id}
          type="button"
          className="block text-left text-sm underline"
          onClick={() => {
            onChange(String(contact.id))
            setQuery(contact.full_name || contact.phone)
          }}
        >
          {contact.full_name || "Без имени"} · {contact.phone || "телефон не указан"}
        </button>
      ))}
    </div>
  )
}

function CreateOrderDialog({
  appeal,
  open,
  onOpenChange,
}: {
  appeal: Appeal
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const navigate = useNavigate()
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [open])
  const [mode, setMode] = useState(appeal.possible_matches.contacts.length ? "existing" : "new")
  const [contactId, setContactId] = useState(appeal.possible_matches.contacts[0] ? String(appeal.possible_matches.contacts[0].id) : "")
  const [deceasedName, setDeceasedName] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function createOrder() {
    setError(null)
    setPending(true)
    try {
      const order = await api<{ id: number }>(`/api/appeals/${appeal.id}/create-order/`, {
        body: {
          contact_mode: mode,
          contact_id: mode === "existing" ? Number(contactId) : null,
          deceased_name: deceasedName,
        },
        idempotencyKey,
      })
      onOpenChange(false)
      navigate(`/orders/${order.id}`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не создан.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>Заказ из обращения</DialogTitle>
        <DialogDescription>
          Новый контакт с тем же телефоном создаётся отдельно. ФИО усопшего можно не заполнять.
        </DialogDescription>
        <div className="mt-4 space-y-3">
          <label className="flex gap-2 text-sm">
            <input type="radio" checked={mode === "existing"} onChange={() => setMode("existing")} />
            Привязать существующий контакт
          </label>
          {mode === "existing" ? (
            <select className="flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm" value={contactId} onChange={(event) => setContactId(event.target.value)}>
              <option value="">Выберите контакт</option>
              {appeal.possible_matches.contacts.map((contact) => (
                <option key={contact.id} value={contact.id}>
                  {contact.full_name || "Без имени"} · {contact.phone}
                </option>
              ))}
            </select>
          ) : null}
          <label className="flex gap-2 text-sm">
            <input type="radio" checked={mode === "new"} onChange={() => setMode("new")} />
            Создать новый контакт из имени и телефона обращения
          </label>
          <label className="flex gap-2 text-sm">
            <input type="radio" checked={mode === "none"} onChange={() => setMode("none")} />
            Пока без заказчика
          </label>
          <Field label="ФИО усопшего">
            <Input value={deceasedName} onChange={(event) => setDeceasedName(event.target.value)} placeholder="Можно оставить пустым" />
          </Field>
          <FormError message={error} />
          <Button disabled={pending || (mode === "existing" && !contactId)} onClick={() => void createOrder()}>
            {pending ? "Создаю…" : "Создать заказ"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function AppealCallNote({
  appealId,
  phone,
  personName,
  isTest,
}: {
  appealId: number
  phone: string
  personName: string
  isTest: boolean
}) {
  const me = useMe()
  const board = useQuery<{ journal: CallLog[] }>(can(me, "calls") || can(me, "reports") ? "/api/calls/" : null)
  const [note, setNote] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const rows = (board.data?.journal ?? []).filter((call) => call.appeal?.id === appealId)

  async function submit() {
    setPending(true)
    setError(null)
    setSaved(null)
    try {
      const form = new FormData()
      form.set("direction", "incoming")
      form.set("phone", phone || "не указан")
      form.set("person_name", personName)
      form.set("note", note)
      form.set("appeal_id", String(appealId))
      form.set("is_test", isTest ? "true" : "false")
      if (file) form.set("recording", file)
      await api("/api/calls/", { form })
      setNote("")
      setFile(null)
      setSaved(file ? "Разговор сохранён, запись приложена." : "Разговор сохранён.")
      await board.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Разговор не сохранён.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Разговор</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {rows.length === 0 ? <p className="text-sm text-muted">К этой заявке разговор ещё не приложен.</p> : null}
        {rows.map((call) => (
          <div key={call.id} className="text-sm">
            <p>
              {call.direction_label} · {formatDateTime(call.started_at)}
            </p>
            {call.note ? <p>{call.note}</p> : null}
            {call.download_url ? (
              <button type="button" className="underline" onClick={() => void downloadFile(call.download_url!, `звонок-${call.id}`)}>
                Запись разговора
              </button>
            ) : (
              <p className="text-muted">Запись не приложена</p>
            )}
          </div>
        ))}
        {can(me, "calls") ? (
          <>
            <Field label="Заметка по разговору">
              <Textarea value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>
            <Field label="Запись разговора" hint="Файл с телефона или компьютера. Станция записи не подключена.">
              <Input type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
            </Field>
            <FormSaved message={saved} />
            <FormError message={error} />
            <Button disabled={pending || !phone.trim()} onClick={() => void submit()}>
              {pending ? "Сохраняю…" : "Зафиксировать разговор"}
            </Button>
          </>
        ) : null}
      </CardContent>
    </Card>
  )
}

function WillCall({
  appealId,
  willCallAt,
  onDone,
}: {
  appealId: number
  willCallAt: string | null
  onDone: (appeal: Appeal) => void
}) {
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function press() {
    setError(null)
    setPending(true)
    try {
      onDone(await api<Appeal>(`/api/appeals/${appealId}/will-call/`, { method: "POST", body: {} }))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Отметка не сохранилась.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-sm">Номер скрыт. Диспетчер передал заявку, телефон заказчика агенту не показывается.</p>
      <Button type="button" variant="outline" disabled={pending} onClick={() => void press()}>
        {pending ? "Сохраняю…" : "Позвонит"}
      </Button>
      {willCallAt ? <p className="text-xs text-muted">Отмечено {formatDateTime(willCallAt)}. Звонок из кабинета не уходит: телефония не подключена.</p> : null}
      <FormError message={error} />
    </div>
  )
}
