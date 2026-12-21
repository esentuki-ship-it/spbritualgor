import { Link } from "react-router-dom"

import { useQuery } from "../api.ts"
import { Empty, LoadError, Loading, PageHeader } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { formatMoney } from "../format.ts"

type AgentKpi = {
  agent_id: number
  agent_name: string
  completed_orders: number
  self_sourced_orders: number
  accept_minutes_avg: number | null
  accept_samples: number
  deadline_with: number
  deadline_on_time: number
  deadline_unmarked: number
  deadline_share: number | null
  without_complaint: number
  without_complaint_share: number | null
  rating_avg: number | null
  rating_count: number
  orders_total?: string
  agent_percent?: string
}

type KpiPayload = {
  scope: string
  accept_limit_minutes: number | null
  agents: AgentKpi[]
}

function share(value: number | null) {
  if (value === null) return "нет данных"
  return `${Math.round(value * 100)}%`
}

export function KpiPage() {
  const board = useQuery<KpiPayload>("/api/kpi/")
  if (board.loading) return <Loading />
  if (board.error || !board.data) return <LoadError message={board.error || "Показатели не загрузились."} onRetry={() => void board.reload()} />
  const data = board.data
  return (
    <div className="space-y-4">
      <PageHeader
        title="Показатели агента"
        text={
          data.accept_limit_minutes
            ? `Срок принятия заявки: ${data.accept_limit_minutes} мин. Агентский процент: до 200 000 ₽ — 15% от суммы заказа, свыше 200 000 ₽ — 18%. Оценка клиента — от 1 до 5.`
            : "Срок принятия заявки не задан. Агентский процент: до 200 000 ₽ — 15% от суммы заказа, свыше 200 000 ₽ — 18%. Оценка клиента — от 1 до 5."
        }
      />
      {data.agents.length === 0 ? <Empty title="Агентов нет" text="Показатели появятся, когда в кабинете будет роль «Агент»." /> : null}
      <div className="grid gap-3 lg:grid-cols-2">
        {data.agents.map((agent) => (
          <Card key={agent.agent_id}>
            <CardHeader>
              <CardTitle>{agent.agent_name}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1 text-sm">
              <p>Выполнено заказов: {agent.completed_orders}</p>
              {agent.orders_total ? <p>Общая сумма заказов: {formatMoney(agent.orders_total)} ₽</p> : null}
              {agent.agent_percent ? <p>Агентский процент: {formatMoney(agent.agent_percent)} ₽</p> : null}
              <p>Приведено самостоятельно: {agent.self_sourced_orders}</p>
              <p>
                Время принятия: {agent.accept_minutes_avg === null ? "нет принятых заявок" : `${agent.accept_minutes_avg} мин.`}
              </p>
              <p>
                Сроки: {share(agent.deadline_share)}
                {agent.deadline_with ? ` · со сроком ${agent.deadline_with}, вовремя ${agent.deadline_on_time}, без отметки времени ${agent.deadline_unmarked}` : ""}
              </p>
              <p>Без рекламаций: {share(agent.without_complaint_share)}</p>
              <p>Оценка клиента: {agent.rating_avg === null ? "нет оценок" : `${agent.rating_avg} · ${agent.rating_count}`}</p>
              <div className="flex flex-wrap gap-2 pt-2">
                <Button asChild variant="outline" size="sm">
                  <Link to={`/orders?agent=${agent.agent_id}&open=1`}>В работе</Link>
                </Button>
                <Button asChild variant="outline" size="sm">
                  <Link to={`/orders?agent=${agent.agent_id}&stage=completed`}>Выполнены</Link>
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  )
}
