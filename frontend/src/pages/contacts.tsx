import { useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"

import { api, unwrap, useQuery, withQuery } from "../api.ts"
import {
  ChoiceSelect,
  Empty,
  Field,
  OrderFactLines,
  FormError,
  LoadError,
  Loading,
  PageHeader,
  RecordLink,
  Select,
  StatusText,
  TestMark,
  toneFor,
} from "../components/bits.tsx"
import { Button } from "../components/ui/button.tsx"
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.tsx"
import { Input } from "../components/ui/input.tsx"
import { Textarea } from "../components/ui/textarea.tsx"
import { formatDateTime } from "../format.ts"
import { menuFor, useMe, useMeta } from "../shell.tsx"
import type { CatalogItem, Company, Contact, Page } from "../types.ts"

export function ContactsPage() {
  const navigate = useNavigate()
  const me = useMe()
  const meta = useMeta()
  const [q, setQ] = useState("")
  const [applied, setApplied] = useState("")
  const query = useQuery<Page<Contact>>(withQuery("/api/contacts/", { q: applied }))
  const rows = query.data ? unwrap(query.data) : []
  const [open, setOpen] = useState(false)
  if (!menuFor(me).some((item) => item.id === "contacts")) {
    return <Empty title="Раздел закрыт" text="В этом кабинете нет вкладки «Контакты»." />
  }

  return (
    <div>
      <PageHeader
        title="Контакты"
        text="Карточка клиента хранит компанию, источник и историю обращений. Совпадение телефона карточки не объединяет."
        action={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => navigate("/companies")}>
              Компании
            </Button>
            <Button onClick={() => setOpen((value) => !value)}>Новый контакт</Button>
          </div>
        }
      />
      {open ? (
        <ContactForm
          choices={meta?.preferred_channels ?? []}
          onCreated={(id) => navigate(`/contacts/${id}`)}
        />
      ) : null}
      <form
        className="my-4 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          setApplied(q.trim())
        }}
      >
        <Input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Имя или телефон" />
        <Button type="submit" variant="outline">
          Найти
        </Button>
      </form>
      {query.loading ? <Loading /> : null}
      {query.error ? <LoadError message={query.error} onRetry={() => void query.reload()} /> : null}
      {!query.loading && rows.length === 0 ? <Empty title="Контактов нет" text="Добавьте контакт или создайте его из обращения." /> : null}
      <div className="space-y-2">
        {rows.map((contact) => (
          <RecordLink
            key={contact.id}
            to={`/contacts/${contact.id}`}
            title={contact.full_name || "Без имени"}
            meta={<TestMark on={contact.is_test} />}
            text={`${contact.phone || "Телефон не указан"} · ${contact.company?.name || "без компании"} · ${contact.source?.name || "источник не указан"}`}
          />
        ))}
      </div>
    </div>
  )
}

export function ContactPage() {
  const { id } = useParams()
  const contact = useQuery<Contact>(id ? `/api/contacts/${id}/` : null)
  const meta = useMeta()
  if (contact.loading) return <Loading />
  if (contact.error || !contact.data) return <LoadError message={contact.error || "Контакт не найден."} onRetry={() => void contact.reload()} />
  return <ContactEditor key={contact.data.id} contact={contact.data} choices={meta?.preferred_channels ?? []} onSaved={contact.setData} />
}

