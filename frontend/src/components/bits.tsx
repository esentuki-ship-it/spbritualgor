import type { ComponentProps, ReactNode } from "react"
import { Link } from "react-router-dom"

import { formatDateTime } from "../format.ts"
import { cn } from "../lib/utils.ts"
import { Input } from "./ui/input.tsx"
import { Label } from "./ui/label.tsx"

export function PageHeader({
  eyebrow,
  title,
  text,
  action,
}: {
  eyebrow?: string
  title: string
  text?: string
  action?: ReactNode
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        {eyebrow ? <p className="text-xs tracking-[0.16em] text-muted uppercase">{eyebrow}</p> : null}
        <h1 className="font-serif text-3xl text-ink">{title}</h1>
        {text ? <p className="mt-1 max-w-2xl text-sm text-muted">{text}</p> : null}
      </div>
      {action}
    </div>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <Label className="block space-y-1.5">
      <span>{label}</span>
      {children}
      {hint ? <span className="block text-xs text-muted">{hint}</span> : null}
    </Label>
  )
}

export function Select(props: ComponentProps<"select">) {
  return (
    <select
      {...props}
      className={cn(
        "flex h-10 w-full rounded-lg border border-line bg-white px-3 text-sm text-ink outline-none focus-visible:border-pine focus-visible:ring-2 focus-visible:ring-pine/20",
        props.className,
      )}
    />
  )
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div role="alert" className="rounded-lg border border-clay/30 bg-clay-soft px-3 py-2 text-sm text-clay">
      Не сохранилось. {message}
    </div>
  )
}

export function FormSaved({ message }: { message: string | null }) {
  if (!message) return null
  return <div className="rounded-lg border border-pine/20 bg-pine-soft px-3 py-2 text-sm text-pine">{message}</div>
}

export function TestMark({ on }: { on?: boolean }) {
  if (!on) return null
  return (
    <span className="rounded bg-amber-soft px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-amber">ТЕСТ</span>
  )
}

export function StatusText({ label, tone = "neutral" }: { label: string; tone?: "neutral" | "live" | "warn" | "stop" }) {
  const dot = { neutral: "bg-muted", live: "bg-pine", warn: "bg-amber", stop: "bg-clay" }[tone]
  return (
    <span className="inline-flex items-center gap-2 text-sm">
      <span className={cn("size-2 rounded-full", dot)} />
      {label}
    </span>
  )
}

export function toneFor(status: string) {
  if (["new", "agreement", "open", "recorded", "draft", "pending"].includes(status)) return "warn" as const
  if (["refused", "cancelled", "duplicate", "rejected"].includes(status)) return "stop" as const
  if (["closed", "done", "settled", "approved", "confirmed"].includes(status)) return "neutral" as const
  return "live" as const
}

export function Empty({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-line bg-card px-4 py-8 text-center">
      <p className="font-serif text-xl">{title}</p>
      <p className="mt-1 text-sm text-muted">{text}</p>
    </div>
  )
}

export function Loading({ text = "Загружаю…" }: { text?: string }) {
  return <p className="text-sm text-muted">{text}</p>
}

export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-clay/30 bg-clay-soft px-4 py-4 text-sm text-clay">
      <p>{message}</p>
      <button type="button" className="mt-2 underline" onClick={onRetry}>
        Повторить
      </button>
    </div>
  )
}

export function ChoiceSelect({
  value,
  onChange,
  choices,
  allowEmpty,
  emptyLabel = "Не выбрано",
}: {
  value: string
  onChange: (value: string) => void
  choices: Array<{ value: string; label: string }>
  allowEmpty?: boolean
  emptyLabel?: string
}) {
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)}>
      {allowEmpty ? <option value="">{emptyLabel}</option> : null}
      {choices.map((choice) => (
        <option key={choice.value} value={choice.value}>
          {choice.label}
        </option>
      ))}
    </Select>
  )
}

