import { useEffect, useRef, useState } from "react"
import { Link, useNavigate } from "react-router-dom"

import { api, ApiError, getToken, setToken } from "../api.ts"
import { discardQueuedLogins } from "../offline.ts"
import { Button } from "../components/ui/button.tsx"
import { Input } from "../components/ui/input.tsx"
import { Label } from "../components/ui/label.tsx"

const LOGIN_TIMEOUT_MS = 15_000

export function LoginPage() {
  const navigate = useNavigate()
  const active = useRef<AbortController | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [connectionIssue, setConnectionIssue] = useState(false)

  useEffect(() => {
    void discardQueuedLogins().catch(() => undefined)
    return () => {
      active.current?.abort()
      active.current = null
    }
  }, [])

  async function enter(form: HTMLFormElement, sendForm = false) {
    if (active.current) return
    // Read the submitted fields directly, including values supplied by Safari AutoFill.
    const fields = new FormData(form)
    let responseStatus: number | undefined
    const controller = new AbortController()
    active.current = controller
    setError(null)
    setConnectionIssue(false)
    setPending(true)
    const timer = window.setTimeout(() => {
      if (active.current !== controller) return
      active.current = null
      controller.abort()
      setPending(false)
      setConnectionIssue(true)
      setError(responseStatus === undefined
        ? "За 15 секунд браузер не получил начало ответа на вход."
        : `Сервер начал отвечать (HTTP ${responseStatus}), но за 15 секунд ответ загрузился не полностью.`)
    }, LOGIN_TIMEOUT_MS)
    try {
      const result = await api<{ token: string }>("/api/auth/login/", {
        method: "POST",
        ...(sendForm
          ? { form: fields }
          : { body: { username: fields.get("username"), password: fields.get("password") } }),
        queueOffline: false,
        signal: controller.signal,
        onResponseStatus: (status) => { responseStatus = status },
      })
      if (active.current !== controller) return
      if (typeof result?.token !== "string" || !result.token) {
        setError("Сервер не подтвердил вход. Повторите попытку.")
        return
      }
      setToken(result.token)
      if (getToken() !== result.token) {
        setError("Браузер не смог сохранить сеанс. Разрешите сайту сохранять данные и повторите вход.")
        return
      }
      navigate("/", { replace: true })
    } catch (reason) {
      if (active.current !== controller) return
      if (reason instanceof TypeError) setConnectionIssue(true)
      setError(
        reason instanceof ApiError && (reason.status === 0 || reason.status === 400 || reason.status === 401)
          ? reason.message
          : "Не удалось получить ответ от сервера. Повторите вход.",
      )
    } finally {
      window.clearTimeout(timer)
      if (active.current === controller) {
        active.current = null
        setPending(false)
      }
    }
  }

  return (
    <div className="grid min-h-screen md:grid-cols-2">
      <section className="flex flex-col justify-center bg-pine px-6 pt-[max(2rem,env(safe-area-inset-top))] pb-8 text-cream md:px-12">
        <img src="/brand-mark.png" alt="" width={72} height={72} className="mb-4 h-[4.5rem] w-[4.5rem] rounded-lg bg-white object-contain" />
        <h1 className="max-w-md font-serif text-5xl leading-tight">Кабинет ритуальной службы</h1>
      </section>
      <section className="flex items-center px-6 py-10 md:px-12">
        <div className="w-full max-w-sm space-y-5">
          <h2 className="font-serif text-3xl">Вход</h2>
          {error && (
            <div role="alert" className="rounded-lg border border-clay/30 bg-clay-soft px-3 py-2 text-sm text-clay">
              {error}
              {connectionIssue && (
                <a className="mt-2 block underline" href="/connection.html?step" target="_blank" rel="noopener noreferrer">
                  Проверить соединение без пароля
                </a>
              )}
            </div>
          )}
          <form
            method="post"
            className="space-y-3"
            aria-busy={pending}
            onSubmit={(event) => {
              event.preventDefault()
              void enter(event.currentTarget)
            }}
          >
            <Label className="block space-y-1.5">
              Имя пользователя
              <Input
                name="username"
                required
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
              />
            </Label>
            <Label className="block space-y-1.5">
              Пароль
              <Input
                type="password"
                name="password"
                required
                autoComplete="current-password"
              />
            </Label>
            <Button type="submit" variant="outline" className="w-full" disabled={pending}>
              {pending ? "Входим…" : "Войти"}
            </Button>
            {connectionIssue && (
              <Button
                type="button"
                className="w-full"
                onClick={(event) => {
                  const form = event.currentTarget.form
                  if (form?.reportValidity()) void enter(form, true)
                }}
              >
                Повторить вход через форму
              </Button>
            )}
          </form>
          <div className="flex gap-4 text-sm text-muted">
            <Link to="/chat" className="underline">
              Чат сайта
            </Link>
            <Link to="/feedback" className="underline">
              Форма обратной связи
            </Link>
          </div>
        </div>
      </section>
    </div>
  )
}
