import { useMemo, useState } from "react"

import { api, useQuery } from "../api.ts"
import { Empty, Field, FormError, LoadError, Loading, PageHeader, TestMark } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { can, useMe } from "../shell.tsx"
import type { Appeal } from "../types.ts"

type AgentLoad = {
  id: number
  name: string
  region: string
  specialization: string
  open_orders: number
  open_appeals: number
}

type Board = {
  queue: Appeal[]
  agents: AgentLoad[]
}

export function DistributionPage() {
  const me = useMe()
  const board = useQuery<Board>("/api/distribution/")
  const mayAssign = can(me, "assign_agent")
  const [selected, setSelected] = useState<number | null>(null)
  const [region, setRegion] = useState("")
  const [specialization, setSpecialization] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState<number | null>(null)
  const queue = board.data?.queue ?? []
  const chosen = queue.find((item) => item.id === selected) ?? null
  const agents = useMemo(() => {
    const rows = board.data?.agents ?? []
    const regionText = region.trim().toLowerCase()
    const specText = specialization.trim().toLowerCase()
    return rows.filter((agent) => {
      if (regionText && !agent.region.toLowerCase().includes(regionText)) return false
      if (specText && !agent.specialization.toLowerCase().includes(specText)) return false
      return true
    })
  }, [board.data, region, specialization])

  async function assign(agentId: number) {
    if (!chosen) return
    setError(null)
    setPending(agentId)
    try {
      await api(`/api/appeals/${chosen.id}/`, { method: "PATCH", body: { agent_id: agentId } })
      setSelected(null)
      await board.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заявка не передана.")
    } finally {
      setPending(null)
    }
  }

  if (board.loading) return <Loading />
  if (board.error || !board.data) {
    return <LoadError message={board.error || "Распределение не открылось."} onRetry={() => void board.reload()} />
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Распределение"
        text="Диспетчер передаёт заявку агенту вручную. Регион, специализация, загрузка и очередь только помогают выбрать. Номер заказчика после передачи агенту не показывается."
      />
      <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Очередь без агента</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {queue.length === 0 ? <Empty title="Очередь пуста" text="Новые заявки без агента появятся здесь." /> : null}
            {queue.map((appeal) => (
              <button
                key={appeal.id}
                type="button"
                onClick={() => setSelected(appeal.id)}
                className={`block w-full rounded-lg border px-3 py-2 text-left ${selected === appeal.id ? "border-pine bg-pine-soft" : "border-line bg-white"}`}
              >
                <p className="text-sm">
                  {appeal.number} · {appeal.person_name || "Имя не указано"} <TestMark on={appeal.is_test} />
                </p>
                <p className="text-sm text-muted">
                  {appeal.phone || "Телефон не указан"} · {appeal.source?.name || "источник не указан"}
                </p>
                <p className="text-sm">{appeal.summary || "Суть не заполнена"}</p>
              </button>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Агенты</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Регион">
                <Input value={region} onChange={(event) => setRegion(event.target.value)} placeholder="Фильтр" />
              </Field>
              <Field label="Специализация">
                <Input value={specialization} onChange={(event) => setSpecialization(event.target.value)} placeholder="Фильтр" />
              </Field>
            </div>
            <p className="text-sm text-muted">
              {chosen ? `Выбрана ${chosen.number}. Нажмите «Передать» у нужного агента.` : "Сначала выберите заявку в очереди."}
            </p>
            <FormError message={error} />
            {agents.length === 0 ? <p className="text-sm text-muted">Агентов с таким регионом или специализацией нет.</p> : null}
            {agents.map((agent) => (
              <div key={agent.id} className="rounded-lg border border-line px-3 py-2">
                <p className="text-sm">{agent.name}</p>
                <p className="text-sm text-muted">
                  {agent.region || "Регион не указан"} · {agent.specialization || "Специализация не указана"}
                </p>
                <p className="text-sm">
                  Очередь: {agent.open_appeals} · Загрузка: {agent.open_orders} заказ
                  {agent.open_orders === 1 ? "" : agent.open_orders > 1 && agent.open_orders < 5 ? "а" : "ов"}
                </p>
                {mayAssign ? (
                  <Button className="mt-2" size="sm" disabled={!chosen || pending !== null} onClick={() => void assign(agent.id)}>
                    {pending === agent.id ? "Передаю…" : "Передать"}
                  </Button>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
