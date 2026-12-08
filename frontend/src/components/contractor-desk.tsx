import { useState } from "react"

import { api } from "../api.ts"
import { formatDateTime } from "../format.ts"
import type { Assignment, OrderDetail } from "../types.ts"
import { StatusText, toneFor } from "./bits.tsx"
import { Button } from "./ui/button.tsx"

type BriefLine = { name: string; quantity: string; unit: string }

type Brief = {
  goods?: BriefLine[]
  hearse?: BriefLine[]
  morgue?: string
  burial_place?: string
  addresses?: Array<{ label: string; text: string }>
  route?: string
  at?: string | null
  agent?: { name: string; phone: string }
  contractor_code?: string
}

function agentLine(agent?: { name: string; phone: string }) {
  if (!agent?.name) return "Агент не назначен"
  return agent.phone ? `${agent.name}, ${agent.phone}` : `${agent.name}, телефон не указан`
}

function BriefView({ kind, brief }: { kind: string; brief: Brief }) {
  const rows = kind === "transport" ? brief.hearse ?? [] : brief.goods ?? []
  return (
    <div className="mt-2 space-y-1 text-sm">
      {kind === "transport" ? (
        <p>
          Катафалк: {rows.length ? rows.map((row) => `${row.name} · ${row.quantity} ${row.unit}`.trim()).join("; ") : "в составе не указан"}
        </p>
      ) : (
        <p>
          Товары:{" "}
          {rows.length ? rows.map((row) => `${row.name} · ${row.quantity} ${row.unit}`.trim()).join("; ") : "в заказе нет товарных позиций"}
        </p>
      )}
      {kind === "transport" ? (
        <>
          <p>Адреса: {brief.addresses?.length ? brief.addresses.map((item) => `${item.label}: ${item.text}`).join("; ") : "не указаны"}</p>
          <p>Маршрут: {brief.route || "появится, когда указаны морг и плановое место"}</p>
        </>
      ) : (
        <>
          <p>Морг: {brief.morgue || "не указан"}</p>
          <p>Место погребения: {brief.burial_place || "не указано"}</p>
        </>
      )}
      <p>
        {kind === "transport" ? "Время" : "Дата и время"}: {formatDateTime(brief.at)}
      </p>
      <p>Контакт агента: {agentLine(brief.agent)}</p>
    </div>
  )
}

export function ContractorDesk({
  order,
  reload,
  limitMinutes,
}: {
  order: OrderDetail
  reload: () => void
  limitMinutes?: number | null
}) {
  const [code, setCode] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const goods = order.assignments.find((item) => item.kind === "goods" && item.status !== "cancelled")
  const transport = order.assignments.find((item) => item.kind === "transport" && item.status !== "cancelled")

  async function run(path: string, body: Record<string, string>) {
    setError(null)
    setNotice(null)
    setPending(true)
    try {
      await api(path, { body })
      if (path.endsWith("/handoff/")) setNotice("Передано. Уведомление отправлено.")
      reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Передача не выполнена.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="space-y-4">
      {order.access.handoff ? (
        <div className="space-y-3 rounded-xl border border-line bg-card p-4">
          <Button disabled={pending} onClick={() => void run(`/api/orders/${order.id}/handoff/`, { target: "favorit" })}>
            Передать товары в «Фаворит»
          </Button>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Передать транспорт</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-2">
                <input type="radio" name={`tk-${order.id}`} checked={code === "transport_1"} onChange={() => setCode("transport_1")} />
                ТК 1
              </label>
              <label className="flex items-center gap-2">
                <input type="radio" name={`tk-${order.id}`} checked={code === "transport_2"} onChange={() => setCode("transport_2")} />
                ТК 2
              </label>
            </div>
            <Button
              variant="outline"
              disabled={pending || !code}
              onClick={() => void run(`/api/orders/${order.id}/handoff/`, { target: "transport", contractor_code: code })}
            >
              Передать транспорт
            </Button>
          </fieldset>
          <p className="text-xs text-muted">
            При передаче в «Фаворит» и при назначении транспорта уведомление уходит агенту. Если передачу делает директор, его получает и администратор-логист.
            {limitMinutes
              ? ` Если подрядчик не подтвердил принятие за ${limitMinutes} мин, логисту приходит напоминание.`
              : " Напоминание логисту не уходит, пока в сроках не заданы минуты подтверждения подрядчика. При отказе ТК 1 задание уходит в ТК 2."}
          </p>
        </div>
      ) : (
        <p className="text-sm text-muted">Статусы «Фаворита» и транспортной компании видны здесь. Передачу отмечает директор или администратор-логист.</p>
      )}
      {notice ? <p className="text-sm text-pine">{notice}</p> : null}
      {error ? <p className="text-sm text-clay">{error}</p> : null}
      {[goods, transport].filter((item): item is Assignment => Boolean(item)).map((item) => (
        <AssignmentCard key={item.id} order={order} item={item} pending={pending} onRun={run} />
      ))}
    </div>
  )
}

function AssignmentCard({
  order,
  item,
  pending,
  onRun,
}: {
  order: OrderDetail
  item: Assignment
  pending: boolean
  onRun: (path: string, body: Record<string, string>) => Promise<void>
}) {
  const brief = (item.task_brief ?? null) as Brief | null
  const waiting = item.accept_state === "pending"
  const milestone =
    item.kind === "goods" ? item.status !== "goods_delivered" : item.kind === "transport" ? item.status !== "transport_assigned" : false
  return (
    <article className="rounded-xl border border-line bg-card p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium">{item.work_type}</p>
        <div className="flex flex-wrap gap-2">
          {item.accept_state_label ? <StatusText label={item.accept_state_label} tone={toneFor(item.accept_state || "")} /> : null}
          <StatusText label={item.status_label} tone={toneFor(item.status)} />
        </div>
      </div>
      {item.contractor?.name ? <p className="text-muted">{item.contractor.name}</p> : null}
      {brief ? <BriefView kind={item.kind || ""} brief={brief} /> : null}
      {order.access.handoff ? (
        <div className="mt-3 flex flex-wrap gap-2">
          {waiting ? (
            <>
              <Button size="sm" disabled={pending} onClick={() => void onRun(`/api/orders/${order.id}/contractor/`, { kind: item.kind || "", decision: "accepted" })}>
                Подрядчик принял
              </Button>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => void onRun(`/api/orders/${order.id}/contractor/`, { kind: item.kind || "", decision: "refused" })}>
                Отказ
              </Button>
            </>
          ) : null}
          {item.accept_state === "refused" ? <p className="text-muted">Отказ зафиксирован. Задание можно передать снова.</p> : null}
          {milestone && item.kind === "goods" ? (
            <Button size="sm" variant="outline" disabled={pending} onClick={() => void onRun(`/api/orders/${order.id}/milestone/`, { status: "goods_delivered" })}>
              Товар доставлен
            </Button>
          ) : null}
          {milestone && item.kind === "transport" ? (
            <Button size="sm" variant="outline" disabled={pending} onClick={() => void onRun(`/api/orders/${order.id}/milestone/`, { status: "transport_assigned" })}>
              Транспорт назначен
            </Button>
          ) : null}
        </div>
      ) : null}
    </article>
  )
}
