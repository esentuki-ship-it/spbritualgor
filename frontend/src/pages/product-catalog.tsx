import { useState } from "react"

import { api, useQuery, withQuery } from "../api.ts"
import { CatalogDescription, Empty, Field, FormError, FormSaved, LoadError, Loading, optionDescription, PageHeader, Select, TestMark } from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "../components/ui/dialog.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime, formatMoney } from "../format.ts"
import { hasDirectorAccess, useMe } from "../shell.tsx"
import type { Page } from "../types.ts"

const productsPath = "/api/catalog/products/"

type Product = {
  id: number
  name: string
  sku: string
  unit: string
  image: string
  default_price: string | null
  section: number | null
  section_name: string | null
  group: number | null
  group_name: string | null
  options: unknown
  is_hidden: boolean
  is_test: boolean
  created_at: string
  updated_at: string
}

type Section = { id: number; name: string; groups: Array<{ id: number; name: string }> }
type CatalogDialog = { kind: "edit"; product: Product | null } | { kind: "delete"; product: Product }
type ServiceItem = { name: string; price: string | null; unit: string }
type ServiceGroup = { title: string; items: ServiceItem[] }

export function ProductCatalogPage() {
  if (!hasDirectorAccess(useMe())) {
    return <Empty title="Каталог товаров и услуг недоступен" text="Доступ есть у директора и суперадминистратора." />
  }
  return <ProductCatalog />
}

