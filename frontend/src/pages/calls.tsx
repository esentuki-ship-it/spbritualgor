import { useMemo, useState } from "react"
import { Link } from "react-router-dom"

import { api, downloadFile, useQuery, withQuery } from "../api.ts"
import { Empty, Field, FormError, LoadError, Loading, PageHeader, Select, TestMark } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime } from "../format.ts"
import { can, useMe, useMeta } from "../shell.tsx"
import type { CallLog, CatalogItem, Page } from "../types.ts"

type CallbackRequest = {
  id: number
  number: string
  person_name: string
  phone: string
  summary: string
  created_at: string
  status_label: string
}

type CallsBoard = {
  telephony_connected: boolean
  queue: unknown[]
  callback_requests: CallbackRequest[]
  journal: CallLog[]
}

const filters = [
  { value: "", label: "Все" },
  { value: "incoming", label: "Входящие" },
  { value: "outgoing", label: "Исходящие" },
  { value: "missed", label: "Пропущенные" },
]

export function CallsPage() {
  const meta = useMeta()
  const me = useMe()
  const [direction, setDirection] = useState("")
  const board = useQuery<CallsBoard>(withQuery("/api/calls/", { direction }), 20000)
  const [open, setOpen] = useState(false)
  if (board.loading) return <Loading />
  if (board.error || !board.data) return <LoadError message={board.error || "Журнал звонков не открылся."} onRetry={() => void board.reload()} />
  const journal = board.data.journal
  return (
    <div className="space-y-4">
      <PageHeader
        title="Звонки"
        text="Журнал входящих, исходящих и пропущенных. Запись — файл, который сотрудник прикладывает сам. АТС не подключена, входящий звонок сам не всплывает. Заявка «Перезвоните» с формы попадает в список ниже и ставит задачу перезвонить в течение 10 минут."
        action={
          can(me, "calls") ? <Button onClick={() => setOpen((value) => !value)}>Записать звонок</Button> : null
        }
      />
      {open ? (
        <CallForm
          directions={meta?.call_directions ?? []}
          onCreated={() => {
            setOpen(false)
            void board.reload()
          }}
        />
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>Очередь</CardTitle>
        </CardHeader>
        <CardContent>
          <Empty title="Очередь пуста" text="Телефония не подключена. Входящий звонок не всплывает и не переводится из кабинета." />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Просят перезвонить</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {(board.data.callback_requests ?? []).length === 0 ? (
            <p className="text-sm text-muted">С формы пока никто не просил звонок.</p>
          ) : null}
          {(board.data.callback_requests ?? []).map((item) => (
            <article key={item.id} className="rounded-lg border border-line px-3 py-2 text-sm">
              <p>
                {item.person_name || "Имя не указано"} · {item.phone}
              </p>
              <p className="text-muted">
                {item.number} · {item.status_label} · {formatDateTime(item.created_at)}
              </p>
              {item.summary ? <p className="mt-1">{item.summary}</p> : null}
              <Link to={`/appeals/${item.id}`} className="mt-1 inline-block underline">
                Открыть обращение
              </Link>
            </article>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Журнал</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {filters.map((item) => (
              <Button key={item.value || "all"} size="sm" variant={direction === item.value ? "default" : "outline"} onClick={() => setDirection(item.value)}>
                {item.label}
              </Button>
            ))}
          </div>
          {journal.length === 0 ? <p className="text-sm text-muted">Звонков в журнале пока нет.</p> : null}
          {journal.map((call) => (
            <article key={call.id} className="rounded-lg border border-line px-3 py-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p>
                  {call.direction_label} · {call.person_name || "Имя не указано"} <TestMark on={call.is_test} />
                </p>
                <span className="text-sm text-muted">{formatDateTime(call.started_at)}</span>
              </div>
              <p className="text-sm text-muted">
                {call.phone} · {call.source?.name || "источник не указан"}
                {call.duration_seconds ? ` · ${call.duration_seconds} с` : ""}
              </p>
              {call.note ? <p className="text-sm">{call.note}</p> : null}
              <div className="mt-1 flex flex-wrap gap-3 text-sm">
                {call.appeal ? (
                  <Link to={`/appeals/${call.appeal.id}`} className="underline">
                    Обращение {call.appeal.number}
                  </Link>
                ) : (
                  <span className="text-muted">Обращение не создано</span>
                )}
                {call.download_url ? (
                  <button type="button" className="underline" onClick={() => void downloadFile(call.download_url!, `звонок-${call.id}`)}>
                    Запись разговора
                  </button>
                ) : (
                  <span className="text-muted">Запись не приложена</span>
                )}
              </div>
            </article>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}

function CallForm({
  directions,
  onCreated,
}: {
  directions: Array<{ value: string; label: string }>
  onCreated: () => void
}) {
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const sourceRows = sources.data ? unwrapSources(sources.data) : []
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const [direction, setDirection] = useState(directions[0]?.value ?? "incoming")
  const [phone, setPhone] = useState("")
  const [personName, setPersonName] = useState("")
  const [sourceId, setSourceId] = useState("")
  const [note, setNote] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [isTest, setIsTest] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const form = new FormData()
      form.set("direction", direction)
      form.set("phone", phone)
      form.set("person_name", personName)
      form.set("note", note)
      form.set("is_test", isTest ? "true" : "false")
      if (sourceId) form.set("source_id", sourceId)
      if (file) form.set("recording", file)
      await api("/api/calls/", { form, idempotencyKey })
      onCreated()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Звонок не записан.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card>
      <CardContent className="grid gap-3 md:grid-cols-2">
        <Field label="Направление">
          <Select value={direction} onChange={(event) => setDirection(event.target.value)}>
            {directions.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Телефон">
          <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
        </Field>
        <Field label="Имя">
          <Input value={personName} onChange={(event) => setPersonName(event.target.value)} />
        </Field>
        <Field label="Источник">
          <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
            <option value="">Не указан</option>
            {sourceRows.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Заметка">
          <Textarea value={note} onChange={(event) => setNote(event.target.value)} />
        </Field>
        <Field label="Запись разговора" hint="Файл с компьютера. Станция записи не подключена.">
          <Input type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        </Field>
        <label className="flex items-center gap-2 text-sm md:col-span-2">
          <input type="checkbox" checked={isTest} onChange={(event) => setIsTest(event.target.checked)} />
          Пометить как ТЕСТ
        </label>
        {direction === "missed" ? (
          <p className="text-sm text-muted md:col-span-2">Пропущенный звонок создаст обращение и задачу перезвонить в течение 10 минут.</p>
        ) : null}
        <div className="space-y-3 md:col-span-2">
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void submit()}>
            {pending ? "Сохраняю…" : "Сохранить звонок"}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function unwrapSources(data: Page<CatalogItem> | CatalogItem[]) {
  return Array.isArray(data) ? data : data.results
}