export function PersonSelect({
  value,
  onChange,
  people,
  emptyLabel,
}: {
  value: string
  onChange: (value: string) => void
  people: Array<{ id: number; name: string }>
  emptyLabel: string
}) {
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{emptyLabel}</option>
      {people.map((person) => (
        <option key={person.id} value={person.id}>
          {person.name}
        </option>
      ))}
    </Select>
  )
}

export function RefSelect({
  value,
  onChange,
  items,
  emptyLabel,
}: {
  value: string
  onChange: (value: string) => void
  items: Array<{ id: number; name: string }>
  emptyLabel: string
}) {
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{emptyLabel}</option>
      {items.map((item) => (
        <option key={item.id} value={item.id}>
          {item.name}
        </option>
      ))}
    </Select>
  )
}

export function TextField(props: ComponentProps<typeof Input>) {
  return <Input {...props} />
}

export function optionDescription(options: unknown) {
  if (!options || typeof options !== "object") return ""
  const text = (options as { description?: unknown }).description
  return typeof text === "string" ? text : ""
}

export function CatalogDescription({ text, compact = false }: { text?: string | null; compact?: boolean }) {
  const value = (text || "").trim()
  if (!value) return null
  const nodes = []
  let last = 0
  for (const match of value.matchAll(/не подходит (?:для кремации|для крематория|в крематорий)\.?/gi)) {
    const index = match.index ?? 0
    if (index > last) nodes.push(<span key={`t${last}`}>{value.slice(last, index)}</span>)
    nodes.push(
      <span key={`n${index}`} className="text-[#8a3b2a]">
        {match[0]}
      </span>,
    )
    last = index + match[0].length
  }
  if (last < value.length) nodes.push(<span key={`t${last}`}>{value.slice(last)}</span>)
  return (
    <p className={compact ? "mt-1 line-clamp-4 whitespace-pre-line text-xs leading-snug text-[#555]" : "whitespace-pre-line text-sm leading-snug text-[#555]"}>
      {nodes}
    </p>
  )
}

export function OrderFactLines({
  fio,
  phone,
  phoneHidden,
  address,
  morgue,
  deliveryAt,
  burialPlace,
  burialAt,
}: {
  fio: string
  phone?: string
  phoneHidden?: boolean
  address?: string
  morgue?: string
  deliveryAt?: string | null
  burialPlace?: string
  burialAt?: string | null
}) {
  const rows = [
    ["ФИО", fio || "не указано"],
    ["Телефон", phoneHidden ? "номер скрыт" : phone || "не указан"],
    ["Адрес заказчика", address || "не указан"],
    ["Морг", morgue || "не выбран"],
    ["Дата доставки", deliveryAt ? formatDateTime(deliveryAt) : "не указана"],
    ["Место погребения", burialPlace || "не выбрано"],
    ["Дата погребения", burialAt ? formatDateTime(burialAt) : "не указана"],
  ]
  return (
    <div className="mt-2 space-y-0.5 text-sm">
      {rows.map(([label, value]) => (
        <p key={label}>
          <span className="text-muted">{label}: </span>
          {value}
        </p>
      ))}
    </div>
  )
}

export function RecordLink({
  to,
  title,
  meta,
  text,
  prominent,
  className,
  children,
}: {
  to: string
  title: string
  meta?: ReactNode
  text?: string
  prominent?: boolean
  className?: string
  children?: ReactNode
}) {
  return (
    <Link to={to} className={cn("block rounded-xl border border-line bg-card px-4 py-3 hover:border-pine/40", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className={prominent ? "text-lg font-medium" : "font-medium"}>{title}</p>
        {meta}
      </div>
      {text ? <p className={prominent ? "mt-1 line-clamp-2 text-xs text-muted" : "mt-1 line-clamp-2 text-sm text-muted"}>{text}</p> : null}
      {children}
    </Link>
  )
}