function ProductCatalog() {
  const [search, setSearch] = useState("")
  const [query, setQuery] = useState("")
  const [section, setSection] = useState("")
  const [visibility, setVisibility] = useState("")
  const [page, setPage] = useState(1)
  const [dialog, setDialog] = useState<CatalogDialog | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const sections = useQuery<Section[]>("/api/catalog/sections/", 0, { cacheRead: false })
  const services = useQuery<ServiceGroup[]>("/api/directories/services/", 0, { cacheRead: false })
  const products = useQuery<Page<Product>>(
    withQuery(productsPath, { q: query, section, visibility, page: String(page) }),
    0,
    { cacheRead: false },
  )

  const buckets = new Map<number | null, { name: string; groups: Map<number | null, { name: string | null; products: Product[] }> }>()
  for (const product of products.data?.results ?? []) {
    let bucket = buckets.get(product.section)
    if (!bucket) {
      bucket = { name: product.section_name ?? "Без раздела", groups: new Map() }
      buckets.set(product.section, bucket)
    }
    let group = bucket.groups.get(product.group)
    if (!group) {
      group = { name: product.group_name, products: [] }
      bucket.groups.set(product.group, group)
    }
    group.products.push(product)
  }

  function complete(message: string, deleting = false) {
    setDialog(null)
    setSaved(message)
    if (deleting && page > 1 && products.data?.results.length === 1) setPage(page - 1)
    else void products.reload()
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Каталог товаров и услуг"
        action={<Button type="button" disabled={!sections.data} onClick={() => setDialog({ kind: "edit", product: null })}>Добавить товар</Button>}
      />
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-line bg-card p-4">
        <form className="flex grow basis-72 items-end gap-2" onSubmit={(event) => {
          event.preventDefault()
          setPage(1)
          setQuery(search.trim())
        }}>
          <div className="min-w-0 grow">
            <Field label="Название или артикул">
              <Input type="search" value={search} onChange={(event) => {
                setSearch(event.target.value)
                if (!event.target.value) {
                  setQuery("")
                  setPage(1)
                }
              }} />
            </Field>
          </div>
          <Button type="submit" variant="outline">Найти</Button>
        </form>
        <Field label="Раздел">
          <Select value={section} onChange={(event) => { setSection(event.target.value); setPage(1) }}>
            <option value="">Все разделы</option>
            <option value="none">Без раздела</option>
            {sections.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
          </Select>
        </Field>
        <Field label="Видимость">
          <Select value={visibility} onChange={(event) => { setVisibility(event.target.value); setPage(1) }}>
            <option value="">Все товары</option>
            <option value="visible">Доступные агентам</option>
            <option value="hidden">Скрытые</option>
          </Select>
        </Field>
      </div>
      <FormSaved message={saved} />
      {sections.error ? <LoadError message={sections.error} onRetry={() => void sections.reload()} /> : null}
      {products.error ? <LoadError message={products.error} onRetry={() => void products.reload()} /> : null}
      {products.loading ? <Loading /> : null}
      {products.data ? (
        <p className="text-sm text-muted" aria-live="polite">Товаров: {products.data.count}</p>
      ) : null}
      <h2 className="font-serif text-3xl">Товары</h2>
      {!products.loading && products.data?.results.length === 0 ? (
        <Empty title="Товары не найдены" text={query || section || visibility ? "Измените поиск или фильтры." : "Добавьте первую позицию."} />
      ) : null}
      {Array.from(buckets, ([id, bucket]) => (
        <section key={id ?? "unassigned"} className="space-y-3">
          <h2 className="font-serif text-2xl">{bucket.name}</h2>
          {Array.from(bucket.groups, ([groupId, group]) => (
            <div key={groupId ?? "ungrouped"} className="overflow-hidden rounded-xl border border-line bg-card">
              {group.name ? <h3 className="border-b border-line bg-paper px-4 py-2 text-sm font-medium">{group.name}</h3> : null}
              <ul className="divide-y divide-line">
                {group.products.map((product) => (
                  <li key={product.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                    {product.image ? <img src={product.image} alt="" className="size-12 rounded-md bg-paper object-contain" loading="lazy" /> : null}
                    <div className="min-w-40 grow">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{product.name}</span>
                        <TestMark on={product.is_test} />
                        {product.is_hidden ? <span className="rounded-full bg-paper px-2 py-0.5 text-xs text-muted">Скрыт</span> : null}
                        {fitsCrematorium(product.options) ? (
                          <span className="rounded-full bg-[#e7f2ea] px-2 py-0.5 text-xs text-[#1d6b3a]">Подходит в крематорий</span>
                        ) : null}
                      </div>
                      <p className="text-sm text-muted">{[product.sku && `Арт. ${product.sku}`, product.unit].filter(Boolean).join(" · ")}</p>
                      <CatalogDescription text={optionDescription(product.options)} compact />
                    </div>
                    <span className="text-base font-semibold tabular-nums text-[#111]">{product.default_price !== null ? `${formatMoney(product.default_price)} ₽` : "Цена не задана"}</span>
                    <Button type="button" variant="outline" aria-label={`Изменить ${product.name}`} disabled={!sections.data}
                      onClick={() => setDialog({ kind: "edit", product })}>Изменить</Button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      ))}
      {products.data?.next || products.data?.previous ? (
        <nav className="flex items-center justify-between gap-2" aria-label="Страницы каталога">
          <Button type="button" variant="outline" disabled={!products.data.previous || products.loading} onClick={() => setPage(page - 1)}>Назад</Button>
          <span className="text-sm text-muted">Страница {page}</span>
          <Button type="button" variant="outline" disabled={!products.data.next || products.loading} onClick={() => setPage(page + 1)}>Далее</Button>
        </nav>
      ) : null}
      <ServiceSections groups={services.data} loading={services.loading} error={services.error} query={query} onRetry={() => void services.reload()} />
      {dialog?.kind === "edit" && sections.data ? (
        <ProductEditor product={dialog.product} sections={sections.data} initialSection={section}
          onClose={() => setDialog(null)} onDelete={(product) => setDialog({ kind: "delete", product })} onSaved={complete} />
      ) : null}
      {dialog?.kind === "delete" ? (
        <DeleteProduct product={dialog.product} onClose={() => setDialog({ kind: "edit", product: dialog.product })}
          onDeleted={() => complete("Товар удалён.", true)} />
      ) : null}
    </div>
  )
}

function fitsCrematorium(options: unknown) {
  return Boolean(options && typeof options === "object" && (options as { crematorium?: unknown }).crematorium === true)
}

function servicePrice(item: ServiceItem) {
  if (!item.price) return "Цена не задана"
  return item.unit === "км" ? `${formatMoney(item.price)} ₽/км` : `${formatMoney(item.price)} ₽`
}

function ServiceSections({ groups, loading, error, query, onRetry }: {
  groups: ServiceGroup[] | null
  loading: boolean
  error: string | null
  query: string
  onRetry: () => void
}) {
  const [open, setOpen] = useState<string | null>(null)
  const needle = query.trim().toLowerCase()
  const visible = (groups ?? []).map((group) => ({
    ...group,
    items: group.items.filter((item) => !needle || item.name.toLowerCase().includes(needle)),
  })).filter((group) => group.items.length > 0)
  const current = visible.find((group) => group.title === open) ?? null
  return (
    <section className="space-y-3">
      <h2 className="font-serif text-3xl">Услуги</h2>
      <p className="text-sm text-muted">Откройте один раздел. В заказе количество и цену услуги меняет директор.</p>
      {error ? <LoadError message={error} onRetry={onRetry} /> : null}
      {loading ? <Loading /> : null}
      {!loading && groups && visible.length === 0 ? (
        <Empty title="Услуги не найдены" text={needle ? "Измените поиск." : "Прайс услуг пуст."} />
      ) : null}
      {!current ? visible.map((group) => (
        <button
          key={group.title}
          type="button"
          className="flex w-full items-center justify-between rounded-xl border border-line bg-card px-4 py-4 text-left"
          onClick={() => setOpen(group.title)}
        >
          <span className="font-medium">{group.title}</span>
          <span className="text-sm text-muted">{group.items.length}</span>
        </button>
      )) : (
        <div className="space-y-3">
          <Button type="button" variant="outline" onClick={() => setOpen(null)}>Все разделы услуг</Button>
          <div className="overflow-hidden rounded-xl border border-line bg-card">
            <h3 className="border-b border-line bg-paper px-4 py-2 text-sm font-medium">{current.title}</h3>
            <ul className="divide-y divide-line">
              {current.items.map((item) => (
                <li key={item.name} className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <span className="min-w-40 grow font-medium">{item.name}</span>
                  <span className="text-base font-semibold tabular-nums text-[#111]">{servicePrice(item)}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  )
}

function ProductEditor({ product, sections, initialSection, onClose, onDelete, onSaved }: {
  product: Product | null
  sections: Section[]
  initialSection: string
  onClose: () => void
  onDelete: (product: Product) => void
  onSaved: (message: string) => void
}) {
  const [form, setForm] = useState(() => ({
    name: product?.name ?? "",
    sku: product?.sku ?? "",
    unit: product?.unit ?? "",
    image: product?.image ?? "",
    default_price: product?.default_price ?? "",
    section: product ? String(product.section ?? "") : initialSection === "none" ? "" : initialSection,
    group: String(product?.group ?? ""),
    options: JSON.stringify(product?.options ?? {}, null, 2),
    is_hidden: product?.is_hidden ?? false,
    is_test: product?.is_test ?? false,
  }))
  const [requestId] = useState(() => crypto.randomUUID())
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const groups = sections.find((section) => String(section.id) === form.section)?.groups ?? []

  function change<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }))
  }

  async function save() {
    setError(null)
    let options: unknown
    try {
      options = JSON.parse(form.options.trim() || "{}")
    } catch {
      setError("Проверьте формат JSON в поле «Варианты товара».")
      return
    }
    setPending(true)
    try {
      await api(product ? `${productsPath}${product.id}/` : productsPath, {
        method: product ? "PATCH" : "POST",
        idempotencyKey: product ? undefined : requestId,
        queueOffline: false,
        body: {
          ...form,
          name: form.name.trim(),
          sku: form.sku.trim(),
          unit: form.unit.trim(),
          image: form.image.trim(),
          default_price: form.default_price.trim().replace(",", ".") || null,
          section: form.section ? Number(form.section) : null,
          group: form.group ? Number(form.group) : null,
          options,
        },
      })
      onSaved(product ? "Изменения сохранены." : "Товар добавлен.")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Товар не сохранён.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !pending) onClose() }}>
      <DialogContent>
        <DialogTitle>{product ? "Карточка товара" : "Добавить товар"}</DialogTitle>
        <DialogDescription>{product ? `ID ${product.id}` : "Укажите название и остальные данные позиции."}</DialogDescription>
        <form className="mt-4 space-y-4" onSubmit={(event) => { event.preventDefault(); void save() }}>
          <Field label="Наименование">
            <Input required maxLength={200} value={form.name} onChange={(event) => change("name", event.target.value)} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Артикул"><Input maxLength={64} value={form.sku} onChange={(event) => change("sku", event.target.value)} /></Field>
            <Field label="Единица"><Input maxLength={32} value={form.unit} onChange={(event) => change("unit", event.target.value)} /></Field>
            <Field label="Цена, ₽"><Input inputMode="decimal" value={form.default_price} onChange={(event) => change("default_price", event.target.value)} /></Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Раздел">
              <Select aria-label="Раздел" value={form.section} onChange={(event) => setForm((current) => ({ ...current, section: event.target.value, group: "" }))}>
                <option value="">Без раздела</option>
                {sections.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
              </Select>
            </Field>
            <Field label="Категория">
              <Select aria-label="Категория" value={form.group} onChange={(event) => change("group", event.target.value)} disabled={!form.section}>
                <option value="">Без категории</option>
                {product?.group && form.group === String(product.group) && !groups.some((group) => group.id === product.group) ? (
                  <option value={product.group}>{product.group_name}</option>
                ) : null}
                {groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}
              </Select>
            </Field>
          </div>
          <Field label="Путь или URL фото"><Input maxLength={300} value={form.image} onChange={(event) => change("image", event.target.value)} /></Field>
          {form.image ? <img className="h-24 max-w-full rounded-md bg-paper object-contain" src={form.image} alt="Фото товара" /> : null}
          <Field label="Варианты товара (JSON)" hint="Поля каталога: colors, lengths, sizes, heights, description и crematorium.">
            <Textarea rows={5} spellCheck={false} className="font-mono text-sm" value={form.options} onChange={(event) => change("options", event.target.value)} />
          </Field>
          <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_hidden} onChange={(event) => change("is_hidden", event.target.checked)} /> Скрыт для агентов</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_test} onChange={(event) => change("is_test", event.target.checked)} /> Тестовая запись</label>
          </div>
          {product ? <p className="text-xs text-muted">Создан {formatDateTime(product.created_at)} · Изменён {formatDateTime(product.updated_at)}</p> : null}
          <FormError message={error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={pending}>{pending ? "Сохраняю…" : "Сохранить"}</Button>
            <Button type="button" variant="outline" onClick={onClose} disabled={pending}>Отмена</Button>
            {product ? <Button type="button" variant="outline" className="ml-auto text-clay" disabled={pending} onClick={() => onDelete(product)}>Удалить</Button> : null}
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteProduct({ product, onClose, onDeleted }: { product: Product; onClose: () => void; onDeleted: () => void }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function remove() {
    setPending(true)
    setError(null)
    try {
      await api(`${productsPath}${product.id}/`, { method: "DELETE", queueOffline: false })
      onDeleted()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Товар не удалён.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !pending) onClose() }}>
      <DialogContent>
        <DialogTitle>Удалить товар?</DialogTitle>
        <DialogDescription>«{product.name}» будет удалён из каталога.</DialogDescription>
        <div className="mt-4 space-y-3">
          <FormError message={error} />
          <div className="flex gap-2">
            <Button type="button" variant="outline" onClick={onClose} disabled={pending}>Отмена</Button>
            <Button type="button" onClick={() => void remove()} disabled={pending}>{pending ? "Удаляю…" : "Удалить товар"}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
