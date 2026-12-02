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
  reply_by: "call" | "message"
  reply_label: string
  status_label: string
  messages: ThreadMessage[]
}

export function FeedbackPage() {
  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [body, setBody] = useState("")
  const [replyBy, setReplyBy] = useState<"call" | "message">("call")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [created, setCreated] = useState<Thread | null>(null)

  async function submit() {
    setPending(true)
    setError(null)
    try {
      const thread = await api<Thread>("/api/feedback/", {
        method: "POST",
        body: { person_name: name, phone, body, reply_by: replyBy },
      })
      setCreated(thread)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Форма не отправилась.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="bg-pine px-5 py-4 text-cream">
        <p className="text-xs tracking-[0.16em] uppercase text-cream/70">Ритуальная служба</p>
        <h1 className="mt-1 font-serif text-3xl">Обратная связь</h1>
      </header>
      <main className="mx-auto max-w-xl space-y-4 px-4 py-6">
        <p className="text-sm text-muted">
          Напишите, что нужно, и оставьте телефон. Диспетчер перезвонит или ответит в переписке. На номер SMS не приходит.
        </p>
        {created ? (
          <section className="space-y-3 rounded-2xl bg-card px-4 py-4 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
            <p className="font-serif text-2xl">Обращение {created.number} принято</p>
            <p className="text-sm">
              {created.reply_by === "call"
                ? "Диспетчер перезвонит по указанному телефону. Дописать можно в переписке."
                : "Ответ службы появится в переписке. Сохраните ссылку, чтобы его прочитать."}
            </p>
            <Link to={`/feedback/${created.token}`} className="inline-block text-sm underline">
              Открыть переписку
            </Link>
          </section>
        ) : (
          <form
            className="space-y-3 rounded-2xl bg-card px-4 py-4 shadow-[0_1px_4px_rgba(0,0,0,0.05)]"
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
              Что нужно
              <Textarea value={body} onChange={(event) => setBody(event.target.value)} />
            </label>
            <fieldset className="space-y-2">
              <legend className="text-sm">Как ответить</legend>
              {(
                [
                  ["call", "Перезвоните"],
                  ["message", "Напишите в сообщения"],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="flex items-center gap-2 text-sm">
                  <input type="radio" name="reply" checked={replyBy === value} onChange={() => setReplyBy(value)} />
                  {label}
                </label>
              ))}
            </fieldset>
            <FormError message={error} />
            <Button type="submit" disabled={pending}>
              {pending ? "Отправляю…" : "Отправить"}
            </Button>
          </form>
        )}
        <Link to="/login" className="block text-sm text-muted underline">
          Вход для сотрудников
        </Link>
      </main>
    </div>
  )
}

export function FeedbackThreadPage() {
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
        <p className="text-xs tracking-[0.16em] uppercase text-cream/70">Переписка</p>
        <h1 className="mt-1 font-serif text-3xl">{thread.data?.number || "Сообщения"}</h1>
      </header>
      <main className="mx-auto max-w-xl space-y-4 px-4 py-6">
        {thread.loading ? <Loading /> : null}
        {thread.error || (!thread.loading && !thread.data) ? (
          <LoadError message={thread.error || "Переписка не найдена."} onRetry={() => void thread.reload()} />
        ) : null}
        {thread.data ? (
          <>
            <p className="text-sm text-muted">
              {thread.data.person_name}. {thread.data.reply_label}. {thread.data.status_label}. Ответ службы появляется здесь, на телефон SMS не приходит.
            </p>
            <div className="space-y-2">
              {thread.data.messages.map((item) => (
                <article
                  key={item.id}
                  className={`rounded-2xl px-4 py-3 text-sm ${item.direction === "out" ? "bg-pine-soft" : "bg-card"}`}
                >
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
              <Textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Дописать сообщение" />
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
