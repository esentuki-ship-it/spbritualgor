import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"

import { api, setToken } from "../api.ts"
import { FormError } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Input } from "../components/ui/input.tsx"
import { Label } from "../components/ui/label.tsx"

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function enter(path: string, body: unknown) {
    setError(null)
    setPending(true)
    try {
      const result = await api<{ token: string }>(path, { method: "POST", body })
      setToken(result.token)
      navigate("/", { replace: true })
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Вход не выполнен.")
    } finally {
      setPending(false)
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
          <FormError message={error} />
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault()
              void enter("/api/auth/login/", { username, password })
            }}
          >
            <Label className="block space-y-1.5">
              Имя пользователя
              <Input
                value={username}
                onChange={(event) => setUsername(event.target.value)}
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
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
              />
            </Label>
            <Button type="submit" variant="outline" className="w-full" disabled={pending}>
              Войти
            </Button>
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
