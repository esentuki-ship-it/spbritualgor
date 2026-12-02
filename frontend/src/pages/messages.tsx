import { useState } from "react"
import { Link } from "react-router-dom"

import { api, useQuery } from "../api.ts"
import { FormError, LoadError, Loading, PageHeader } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime } from "../format.ts"

type ChannelState = { id: string; label: string; connected: boolean; detail: string }

type ThreadRow = {
  appeal_id: number
  number: string
  person_name: string
  phone: string
  messenger: string
  messenger_label: string
  reply_by: "call" | "message"
  status_label: string
  last_body: string
  last_at: string
  waiting: boolean
}

type ThreadMessage = {
  id: number
  direction: "in" | "out"
  direction_label: string
  body: string
  created_at: string
  delivered?: boolean
  delivery_note?: string
}

type Thread = {
  number: string
  person_name: string
  messenger_label: string
  reply_by: "call" | "message"
  reply_label: string
  messages: ThreadMessage[]
}

const filters = [
  ["", "Все"],
  ["site", "Чат сайта"],
  ["max", "MAX"],
  ["telegram", "Telegram"],
] as const

export function MessagesPage() {
  const [filter, setFilter] = useState("")
  const board = useQuery<{ channels: ChannelState[]; threads: ThreadRow[] }>(
    `/api/messages/${filter ? `?messenger=${filter}` : ""}`,
    15000,
  )
  const [selected, setSelected] = useState<number | null>(null)
  const rows = board.data?.threads ?? []
  const current = selected ?? rows[0]?.appeal_id ?? null
  const thread = useQuery<Thread>(current ? `/api/appeals/${current}/messages/` : null)
  const [text, setText] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  async function send() {
    if (!current || !text.trim()) return
    setPending(true)
    setError(null)
    try {
      const next = await api<Thread>(`/api/appeals/${current}/messages/`, { method: "POST", body: { text } })
      thread.setData(next)
      setText("")
      await board.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ответ не сохранился.")
    } finally {
      setPending(false)
    }
  }

  if (board.loading) return <Loading />
  if (board.error || !board.data) {
    return <LoadError message={board.error || "Сообщения не открылись."} onRetry={() => void board.reload()} />
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Сообщения"
        text="Чат сайта, MAX и Telegram в одном списке. Чат сайта отвечает по ссылке. MAX и Telegram уходят клиенту, когда подключён бот."
        action={
          <Link to="/chat" className="text-sm underline">
            Открыть чат сайта
          </Link>
        }
      />
      <div className="grid gap-2 md:grid-cols-3">
        {(board.data.channels ?? []).map((item) => (
          <p key={item.id} className="rounded-xl border border-line bg-card px-3 py-2 text-sm">
            <span className="font-medium">{item.label}</span>
            <span className={item.connected ? " text-pine" : " text-muted"}>
              {" "}
              · {item.id === "site" ? "открыт" : item.connected ? "бот подключён" : "бот не подключён"}
            </span>
            <span className="mt-1 block text-muted">{item.detail}</span>
          </p>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {filters.map(([value, label]) => (
          <Button key={value || "all"} size="sm" variant={filter === value ? "default" : "outline"} onClick={() => { setFilter(value); setSelected(null) }}>
            {label}
          </Button>
        ))}
      </div>
      {rows.length === 0 ? <p className="text-sm text-muted">В этом канале сообщений пока нет.</p> : null}
      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <div className="space-y-2">
          {rows.map((item) => (
            <button
              key={item.appeal_id}
              type="button"
              onClick={() => setSelected(item.appeal_id)}
              className={`block w-full rounded-xl border px-3 py-2 text-left text-sm ${
                current === item.appeal_id ? "border-pine bg-pine-soft" : "border-line bg-card"
              }`}
            >
              <span className="flex items-center justify-between gap-2">
                <span>{item.number}</span>
                {item.waiting ? <span className="text-xs text-clay">ждёт ответа</span> : null}
              </span>
              <span className="mt-1 block text-muted">
                {item.messenger_label} · {item.person_name || "Без имени"}
                {item.phone ? ` · ${item.phone}` : ""}
              </span>
              <span className="mt-1 block line-clamp-2">{item.last_body}</span>
            </button>
          ))}
        </div>
        {current ? (
          <section className="space-y-3 rounded-2xl border border-line bg-card px-4 py-3">
            {thread.loading ? <Loading /> : null}
            {thread.error ? <LoadError message={thread.error} onRetry={() => void thread.reload()} /> : null}
            {thread.data ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-serif text-2xl">
                    {thread.data.person_name} · {thread.data.number}
                  </h2>
                  <Link to={`/appeals/${current}`} className="text-sm underline">
                    Карточка обращения
                  </Link>
                </div>
                <p className="text-sm text-muted">
                  {thread.data.messenger_label}. {thread.data.reply_label}
                </p>
                <div className="space-y-2">
                  {thread.data.messages.map((item) => (
                    <article key={item.id} className={`rounded-xl px-3 py-2 text-sm ${item.direction === "out" ? "bg-pine-soft" : "bg-cream"}`}>
                      <p className="text-xs text-muted">
                        {item.direction_label} · {formatDateTime(item.created_at)}
                      </p>
                      <p className="mt-1 whitespace-pre-wrap">{item.body}</p>
                      {item.delivery_note ? <p className="mt-1 text-xs text-clay">{item.delivery_note}</p> : null}
                    </article>
                  ))}
                </div>
                <form
                  className="space-y-2"
                  onSubmit={(event) => {
                    event.preventDefault()
                    void send()
                  }}
                >
                  <Textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Ответ клиенту" />
                  <FormError message={error} />
                  <Button type="submit" disabled={pending || !text.trim()}>
                    {pending ? "Сохраняю…" : "Ответить"}
                  </Button>
                </form>
              </>
            ) : null}
          </section>
        ) : null}
      </div>
    </div>
  )
}
