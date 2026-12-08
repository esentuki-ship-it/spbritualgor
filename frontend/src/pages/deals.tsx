import { useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"

import { api, unwrap, useQuery, withQuery } from "../api.ts"
import {
  Empty,
  Field,
  FormError,
  FormSaved,
  LoadError,
  Loading,
  PageHeader,
  Select,
  TestMark,
} from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { agentOnly, can, hasDirectorAccess, useMe, useMeta } from "../shell.tsx"
import type { CatalogItem, Deal, Funnel, Page, StaffMember } from "../types.ts"

export function DealsPage() {
  const navigate = useNavigate()
  const meta = useMeta()
  const me = useMe()
  const funnels = useQuery<Page<Funnel>>("/api/funnels/")
  const rows = funnels.data ? unwrap(funnels.data) : []
  const [picked, setPicked] = useState("")
  const [open, setOpen] = useState(false)
  const [funnelOpen, setFunnelOpen] = useState(false)
  const selected = picked || String(rows.find((item) => item.is_default)?.id ?? rows[0]?.id ?? "")
  const currentFunnel = rows.find((item) => String(item.id) === selected) ?? null
  const deals = useQuery<Page<Deal>>(selected ? withQuery("/api/deals/", { funnel: selected }) : null)
  const dealRows = deals.data ? unwrap(deals.data) : []
  const stages = meta?.deal_stages ?? []
  const dispatcherOnly = Boolean(
    me?.roles.includes("dispatcher") && !hasDirectorAccess(me) && !me.roles.includes("admin_logistician"),
  )
  if (dispatcherOnly) {
    return <Empty title="Раздел закрыт" text="У диспетчера нет вкладки «Сделки»." />
  }

  return (
    <div>
      <PageHeader
        title={agentOnly(me) ? "Свои сделки" : "Сделки"}
        text={
          agentOnly(me)
            ? "В колонке только ваши сделки. Этап сделки не меняет этап заказа."
            : "Воронка продажи: Новая, контакт установлен, передано агенту, в работе, оплата, закрыта с успехом или провалом. Этап сделки не меняет этап заказа."
        }
        action={
          can(me, "appeals_write") ? (
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => setFunnelOpen((value) => !value)}>
                Воронка сайта
              </Button>
              <Button onClick={() => setOpen((value) => !value)}>Новая сделка</Button>
            </div>
          ) : null
        }
      />
      {funnelOpen ? <FunnelForm onCreated={() => void funnels.reload()} /> : null}
      {open ? <DealForm funnelId={selected} onCreated={(id) => navigate(`/deals/${id}`)} /> : null}
      <div className="my-4 max-w-md">
        <Field label="Воронка">
          <Select value={selected} onChange={(event) => setPicked(event.target.value)}>
            {rows.map((funnel) => (
              <option key={funnel.id} value={funnel.id}>
                {funnel.name}
                {funnel.source ? ` · ${funnel.source.name}` : " · общая"}
              </option>
            ))}
          </Select>
        </Field>
        {currentFunnel ? (
          <p className="mt-2 text-sm text-muted">
            Открыта воронка «{currentFunnel.name}»
            {currentFunnel.source ? ` · ${currentFunnel.source.name}` : " · общая, для источников без своей воронки"}
          </p>
        ) : null}
      </div>
      {funnels.loading || deals.loading ? <Loading /> : null}
      {funnels.error ? <LoadError message={funnels.error} onRetry={() => void funnels.reload()} /> : null}
      {deals.error ? <LoadError message={deals.error} onRetry={() => void deals.reload()} /> : null}
      {!funnels.loading && rows.length === 0 ? <Empty title="Воронок нет" text="Общая воронка появится после обновления базы." /> : null}
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-6">
        {stages.map((stage) => {
          const cards = dealRows.filter((deal) => deal.stage === stage.value)
          return (
            <section key={stage.value} className="min-w-0 rounded-xl border border-line bg-white/70">
              <header className="flex items-start justify-between gap-1 px-2 py-2">
                <h2 className="text-xs font-medium leading-tight">{stage.label}</h2>
                <span className="text-xs text-muted">{cards.length}</span>
              </header>
              <div className="max-h-[calc(100vh-16rem)] space-y-2 overflow-y-auto px-2 pb-3">
                {cards.length === 0 ? <p className="px-1 text-xs text-muted">Пусто</p> : null}
                {cards.map((deal) => (
                  <Link key={deal.id} to={`/deals/${deal.id}`} className="block rounded-lg border border-line bg-white px-3 py-2">
                    <p className="text-sm">
                      {deal.number} <TestMark on={deal.is_test} />
                    </p>
                    <p className="text-sm">{deal.title || deal.contact?.name || "Без названия"}</p>
                    <p className="text-xs text-muted">
                      {deal.agent?.name || "агент не назначен"}
                      {deal.outcome_label ? ` · ${deal.outcome_label}` : ""}
                    </p>
                  </Link>
                ))}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}

function FunnelForm({ onCreated }: { onCreated: () => void }) {
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const sourceRows = sources.data ? unwrap(sources.data) : []
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const [name, setName] = useState("")
  const [sourceId, setSourceId] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    setError(null)
    setPending(true)
    try {
      await api("/api/funnels/", {
        body: {
          name: name || sourceRows.find((item) => String(item.id) === sourceId)?.name || "Воронка сайта",
          source_id: sourceId ? Number(sourceId) : null,
          is_default: false,
          is_test: true,
        },
        idempotencyKey,
      })
      onCreated()
      setName("")
      setSourceId("")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Воронка не создана.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card className="mb-4">
      <CardContent className="grid gap-3 md:grid-cols-2">
        <Field label="Сайт" hint="Отдельная воронка нужна только если этот источник ведут отдельно.">
          <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
            <option value="">Выберите сайт</option>
            {sourceRows.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Название">
          <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Как в списке воронок" />
        </Field>
        <div className="md:col-span-2 space-y-3">
          <FormError message={error} />
          <Button disabled={pending || !sourceId} onClick={() => void submit()}>
            {pending ? "Сохраняю…" : "Создать воронку сайта"}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function DealForm({ funnelId, onCreated }: { funnelId: string; onCreated: (id: number) => void }) {
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const [title, setTitle] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const created = await api<Deal>("/api/deals/", {
        body: { title, funnel_id: funnelId ? Number(funnelId) : null, stage: "new", is_test: true },
        idempotencyKey,
      })
      onCreated(created.id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Сделка не создана.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card className="mb-4">
      <CardContent className="space-y-3">
        <Field label="Название">
          <Input value={title} onChange={(event) => setTitle(event.target.value)} />
        </Field>
        <FormError message={error} />
        <Button disabled={pending} onClick={() => void submit()}>
          {pending ? "Сохраняю…" : "Создать сделку"}
        </Button>
      </CardContent>
    </Card>
  )
}

export function DealPage() {
  const { id } = useParams()
  const deal = useQuery<Deal>(id ? `/api/deals/${id}/` : null)
  if (deal.loading) return <Loading />
  if (deal.error || !deal.data) return <LoadError message={deal.error || "Сделка не найдена."} onRetry={() => void deal.reload()} />
  return <DealEditor key={`${deal.data.id}-${deal.data.stage}-${deal.data.outcome}`} deal={deal.data} onSaved={deal.setData} />
}

function DealEditor({ deal, onSaved }: { deal: Deal; onSaved: (deal: Deal) => void }) {
  const meta = useMeta()
  const me = useMe()
  const staff = useQuery<StaffMember[]>(can(me, "appeals_write") ? "/api/staff/" : null)
  const [stage, setStage] = useState(deal.stage)
  const [outcome, setOutcome] = useState(deal.outcome)
  const [agentId, setAgentId] = useState(deal.agent ? String(deal.agent.id) : "")
  const [title, setTitle] = useState(deal.title)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const agents = (staff.data ?? []).filter((person) => person.roles.includes("agent") || String(person.id) === agentId)

  async function save(nextStage = stage, nextOutcome = outcome) {
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      const updated = await api<Deal>(`/api/deals/${deal.id}/`, {
        method: "PATCH",
        body: {
          title,
          stage: nextStage,
          outcome: nextStage === "closed" ? nextOutcome : "",
          agent_id: agentId ? Number(agentId) : null,
        },
      })
      setStage(updated.stage)
      setOutcome(updated.outcome)
      onSaved(updated)
      setSaved("Сделка сохранена.")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Сделка не сохранена.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <PageHeader
        eyebrow={deal.number}
        title={title || "Сделка"}
        text={`${deal.funnel.name}. Этап заказа эта карточка не переключает.`}
        action={<TestMark on={deal.is_test} />}
      />
      <Card>
        <CardHeader>
          <CardTitle>{deal.stage_label}{deal.outcome_label ? ` · ${deal.outcome_label}` : ""}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="Название">
            <Input value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
          <Field label="Этап">
            <Select value={stage} onChange={(event) => setStage(event.target.value)}>
              {(meta?.deal_stages ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </Select>
          </Field>
          {stage === "closed" ? (
            <Field label="Исход">
              <Select value={outcome} onChange={(event) => setOutcome(event.target.value)}>
                <option value="">Выберите</option>
                {(meta?.deal_outcomes ?? []).map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
          <Field label="Агент" hint="На этапе «Передано агенту» агент обязателен.">
            <Select value={agentId} onChange={(event) => setAgentId(event.target.value)}>
              <option value="">Не назначен</option>
              {agents.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
            </Select>
          </Field>
          <p className="text-sm text-muted">
            {deal.contact ? `Клиент: ${deal.contact.name}. ` : ""}
            {deal.company ? `Компания: ${deal.company.name}. ` : ""}
            {deal.source ? `Источник: ${deal.source.name}.` : "Источник не указан."}
          </p>
          {deal.appeal ? (
            <Link to={`/appeals/${deal.appeal.id}`} className="block text-sm underline">
              Обращение {deal.appeal.number}
            </Link>
          ) : (
            <p className="text-sm text-muted">Обращение не привязано.</p>
          )}
          <FormError message={error} />
          <FormSaved message={saved} />
          <Button disabled={pending || !can(me, "appeals_write")} onClick={() => void save()}>
            {pending ? "Сохраняю…" : "Сохранить этап"}
          </Button>
        </CardContent>
      </Card>
    </div>
  )
}
