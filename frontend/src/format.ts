export function formatDateTime(value?: string | null) {
  if (!value) return "—"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "—"
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date)
}

export function formatDay(value?: string | null) {
  if (!value) return "—"
  const [year, month, day] = value.slice(0, 10).split("-")
  if (!year || !month || !day) return value
  return `${day}.${month}.${year}`
}

export function moscowDayKey(value: string) {
  const date = new Date(value)
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date)
}

export function formatMoney(value?: string | null) {
  if (value === null || value === undefined || value === "") return "—"
  const number = Number(value)
  if (Number.isNaN(number)) return value
  return new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(number)
}

export function toMoscowInput(value?: string | null) {
  if (!value) return ""
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ""
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date)
  const read = (type: string) => parts.find((part) => part.type === type)?.value ?? ""
  return `${read("year")}-${read("month")}-${read("day")}T${read("hour")}:${read("minute")}`
}

export function fromMoscowInput(value: string) {
  if (!value) return null
  return new Date(`${value}:00+03:00`).toISOString()
}

export function todayInput() {
  return toMoscowInput(new Date().toISOString()).slice(0, 10)
}

export function addDays(day: string, amount: number) {
  const [year, month, date] = day.split("-").map(Number)
  const next = new Date(Date.UTC(year, (month ?? 1) - 1, (date ?? 1) + amount))
  return next.toISOString().slice(0, 10)
}