function ContactForm({
  choices,
  onCreated,
}: {
  choices: Array<{ value: string; label: string }>
  onCreated: (id: number) => void
}) {
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const companies = useQuery<Page<Company>>("/api/companies/")
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const [fullName, setFullName] = useState("")
  const [phone, setPhone] = useState("")
  const [extra, setExtra] = useState("")
  const [companyId, setCompanyId] = useState("")
  const [sourceId, setSourceId] = useState("")
  const [preferred, setPreferred] = useState(choices[0]?.value ?? "phone")
  const [isTest, setIsTest] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const companyRows = companies.data ? unwrap(companies.data) : []
  const sourceRows = sources.data ? unwrap(sources.data) : []

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const created = await api<Contact>("/api/contacts/", {
        body: {
          full_name: fullName,
          phone,
          extra_contacts: extra,
          company_id: companyId ? Number(companyId) : null,
          source_id: sourceId ? Number(sourceId) : null,
          preferred_channel: preferred,
          is_test: isTest,
        },
        idempotencyKey,
      })
      onCreated(created.id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Контакт не создан.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card className="mb-4">
      <CardContent className="grid gap-3 md:grid-cols-2">
        <Field label="ФИО">
          <Input value={fullName} onChange={(event) => setFullName(event.target.value)} />
        </Field>
        <Field label="Телефон">
          <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
        </Field>
        <Field label="Компания">
          <Select value={companyId} onChange={(event) => setCompanyId(event.target.value)}>
            <option value="">Без компании</option>
            {companyRows.map((company) => (
              <option key={company.id} value={company.id}>
                {company.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Источник">
          <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
            <option value="">Не указан</option>
            {sourceRows.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Дополнительные контакты">
          <Textarea value={extra} onChange={(event) => setExtra(event.target.value)} />
        </Field>
        <Field label="Как удобнее связаться">
          <ChoiceSelect value={preferred} choices={choices} onChange={setPreferred} />
        </Field>
        <label className="flex items-center gap-2 text-sm md:col-span-2">
          <input type="checkbox" checked={isTest} onChange={(event) => setIsTest(event.target.checked)} />
          Пометить как ТЕСТ
        </label>
        <div className="md:col-span-2 space-y-3">
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void submit()}>
            {pending ? "Сохраняю…" : "Создать контакт"}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function ContactEditor({
  contact,
  choices,
  onSaved,
}: {
  contact: Contact
  choices: Array<{ value: string; label: string }>
  onSaved: (contact: Contact) => void
}) {
  const companies = useQuery<Page<Company>>("/api/companies/")
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const [fullName, setFullName] = useState(contact.full_name)
  const [phone, setPhone] = useState(contact.phone)
  const [extra, setExtra] = useState(contact.extra_contacts)
  const [companyId, setCompanyId] = useState(contact.company ? String(contact.company.id) : "")
  const [sourceId, setSourceId] = useState(contact.source ? String(contact.source.id) : "")
  const [preferred, setPreferred] = useState(contact.preferred_channel)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const companyRows = companies.data ? unwrap(companies.data) : []
  const sourceRows = sources.data ? unwrap(sources.data) : []

  async function save() {
    setError(null)
    setPending(true)
    try {
      const updated = await api<Contact>(`/api/contacts/${contact.id}/`, {
        method: "PATCH",
        body: {
          full_name: fullName,
          ...(contact.phone_hidden ? {} : { phone, extra_contacts: extra }),
          company_id: companyId ? Number(companyId) : null,
          source_id: sourceId ? Number(sourceId) : null,
          preferred_channel: preferred,
        },
      })
      onSaved(updated)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Контакт не сохранён.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {fullName || "Контакт"} <TestMark on={contact.is_test} />
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="ФИО">
            <Input value={fullName} onChange={(event) => setFullName(event.target.value)} />
          </Field>
          <Field label="Телефон">
            {contact.phone_hidden ? (
              <p className="text-sm">Номер скрыт: заявку передал диспетчер.</p>
            ) : (
              <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
            )}
          </Field>
          <Field label="Компания">
            <Select value={companyId} onChange={(event) => setCompanyId(event.target.value)}>
              <option value="">Без компании</option>
              {companyRows.map((company) => (
                <option key={company.id} value={company.id}>
                  {company.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Источник">
            <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
              <option value="">Не указан</option>
              {sourceRows.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Дополнительные контакты">
            <Textarea value={extra} onChange={(event) => setExtra(event.target.value)} />
          </Field>
          <Field label="Как удобнее связаться">
            <ChoiceSelect value={preferred} choices={choices} onChange={setPreferred} />
          </Field>
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void save()}>
            {pending ? "Сохраняю…" : "Сохранить"}
          </Button>
        </CardContent>
      </Card>
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Заказы контакта</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {contact.linked_orders.length === 0 ? <p className="text-muted">В заказах пока не указан.</p> : null}
            {contact.linked_orders.map((order) => (
              <Link key={order.id} to={`/orders/${order.id}`} className="block rounded-lg border border-line px-3 py-2">
                <span className="flex items-center justify-between gap-2">
                  <span>
                    {order.number} · {order.role_label}
                  </span>
                  <StatusText label={order.stage_label} tone={toneFor(order.stage)} />
                </span>
                <OrderFactLines
                  fio={order.deceased_name || order.customer_name || ""}
                  phone={order.customer_phone}
                  phoneHidden={order.phone_hidden}
                  address={order.client_address}
                  morgue={order.morgue_name}
                  deliveryAt={order.delivery_at}
                  burialPlace={order.burial_place_name}
                  burialAt={order.burial_at}
                />
              </Link>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>История обращений</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <p className="text-muted">Обращения с тем же телефоном и сделки, где выбран этот клиент. Карточки сами не сливаются.</p>
            {contact.appeals.length === 0 ? <p className="text-muted">Обращений пока нет.</p> : null}
            {contact.appeals.map((appeal) => (
              <Link key={appeal.id} to={`/appeals/${appeal.id}`} className="block">
                <span className="underline">
                  {appeal.number} · {appeal.person_name || "без имени"} · {appeal.status_label}
                </span>
                <span className="block text-muted">{appeal.source?.name || "Источник не указан"}</span>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

export function CompaniesPage() {
  const navigate = useNavigate()
  const [q, setQ] = useState("")
  const [applied, setApplied] = useState("")
  const [open, setOpen] = useState(false)
  const query = useQuery<Page<Company>>(withQuery("/api/companies/", { q: applied }))
  const rows = query.data ? unwrap(query.data) : []
  return (
    <div>
      <PageHeader
        title="Компании"
        text="Организация клиента. В карточке видны её люди и обращения."
        action={<Button onClick={() => setOpen((value) => !value)}>Новая компания</Button>}
      />
      {open ? <CompanyForm onCreated={(id) => navigate(`/companies/${id}`)} /> : null}
      <form
        className="my-4 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          setApplied(q.trim())
        }}
      >
        <Input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Название или телефон" />
        <Button type="submit" variant="outline">
          Найти
        </Button>
      </form>
      {query.loading ? <Loading /> : null}
      {query.error ? <LoadError message={query.error} onRetry={() => void query.reload()} /> : null}
      {!query.loading && rows.length === 0 ? <Empty title="Компаний нет" text="Добавьте компанию, если клиент обращается от организации." /> : null}
      <div className="space-y-2">
        {rows.map((company) => (
          <RecordLink
            key={company.id}
            to={`/companies/${company.id}`}
            title={company.name}
            meta={<TestMark on={company.is_test} />}
            text={`${company.phone || "Телефон не указан"} · ${company.source?.name || "источник не указан"}`}
          />
        ))}
      </div>
    </div>
  )
}

function CompanyForm({ onCreated }: { onCreated: (id: number) => void }) {
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [])
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  const sourceRows = sources.data ? unwrap(sources.data) : []
  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [note, setNote] = useState("")
  const [sourceId, setSourceId] = useState("")
  const [isTest, setIsTest] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    setError(null)
    setPending(true)
    try {
      const created = await api<Company>("/api/companies/", {
        body: {
          name,
          phone,
          note,
          source_id: sourceId ? Number(sourceId) : null,
          is_test: isTest,
        },
        idempotencyKey,
      })
      onCreated(created.id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Компания не создана.")
    } finally {
      setPending(false)
    }
  }

  return (
    <Card className="mb-4">
      <CardContent className="grid gap-3 md:grid-cols-2">
        <Field label="Название">
          <Input value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Телефон">
          <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
        </Field>
        <Field label="Источник">
          <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
            <option value="">Не указан</option>
            {sourceRows.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Заметка">
          <Textarea value={note} onChange={(event) => setNote(event.target.value)} />
        </Field>
        <label className="flex items-center gap-2 text-sm md:col-span-2">
          <input type="checkbox" checked={isTest} onChange={(event) => setIsTest(event.target.checked)} />
          Пометить как ТЕСТ
        </label>
        <div className="md:col-span-2 space-y-3">
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void submit()}>
            {pending ? "Сохраняю…" : "Создать компанию"}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

export function CompanyPage() {
  const { id } = useParams()
  const company = useQuery<Company>(id ? `/api/companies/${id}/` : null)
  const sources = useQuery<Page<CatalogItem>>("/api/directories/sources/")
  if (company.loading) return <Loading />
  if (company.error || !company.data) {
    return <LoadError message={company.error || "Компания не найдена."} onRetry={() => void company.reload()} />
  }
  return (
    <CompanyEditor
      key={company.data.id}
      company={company.data}
      sources={sources.data ? unwrap(sources.data) : []}
      onSaved={company.setData}
    />
  )
}

function CompanyEditor({
  company,
  sources,
  onSaved,
}: {
  company: Company
  sources: CatalogItem[]
  onSaved: (company: Company) => void
}) {
  const [name, setName] = useState(company.name)
  const [phone, setPhone] = useState(company.phone)
  const [note, setNote] = useState(company.note)
  const [sourceId, setSourceId] = useState(company.source ? String(company.source.id) : "")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function save() {
    setError(null)
    setPending(true)
    try {
      const updated = await api<Company>(`/api/companies/${company.id}/`, {
        method: "PATCH",
        body: { name, phone, note, source_id: sourceId ? Number(sourceId) : null },
      })
      onSaved(updated)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Компания не сохранена.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {name || "Компания"} <TestMark on={company.is_test} />
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="Название">
            <Input value={name} onChange={(event) => setName(event.target.value)} />
          </Field>
          <Field label="Телефон">
            <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
          </Field>
          <Field label="Источник">
            <Select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
              <option value="">Не указан</option>
              {sources.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Заметка">
            <Textarea value={note} onChange={(event) => setNote(event.target.value)} />
          </Field>
          <FormError message={error} />
          <Button disabled={pending} onClick={() => void save()}>
            {pending ? "Сохраняю…" : "Сохранить"}
          </Button>
        </CardContent>
      </Card>
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Люди</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {company.contacts.length === 0 ? <p className="text-muted">Контактов компании пока нет.</p> : null}
            {company.contacts.map((person) => (
              <Link key={person.id} to={`/contacts/${person.id}`} className="block underline">
                {person.full_name || "Без имени"} · {person.phone || "телефон не указан"}
              </Link>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>История обращений</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {company.appeals.length === 0 ? <p className="text-muted">Обращений пока нет.</p> : null}
            {company.appeals.map((appeal) => (
              <Link key={appeal.id} to={`/appeals/${appeal.id}`} className="block">
                <span className="underline">
                  {appeal.number} · {appeal.person_name || "без имени"} · {appeal.status_label}
                </span>
                <span className="block text-muted">
                  {appeal.source?.name || "Источник не указан"} · {formatDateTime(appeal.created_at)}
                </span>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
