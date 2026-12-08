import { Link } from "react-router-dom"

import { useQuery } from "../api.ts"
import { Empty, LoadError, Loading, PageHeader } from "../components/bits.tsx"
import { Card, CardContent } from "../components/ui/card.tsx"
import { formatDay, formatMoney } from "../format.ts"

type CashRow = {
  order_id: number
  order_number: string
  debit: string
  credit: string
  agent_name: string
}

type CashDesk = {
  total: string
  count: number
  cash_on_hand: string
  card_paid: string
  revenue: string
  orders_total: string
  debit: string
  credit: string
  rows: CashRow[]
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
  const figures = [
    ["Дебет", data.debit, "Сумма заказов"],
    ["Кредит", data.credit, "Уже оплачено"],
    ["Выручка", data.revenue, "Полученные оплаты"],
    ["Наличные на руках", data.cash_on_hand, "Ещё не сданы"],
    ["Оплачено картой", data.card_paid, "Карта и терминал"],
    ["Общая сумма заказов", data.orders_total, "Без аннулированных"],
  ]
  return (
    <div className="space-y-4">
      <PageHeader
        title="Моя касса"
        text="Дебет — сумма заказа, кредит — сколько уже оплачено. Наличные на руках ещё не сверены. Карта и терминал считаются отдельно от наличных."
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {figures.map(([label, value, hint]) => (
          <Card key={label}>
            <CardContent className="py-4">
              <p className="text-sm text-muted">{label}</p>
              <p className={`text-2xl ${label === "Кредит" || label === "Выручка" ? "text-[#1f7a32]" : ""}`}>{formatMoney(value)} ₽</p>
              <p className="text-xs text-muted">{hint}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      {data.rows.length === 0 ? (
        <Empty title="Заказов в кассе нет" text="Суммы появятся, когда у заказов будет состав или оплата." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line bg-white">
          <table className="w-full min-w-[640px] border-collapse text-sm">
            <thead className="bg-[#f6f1e8] text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-3 py-2 font-medium">Заказ</th>
                <th className="px-3 py-2 font-medium">Агент</th>
                <th className="px-3 py-2 text-right font-medium">Дебет</th>
                <th className="px-3 py-2 text-right font-medium">Кредит</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.order_id} className="border-t border-line">
                  <td className="px-3 py-2">
                    <Link to={`/orders/${row.order_id}?tab=payments`} className="underline">
                      {row.order_number}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{row.agent_name || "не назначен"}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatMoney(row.debit)} ₽</td>
                  <td className={`px-3 py-2 text-right whitespace-nowrap ${Number(row.credit) > 0 ? "font-medium text-[#1f7a32]" : ""}`}>
                    {formatMoney(row.credit)} ₽
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-line font-medium">
                <td className="px-3 py-2" colSpan={2}>
                  Итого
                </td>
                <td className="px-3 py-2 text-right whitespace-nowrap">{formatMoney(data.debit)} ₽</td>
                <td className="px-3 py-2 text-right whitespace-nowrap text-[#1f7a32]">{formatMoney(data.credit)} ₽</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      {data.items.length === 0 ? (
        <p className="text-sm text-muted">Наличных, которые ещё не сданы, нет.</p>
      ) : (
        <div className="space-y-2">
          <h2 className="font-serif text-2xl">Наличные на руках</h2>
          {data.items.map((item) => (
            <Link key={item.id} to={`/orders/${item.order_id}?tab=payments`} className="block rounded-xl border border-line bg-card px-4 py-3">
              <p>
                {item.order_number} · {formatMoney(item.amount)} ₽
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
