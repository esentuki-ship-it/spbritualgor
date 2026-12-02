import { useState } from "react"

import { api, unwrap, useQuery } from "../api.ts"
import { Empty, Field, FormError, LoadError, Loading, PageHeader, TestMark } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { agentOnly, can, useMe } from "../shell.tsx"
import type { CatalogItem, Page, StaffMember } from "../types.ts"

const catalogs = [
  { key: "sources", title: "Источники обращений", fields: ["name"] },
  { key: "directions", title: "Направления услуг", fields: ["name"] },
  { key: "places", title: "Места", fields: ["name", "address"] },
  { key: "vehicles", title: "Транспорт", fields: ["name", "plate"] },
  { key: "crews", title: "Бригады", fields: ["name"] },
  { key: "contractors", title: "Подрядчики", fields: ["name", "phone", "note"] },
  { key: "products", title: "Товары и услуги", fields: ["name", "unit", "default_price", "section"] },
] as const

const labels: Record<string, string> = {
  name: "Название",
  address: "Адрес",
  plate: "Номер",
  phone: "Телефон",
  note: "Заметка",
  unit: "Единица",
  default_price: "Цена в справочнике, можно пустой",
  section: "Раздел каталога",
}

export function DirectoriesPage() {
  const me = useMe()
  const write = can(me, "directories_write")
  const readable: Record<(typeof catalogs)[number]["key"], string[]> = {
    sources: ["sources_read", "directories_write"],
    directions: ["catalog_read", "orders_write", "orders_all", "order_intake", "directories_write"],
    places: ["places_read", "logistics", "orders_write", "order_intake", "directories_write"],
    vehicles: ["places_read", "logistics", "directories_write"],
    crews: ["places_read", "logistics", "directories_write"],
    contractors: ["places_read", "logistics", "directories_write"],
    products: ["catalog_read", "directories_write"],
  }
  const visible = catalogs.filter((item) => readable[item.key].some((cap) => can(me, cap)))
  const [current, setCurrent] = useState<(typeof catalogs)[number]["key"]>(visible[0]?.key ?? "products")
  const catalog = visible.find((item) => item.key === current) ?? visible[0]
  return (
    <div className="space-y-6">
      <PageHeader
        title={agentOnly(me) ? "Каталог" : "Справочники"}
        text={
          write
            ? "Справочники, подрядчики и сотрудники. Новые записи помечаются как ТЕСТ."
            : agentOnly(me)
              ? "Товары и услуги с ценами. Справочник меняет администратор-логист."
              : "Справочники открыты для чтения. Записи меняет администратор-логист."
        }
      />
      {can(me, "settings") ? <StaffPanel /> : null}
      {catalog ? (
      <div>
      <div className="mb-4 flex gap-2 overflow-x-auto">
        {visible.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`shrink-0 rounded-full px-3 py-1 text-sm ${item.key === current ? "bg-pine text-cream" : "bg-card text-ink"}`}
            onClick={() => setCurrent(item.key)}
          >
            {item.title}
          </button>
        ))}
      </div>
      <CatalogEditor key={catalog.key} catalog={catalog} write={write} />
      </div>
      ) : null}
    </div>
  )
}

function CatalogEditor({ catalog, write }: { catalog: (typeof catalogs)[number]; write: boolean }) {
  const query = useQuery<Page<CatalogItem>>(`/api/directories/${catalog.key}/`)
  const sections = useQuery<Page<{ id: number; name: string }>>(catalog.key === "products" ? "/api/directories/sections/" : null)
  const sectionRows = sections.data ? unwrap(sections.data) : []
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID())
  const [values, setValues] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const rows = query.data ? unwrap(query.data) : []

  async function add() {
    setError(null)
    setPending(true)
    try {
      const body: Record<string, string | boolean | number | null> = { is_test: true }
      for (const field of catalog.fields) {
        const value = (values[field] ?? "").trim()
        if (field === "section") body.section = value ? Number(value) : null
        else if (field === "default_price") body[field] = value || null
        else body[field] = value
      }
      await api(`/api/directories/${catalog.key}/`, { body, idempotencyKey })
      setValues({})
      setIdempotencyKey(crypto.randomUUID())
      await query.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Запись не добавлена.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
      <div className="space-y-2">
        {query.loading ? <Loading /> : null}
        {query.error ? <LoadError message={query.error} onRetry={() => void query.reload()} /> : null}
        {!query.loading && rows.length === 0 ? <Empty title="Пока пусто" text="Добавьте первую тестовую запись справа." /> : null}
        {rows.map((row) => (
          <div key={row.id} className="rounded-xl border border-line bg-card px-4 py-3 text-sm">
            <div className="flex items-center gap-2">
              <p className="font-medium">{row.name}</p>
              <TestMark on={row.is_test} />
            </div>
            <p className="text-muted">
              {[
                row.address,
                row.plate,
                row.phone,
                row.sku ? `Артикул ${row.sku}` : "",
                row.unit,
                row.default_price ? `${row.default_price}` : "",
                sectionRows.find((item) => item.id === row.section)?.name,
                row.note,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {catalog.key === "products" && write ? (
              <select
                className="mt-2 h-9 rounded-lg border border-line bg-white px-2 text-sm"
                value={row.section ?? ""}
                onChange={(event) => {
                  const section = event.target.value ? Number(event.target.value) : null
                  void api(`/api/directories/products/${row.id}/`, { method: "PATCH", body: { section } }).then(() => query.reload())
                }}
              >
                <option value="">Без раздела</option>
                {sectionRows.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
        ))}
      </div>
      {write ? (
      <form
        className="space-y-3 rounded-xl border border-line bg-card p-4"
        onSubmit={(event) => {
          event.preventDefault()
          void add()
        }}
      >
        <h2 className="font-serif text-xl">{catalog.title}</h2>
        {catalog.fields.map((field) => (
          <Field key={field} label={labels[field] ?? field}>
            {field === "note" ? (
              <Textarea value={values[field] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [field]: event.target.value }))} />
            ) : field === "section" ? (
              <select
                className="h-10 w-full rounded-lg border border-line bg-white px-2 text-sm"
                value={values[field] ?? ""}
                onChange={(event) => setValues((current) => ({ ...current, [field]: event.target.value }))}
              >
                <option value="">Без раздела</option>
                {sectionRows.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            ) : (
              <Input value={values[field] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [field]: event.target.value }))} />
            )}
          </Field>
        ))}
        <p className="text-xs text-muted">Новая запись помечается как ТЕСТ.</p>
        <FormError message={error} />
        <Button type="submit" disabled={pending}>
          {pending ? "Добавляю…" : "Добавить"}
        </Button>
      </form>
      ) : null}
    </div>
  )
}

