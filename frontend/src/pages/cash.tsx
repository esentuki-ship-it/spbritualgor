import { Link } from "react-router-dom"

import { useQuery } from "../api.ts"
import { Empty, LoadError, Loading, PageHeader } from "../components/bits.tsx"
import { Card, CardContent } from "../components/ui/card.tsx"
import { formatDay, formatMoney } from "../format.ts"

type CashDesk = {
  total: string
  count: number
  items: Array<{
    id: number
    order_id: number
    order_number: string
    amount: string
    paid_on: string | null
    agent_name: string
  }>
}

export function CashPage() {
  const desk = useQuery<CashDesk>("/api/cash/")
  if (desk.loading) return <Loading />
  if (desk.error || !desk.data) return <LoadError message={desk.error || "Касса не загрузилась."} onRetry={() => void desk.reload()} />
  const data = desk.data
  return (
    <div className="space-y-4">
      <PageHeader
        title="Моя касса"
        text="Наличные, которые ещё не сверены директором при сдаче кассы. Безнал ждёт банк и сюда не входит."
      />
      <Card>
        <CardContent className="py-4">
          <p className="text-3xl">{formatMoney(data.total)}</p>
          <p className="text-sm text-muted">На руках · {data.count}</p>
        </CardContent>
      </Card>
      {data.items.length === 0 ? (
        <Empty title="Наличных на руках нет" text="Оплата наличными с фото чека появится здесь, пока директор её не сверит." />
      ) : (
        <div className="space-y-2">
          {data.items.map((item) => (
            <Link key={item.id} to={`/orders/${item.order_id}?tab=payments`} className="block rounded-xl border border-line bg-card px-4 py-3">
              <p>
                {item.order_number} · {formatMoney(item.amount)}
              </p>
              <p className="text-sm text-muted">
                {formatDay(item.paid_on)} · {item.agent_name || "агент не указан"}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
