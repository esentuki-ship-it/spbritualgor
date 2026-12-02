import { useState } from "react"
import { Link, useParams } from "react-router-dom"

import { api, useQuery } from "../api.ts"
import { FormError, LoadError, Loading } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime } from "../format.ts"

type ThreadMessage = {
  id: number
  direction: "in" | "out"
  direction_label: string
  body: string
  created_at: string
}

type Thread = {
  number: string
  token: string
  person_name: string
  messages: ThreadMessage[]
}

export function SiteChatPage() {
  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [body, setBody] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [created, setCreated] = useState<Thread | null>(null)

  async function submit() {
    setPending(true)
    setError(null)
    try {
      const thread = await api<Thread>("/api/feedback/", {
        method: "POST",
        body: { person_name: name, phone, body, reply_by: "message", place: "chat" },
      })
      setCreated(thread)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Сообщение не отправилось.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="bg-pine px-5 py-4 text-cream">
        <p className="text-xs tracking-[0.16em] uppercase text-cream/70">Чат сайта</p>
        <h1 className="mt-1 font-serif text-3xl">Напишите службе</h1>
      </header>
      <main className="mx-auto max-w-xl space-y-4 px-4 py-6">
        <p className="text-sm text-muted">
          Сообщение попадает диспетчеру в кабинет. Ответ появится в этом чате. Telegram и MAX подключаются отдельно, сюда они не пишут.
        </p>
        {created ? (
          <section className="space-y-3 rounded-2xl bg-card px-4 py-4">
            <p className="font-serif text-2xl">Чат {created.number} открыт</p>
            <p className="text-sm">Сохраните страницу переписки: ответ диспетчера появится там.</p>
            <Link to={`/chat/${created.token}`} className="text-sm underline">
              Открыть чат
            </Link>
          </section>
        ) : (
          <form
            className="space-y-3 rounded-2xl bg-card px-4 py-4"
            onSubmit={(event) => {
              event.preventDefault()
              void submit()
            }}
          >
            <label className="block space-y-1 text-sm">
              Как к вам обращаться
              <Input value={name} onChange={(event) => setName(event.target.value)} />
            </label>
            <label className="block space-y-1 text-sm">
              Телефон
              <Input value={phone} onChange={(event) => setPhone(event.target.value)} inputMode="tel" />
            </label>
            <label className="block space-y-1 text-sm">
              Сообщение
              <Textarea value={body} onChange={(event) => setBody(event.target.value)} />
            </label>
            <FormError message={error} />
            <Button type="submit" disabled={pending}>
              {pending ? "Отправляю…" : "Написать"}
            </Button>
          </form>
        )}
        <Link to="/feedback" className="block text-sm text-muted underline">
          Если нужен звонок, оставьте форму обратной связи
        </Link>
      </main>
    </div>
  )
}

export function SiteChatThreadPage() {
  const { token } = useParams()
  const thread = useQuery<Thread>(token ? `/api/feedback/${token}/` : null)
  const [text, setText] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function send() {
    if (!token || !text.trim()) return
    setPending(true)
    setError(null)
    try {
      const next = await api<Thread>(`/api/feedback/${token}/`, { method: "POST", body: { text } })
      thread.setData(next)
      setText("")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Сообщение не отправилось.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="bg-pine px-5 py-4 text-cream">
        <p className="text-xs tracking-[0.16em] uppercase text-cream/70">Чат сайта</p>
        <h1 className="mt-1 font-serif text-3xl">{thread.data?.number || "Переписка"}</h1>
      </header>
      <main className="mx-auto max-w-xl space-y-4 px-4 py-6">
        {thread.loading ? <Loading /> : null}
        {thread.error || (!thread.loading && !thread.data) ? (
          <LoadError message={thread.error || "Чат не найден."} onRetry={() => void thread.reload()} />
        ) : null}
        {thread.data ? (
          <>
            <p className="text-sm text-muted">{thread.data.person_name}. Ответ службы появляется здесь.</p>
            <div className="space-y-2">
              {thread.data.messages.map((item) => (
                <article key={item.id} className={`rounded-2xl px-4 py-3 text-sm ${item.direction === "out" ? "bg-pine-soft" : "bg-card"}`}>
                  <p className="text-xs text-muted">
                    {item.direction_label} · {formatDateTime(item.created_at)}
                  </p>
                  <p className="mt-1 whitespace-pre-wrap">{item.body}</p>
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
              <Textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Сообщение" />
              <FormError message={error} />
              <Button type="submit" disabled={pending || !text.trim()}>
                {pending ? "Отправляю…" : "Отправить"}
              </Button>
            </form>
          </>
        ) : null}
      </main>
    </div>
  )
}