const staffRoles = [
  ["admin_logistician", "Администратор-логист"],
  ["director", "Директор"],
  ["dispatcher", "Диспетчер"],
  ["agent", "Агент"],
]

function StaffPanel() {
  const managesSuperadmins = can(useMe(), "manage_superadmins")
  const availableRoles = managesSuperadmins ? [...staffRoles, ["superadmin", "Суперадминистратор"]] : staffRoles
  const staff = useQuery<StaffMember[]>("/api/staff/")
  const [username, setUsername] = useState("")
  const [firstName, setFirstName] = useState("")
  const [lastName, setLastName] = useState("ТЕСТ")
  const [role, setRole] = useState("agent")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function add() {
    setError(null)
    setPending(true)
    try {
      await api("/api/staff/", {
        body: { username, first_name: firstName, last_name: lastName, roles: [role] },
      })
      setUsername("")
      setFirstName("")
      await staff.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Сотрудник не создан.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <h2 className="font-serif text-2xl">Сотрудники</h2>
      <p className="mt-1 text-sm text-muted">Пароль здесь не задаётся и в кабинет не записывается. Вход — отдельно.</p>
      <div className="mt-3 space-y-3">
        {(staff.data ?? []).map((person) => (
          <fieldset
            key={person.id}
            className="text-sm"
            disabled={!managesSuperadmins && person.roles.includes("superadmin")}
          >
            <legend>{person.name}</legend>
            {!managesSuperadmins && person.roles.includes("superadmin") ? (
              <p className="text-muted">Суперадминистратор</p>
            ) : null}
            {person.roles.includes("agent") ? (
              <div className="mt-1 grid gap-2 md:grid-cols-3">
                <Input
                  defaultValue={person.region ?? ""}
                  placeholder="Регион"
                  onBlur={(event) =>
                    void api(`/api/staff/${person.id}/`, { method: "PATCH", body: { region: event.target.value } }).then(() => staff.reload())
                  }
                />
                <Input
                  defaultValue={person.specialization ?? ""}
                  placeholder="Специализация"
                  onBlur={(event) =>
                    void api(`/api/staff/${person.id}/`, { method: "PATCH", body: { specialization: event.target.value } }).then(() =>
                      staff.reload(),
                    )
                  }
                />
                <Input
                  defaultValue={person.phone ?? ""}
                  placeholder="Телефон агента"
                  onBlur={(event) =>
                    void api(`/api/staff/${person.id}/`, { method: "PATCH", body: { phone: event.target.value } }).then(() => staff.reload())
                  }
                />
              </div>
            ) : null}
            <div className="mt-1 flex flex-wrap gap-3">
              {availableRoles.map(([code, label]) => (
                <label key={code} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={person.roles.includes(code)}
                    onChange={() => {
                      const roles = person.roles.includes(code)
                        ? person.roles.filter((item) => item !== code)
                        : [...person.roles, code]
                      if (!roles.length) return
                      void api(`/api/staff/${person.id}/`, { method: "PATCH", body: { roles } }).then(() => staff.reload())
                    }}
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <div className="mt-4 grid gap-2 md:grid-cols-4">
        <Input value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Имя для входа" />
        <Input value={lastName} onChange={(event) => setLastName(event.target.value)} placeholder="Фамилия" />
        <Input value={firstName} onChange={(event) => setFirstName(event.target.value)} placeholder="Имя" />
        <select className="rounded-md border border-line bg-card px-3 py-2 text-sm" value={role} onChange={(event) => setRole(event.target.value)}>
          {availableRoles.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select>
      </div>
      <FormError message={error} />
      <Button className="mt-3" disabled={pending} onClick={() => void add()}>
        {pending ? "Добавляю…" : "Добавить сотрудника"}
      </Button>
    </div>
  )
}
