import { useEffect, useState, type ReactNode } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"

import { api, setToken, unwrap, useQuery } from "../api.ts"
import { CatalogDescription, FormError, FormSaved, LoadError, Loading } from "../components/bits.tsx"
import { formatDateTime, formatDay, formatMoney } from "../format.ts"
import { useMe } from "../shell.tsx"
import type { CatalogItem, Notice, OrderDetail, OrderListItem, Page, PlaceLists } from "../types.ts"

type SectionGroup = { id: number; name: string }
type Section = { id: number; name: string; sort_order: number; groups?: SectionGroup[] }
type Screen = "home" | "goods" | "history" | "appeal" | "cart" | "stock" | "services" | "checkout"
type CartLine = {
  key: string
  kind: "product" | "service"
  productId?: number
  name: string
  sku?: string
  price: number | string
  quantity: number
  image?: string
  color?: string
  length?: string
  size?: string
  height?: string
  inscription?: string
}

const CART_STORAGE = "ritual.agent.cart"

function loadCart(): CartLine[] {
  try {
    const raw = JSON.parse(sessionStorage.getItem(CART_STORAGE) || "[]") as CartLine[]
    if (!Array.isArray(raw)) return []
    return raw.filter((line) => line && typeof line.key === "string" && typeof line.name === "string" && line.quantity > 0)
  } catch {
    return []
  }
}

function saveCart(lines: CartLine[]) {
  sessionStorage.setItem(CART_STORAGE, JSON.stringify(lines))
}

type ServiceItem = { name: string; price: number | string; includes?: string[]; perKm?: boolean }

const KM_SERVICE = "Перевозка транспортом за пределами КАД"

const serviceGroups: Array<{ title: string; items: ServiceItem[] }> = [
  {
    title: "Транспортные услуги",
    items: [
      { name: "Доставка похоронных принадлежностей в морг", price: 3700 },
      { name: "Доставка похоронных принадлежностей в морг в день заказа", price: 5500 },
      { name: "Маршрут 1Е (морг Екатерининский 10 — крематорий)", price: 10000 },
      { name: "Маршрут 1 (морг — кладбище/крематорий)", price: 15000 },
      { name: "Маршрут 2 (морг — церковь — кладбище/крематорий)", price: 20000 },
      { name: "Маршрут 2 П8 (морг — П8 — крематорий)", price: 18000 },
      { name: "Маршрут 3 (морг — церковь — кладбище/крематорий — обратно)", price: 23000 },
      { name: "Маршрут ВИП (не более 4 точек по маршруту)", price: 30000 },
      { name: "Маршрут 200 (карго терминал Пулково — морг)", price: 15000 },
      { name: "Выезд за КАД", price: 3000 },
      { name: KM_SERVICE, price: 75, perKm: true },
      { name: "Пассажирский транспорт до 18 мест (в пределах КАД)", price: 18000 },
    ],
  },
  {
    title: "Бригады сопровождения",
    items: [
      { name: "Погрузочно-разгрузочные работы Стандарт+ 4 чел.", price: 18000 },
      { name: "Погрузочно-разгрузочные работы Стандарт+ 6 чел.", price: 24000 },
      { name: "Погрузочно-разгрузочные работы ВИП 4 чел.", price: 24000 },
      { name: "Погрузочно-разгрузочные работы ВИП 6 чел.", price: 36000 },
    ],
  },
  {
    title: "Агентские услуги",
    items: [
      {
        name: "Организация захоронения урны",
        price: 5500,
      },
      {
        name: "Получение и доставка урны",
        price: 3500,
        includes: [
          "получение урны в крематории",
          "хранение урны в оборудованном хранилище бессрочно",
          "доставка урны по согласованному адресу в пределах КАД",
        ],
      },
      {
        name: "Агентские услуги по сопровождению груза 200",
        price: 10000,
        includes: [
          "сбор необходимого пакета документов",
          "встреча/отправка в грузовом терминале аэропорта",
          "встреча/отправка катафалка-рефрижератора",
        ],
      },
      {
        name: "Услуги по погребению. Пакет №1",
        price: 4000,
        includes: [
          "оформление катафального транспорта",
          "оформление ритуальных принадлежностей",
          "консультация специалиста по вопросом связанным с организацией",
        ],
      },
      {
        name: "Услуги по погребению. Пакет №2",
        price: 7000,
        includes: [
          "оформление катафального транспорта",
          "оформление ритуальных принадлежностей",
          "консультация специалиста по вопросам связанных с организацией 24/7",
          "получение гербового свидетельства в органах ЗАГС",
          "оплата услуг крематория/кладбища (без учета стоимости услуг кладбища/крематория)",
        ],
      },
      {
        name: "Услуги по погребению. Пакет №3",
        price: 15000,
        includes: [
          "оформление катафального транспорта",
          "оформление ритуальных принадлежностей",
          "консультация специалиста по вопросам связанных с организацией 24/7",
          "получение медицинского свидетельства в морге",
          "получение гербового свидетельства в органах ЗАГС",
          "оплата услуг крематория (без учета стоимости услуг крематория)",
          "сдача одежды в морг накануне для прощания",
          "оплата услуг морга (без учета стоимости подготовки)",
        ],
      },
      {
        name: "Услуги по погребению. Пакет №4",
        price: 22000,
        includes: [
          "оформление катафального транспорта",
          "оформление ритуальных принадлежностей",
          "консультация специалиста по вопросам связанных с организацией 24/7",
          "получение медицинского свидетельства в морге",
          "получение гербового свидетельства в органах ЗАГС",
          "оплата услуг кладбища (без учета стоимости услуг кладбища)",
          "сдача одежды в морг накануне для прощания",
          "оплата услуг морга (без учета стоимости подготовки)",
          "контроль за выдачей тела умершего в морге",
          "контроль за проведением захоронения",
        ],
      },
      {
        name: "Услуги по погребению. Пакет №5",
        price: 35000,
        includes: [
          "оформление катафального транспорта",
          "оформление ритуальных принадлежностей",
          "консультация специалиста по вопросам связанных с организацией 24/7",
          "получение медицинского свидетельства в морге",
          "получение гербового свидетельства в органах ЗАГС",
          "оплата услуг крематория/кладбища (без учета стоимости услуг кладбища/крематория)",
          "сдача одежды в морг накануне для прощания",
          "оплата услуг морга (без учета стоимости подготовки)",
          "контроль за выдачей тела умершего в морге, без присутствия родственников",
          "контроль за проведением захоронения/кремации",
          "контроль за проведением прощания в церкви/мечети/прощального зала/синагоги",
          "организация бригады сопровождения",
          "организация поминок",
          "организация и оформление религиозного обряда",
          "получение урны в крематории",
          "доставка урны по согласованному адресу с заказчиком в пределах КАД",
        ],
      },
      {
        name: "Услуги по погребению. Пакет ВИП",
        price: 50000,
      },
    ],
  },
]

function servicePrice(price: number | string) {
  if (typeof price === "string") return price
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(price)} ₽`
}

function moneyRank(value?: string | number | null) {
  const number = Number(value)
  return Number.isFinite(number) ? number : -1
}

function pricedOptions(rows?: Array<{ name: string; price: string }>) {
  return [...(rows || [])].sort((left, right) => moneyRank(right.price) - moneyRank(left.price) || left.name.localeCompare(right.name, "ru"))
}

function shownPrice(item: CatalogItem) {
  const sizes = item.options?.sizes || []
  const heights = item.options?.heights || []
  return sizes.find((row) => row.name === "Стандарт")?.price || sizes[0]?.price || heights[0]?.price || item.default_price
}

function priceRank(item: CatalogItem) {
  return moneyRank(shownPrice(item))
}

const sectionsOrder = [
  "Гробы",
  "Кресты на могилу",
  "Урны для праха",
  "Венки ритуальные",
  "Аксессуары и фоторамки",
  "Венки из живых цветов",
  "Одежда ритуальная",
  "Текстиль в гроб",
  "Фурнитура",
]

function stamp(value?: string | null) {
  if (!value) return "—"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "—"
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date)
}

function canOpen(order: OrderListItem) {
  return order.stage !== "completed" && order.stage !== "cancelled"
}

function Mark() {
  return <img src="/brand-mark.png" alt="" width={36} height={36} className="h-9 w-9 rounded-md bg-white object-contain" />
}

function CoffinArt() {
  return (
    <svg width="132" height="78" viewBox="0 0 132 78" aria-hidden>
      <path d="M22 34 46 16h58l16 18-8 34H30Z" fill="#fff" />
      <path d="M120 34 112 68h-8l8-34Z" fill="#ececec" />
      <path d="M46 16h58l-6 10H52Z" fill="#f4f4f4" />
      <rect x="48" y="42" width="16" height="4" rx="2" fill="#e4c56b" />
      <rect x="72" y="42" width="16" height="4" rx="2" fill="#e4c56b" />
      <rect x="96" y="42" width="12" height="4" rx="2" fill="#e4c56b" />
      <circle cx="70" cy="20" r="7" fill="#f4b7c6" />
      <circle cx="82" cy="16" r="6.5" fill="#fff" />
      <circle cx="60" cy="16" r="6" fill="#e98aa0" />
      <circle cx="76" cy="10" r="5" fill="#f8d5de" />
      <circle cx="88" cy="22" r="4" fill="#7faf63" />
      <path d="M74 24v7" stroke="#6f9a58" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

function BoxesArt() {
  return (
    <svg width="118" height="78" viewBox="0 0 118 78" aria-hidden>
      <path d="M14 46 42 34h58L72 46Z" fill="#f3d7a2" />
      <path d="M14 46v20l28 12V58Z" fill="#e2b56c" />
      <path d="M42 58v20l58-12V46Z" fill="#c99645" />
      <path d="M42 34v12" stroke="#c99645" strokeWidth="1.2" />
      <path d="M30 28 52 18h40L70 28Z" fill="#f7e2b8" />
      <path d="M30 28v16l22 10V38Z" fill="#e8c184" />
      <path d="M52 38v16l40-10V18Z" fill="#d7a85a" />
      <path d="M58 14 74 6h28L86 14Z" fill="#fff4dc" />
      <path d="M58 14v12l16 8V22Z" fill="#f0d7a4" />
      <path d="M74 22v12l28-8V6Z" fill="#e2c07a" />
    </svg>
  )
}

function SheetArt() {
  return (
    <svg width="92" height="78" viewBox="0 0 92 78" aria-hidden>
      <rect x="18" y="8" width="56" height="62" rx="6" fill="#fff" />
      <path d="M30 24h32M30 36h32M30 48h20" stroke="#e15b56" strokeWidth="4" strokeLinecap="round" />
    </svg>
  )
}

function TruckArt() {
  return (
    <svg width="146" height="72" viewBox="0 0 146 72" aria-hidden>
      <rect x="6" y="16" width="78" height="36" rx="3" fill="#fff" />
      <path d="M84 28h30l16 16v8H84Z" fill="#fff" />
      <path d="M104 30h8l12 12h-20Z" fill="#d5e6f6" />
      <rect x="16" y="24" width="24" height="12" rx="1" fill="#f2f2f2" />
      <circle cx="32" cy="56" r="9" fill="#3d3d3d" />
      <circle cx="32" cy="56" r="4" fill="#ececec" />
      <circle cx="112" cy="56" r="9" fill="#3d3d3d" />
      <circle cx="112" cy="56" r="4" fill="#ececec" />
    </svg>
  )
}

const tileArt = [
  ["Гробы", "/catalog/tiles/groby.png"],
  ["Кресты", "/catalog/tiles/kresty.png"],
  ["Урны", "/catalog/tiles/urny.png"],
  ["Венки ритуальные", "/catalog/tiles/venki.png"],
  ["Аксессуары", "/catalog/tiles/aksessuary.png"],
  ["Венки из", "/catalog/tiles/cvety.png"],
  ["Одежда", "/catalog/tiles/odezhda.png"],
  ["Текстиль", "/catalog/tiles/tekstil.png"],
  ["Фурнитура", "/catalog/tiles/furnitura.png"],
] as const

function CategoryArt({ name }: { name: string }) {
  const src = tileArt.find(([prefix]) => name.startsWith(prefix))?.[1]
  if (!src) return null
  return <img src={src} alt="" className="h-32 w-full object-contain" />
}

function AgentFrame({
  title,
  home,
  screen,
  onBack,
  onScreen,
  compactBack,
  cartCount,
  children,
}: {
  title?: string
  home?: boolean
  screen: Screen
  onBack: () => void
  onScreen: (screen: Screen) => void
  compactBack?: boolean
  cartCount?: number
  children: ReactNode
}) {
  const me = useMe()
  const notices = useQuery<{ unread: number; items: Notice[] }>("/api/notifications/")
  const agentLabel = me?.name || me?.username || "агент"
  const positions = cartCount ?? loadCart().length
  return (
    <div className="mx-auto flex min-h-screen w-full max-w-[920px] flex-col bg-[#f3f0e8] text-[#2b2b2b]">
      <header className="sticky top-0 z-20 grid grid-cols-[auto_1fr_auto] items-center gap-2 bg-[#111] px-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3 text-white">
        {home ? (
          <Mark />
        ) : (
          <button
            type="button"
            className={compactBack ? "rounded-md bg-white/15 px-2 py-1 text-xs" : "px-1 text-2xl leading-none"}
            onClick={onBack}
          >
            {compactBack ? "Назад" : "‹"}
          </button>
        )}
        <h1 className="truncate text-center text-[17px] font-medium">{title || ""}</h1>
        <span className="max-w-[9rem] truncate text-right text-[13px]">Агент: {agentLabel}</span>
      </header>
      {notices.data?.unread ? (
        <div className="bg-[#fff8e8] px-4 py-1.5 text-xs text-[#6d5b32]">
          <p>Уведомления: {notices.data.unread}</p>
          {notices.data.items.map((item) => (
            <p key={item.id} className="mt-1 flex flex-wrap items-baseline gap-x-2">
              <span>{item.text}</span>
              <button
                type="button"
                className="min-h-9 px-2 underline"
                onClick={() =>
                  void api("/api/notifications/", { method: "POST", body: { id: item.id } }).then(() => notices.reload())
                }
              >
                Прочитано
              </button>
            </p>
          ))}
        </div>
      ) : null}
      <div className="flex-1 px-3 pt-3 pb-[calc(6rem+env(safe-area-inset-bottom))]">{children}</div>
      <nav className="fixed bottom-0 left-1/2 z-20 grid w-full max-w-[920px] -translate-x-1/2 grid-cols-4 border-t border-[#ece7df] bg-white px-1 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
        {(
          [
            ["home", "Главная", "home"],
            ["goods", "Каталог", "catalog"],
            ["cart", "Корзина", "cart"],
            ["stock", "Обновить остатки", "refresh"],
          ] as const
        ).map(([id, label, icon]) => {
            const active = id !== "stock" && (screen === id || (screen === "checkout" && id === "cart"))
          return (
            <button
              key={id}
              type="button"
              className={`flex flex-col items-center gap-0.5 text-[11px] ${active ? "text-[#e0453c]" : "text-[#8a8a8a]"}`}
              onClick={() => {
                if (id === "stock") {
                  window.location.reload()
                  return
                }
                onScreen(id)
              }}
            >
              <span className="relative inline-flex">
                <NavGlyph name={icon} />
                {id === "cart" && positions > 0 ? (
                  <span className="absolute bottom-0 right-0 translate-x-1/2 text-[10px] font-semibold leading-none text-[#e0453c]">
                    {positions}
                  </span>
                ) : null}
              </span>
              {label}
            </button>
          )
        })}
      </nav>
    </div>
  )
}

function NavGlyph({ name }: { name: "home" | "catalog" | "cart" | "refresh" }) {
  const stroke = "currentColor"
  if (name === "home") {
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
        <path d="M4 10.5 11 4l7 6.5V18H4v-7.5z" fill="none" stroke={stroke} strokeWidth="1.6" />
      </svg>
    )
  }
  if (name === "catalog") {
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
        <path d="M5 6h12M5 11h12M5 16h12" stroke={stroke} strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    )
  }
  if (name === "cart") {
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
        <path d="M4 6h2l2 9h8l2-6H7" fill="none" stroke={stroke} strokeWidth="1.6" strokeLinejoin="round" />
        <circle cx="9" cy="17.5" r="1.1" fill={stroke} />
        <circle cx="15" cy="17.5" r="1.1" fill={stroke} />
      </svg>
    )
  }
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
      <path d="M16 6a6 6 0 1 0 1.2 3.5" fill="none" stroke={stroke} strokeWidth="1.6" />
      <path d="M16 3v4h-4" fill="none" stroke={stroke} strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  )
}

export function AgentDesk() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const requested = params.get("screen")
  const screen: Screen =
    requested === "goods" ||
    requested === "history" ||
    requested === "appeal" ||
    requested === "cart" ||
    requested === "services" ||
    requested === "checkout"
      ? requested
      : "home"
  const sectionParam = params.get("section")
  const productParam = params.get("product")
  const [cart, setCart] = useState<CartLine[]>(() => loadCart())
  const [orderSent, setOrderSent] = useState(false)

  function updateCart(next: CartLine[]) {
    saveCart(next)
    setCart(next)
  }

  function addToCart(item: Omit<CartLine, "quantity"> & { quantity?: number }) {
    const add = item.quantity && item.quantity > 0 ? item.quantity : 1
    const rest = { ...item }
    delete rest.quantity
    const next = cart.some((line) => line.key === rest.key)
      ? cart.map((line) => (line.key === rest.key ? { ...line, quantity: line.quantity + add } : line))
      : [...cart, { ...rest, quantity: add }]
    updateCart(next)
  }

  function open(next: Screen, section?: string, product?: string) {
    setOrderSent(false)
    const search = new URLSearchParams()
    if (next !== "home") search.set("screen", next)
    if (section) search.set("section", section)
    if (product) search.set("product", product)
    setParams(search, { replace: false })
  }

  async function logout() {
    try {
      await api("/api/auth/logout/", { method: "POST", body: {} })
    } finally {
      setToken(null)
      navigate("/login", { replace: true })
    }
  }

  const title =
    screen === "goods"
      ? "Каталог"
      : screen === "history"
        ? "История заказов"
        : screen === "appeal"
          ? "Новая заявка"
        : screen === "cart"
          ? "Корзина"
          : screen === "checkout"
            ? orderSent
              ? "Заказ отправлен"
              : "Оформление заказа"
            : screen === "services"
              ? "Услуги"
              : undefined

  return (
    <AgentFrame
      title={title}
      home={screen === "home"}
      screen={screen}
      compactBack={screen === "services"}
      onBack={() => {
        if (screen === "checkout") open(orderSent ? "history" : "cart")
        else if (screen === "goods" && productParam) open("goods", sectionParam ?? undefined)
        else if (screen === "goods" && sectionParam) open("goods")
        else open("home")
      }}
      onScreen={(next) => open(next)}
      cartCount={cart.length}
    >
      {screen === "home" ? <HomeTiles onOpen={open} onLogout={() => void logout()} /> : null}
      {screen === "services" ? <ServicesList onAdd={addToCart} /> : null}
      {screen === "goods" ? (
        <GoodsCatalog
          sectionId={sectionParam}
          productId={productParam}
          onSection={(id) => open("goods", id)}
          onProduct={(id) => open("goods", sectionParam ?? undefined, id)}
          onBack={() => open("goods")}
          onAdd={addToCart}
        />
      ) : null}
      {screen === "history" ? <OrderHistory /> : null}
      {screen === "appeal" ? <NewAppealScreen /> : null}
      {screen === "cart" ? <CartScreen lines={cart} onChange={updateCart} onCheckout={() => open("checkout")} /> : null}
      {screen === "checkout" ? (
        <CheckoutScreen
          lines={cart}
          onChange={updateCart}
          onDone={() => open("history")}
          onSent={() => setOrderSent(true)}
        />
      ) : null}
    </AgentFrame>
  )
}

function HomeTiles({ onOpen, onLogout }: { onOpen: (screen: Screen) => void; onLogout: () => void }) {
  return (
    <div className="space-y-4">
      <div className="space-y-3">
        <Strip label="Товары" art={<CoffinArt />} onClick={() => onOpen("goods")} />
        <Strip label="Услуги" art={<TruckArt />} onClick={() => onOpen("services")} />
        <Strip label="История заказов" art={<BoxesArt />} onClick={() => onOpen("history")} />
        <Strip label="Новая заявка" art={<SheetArt />} onClick={() => onOpen("appeal")} />
      </div>
      <div className="overflow-hidden rounded-2xl bg-white shadow-[0_1px_4px_rgba(0,0,0,0.06)]">
        <div className="flex items-center gap-2 px-4 py-3 text-sm">
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
            <path d="M3 3h7l3 3v7H3V3z" fill="#e0453c" />
          </svg>
          Кабинет агента
        </div>
        <div className="mx-3 mb-3 flex items-start gap-2 rounded-md bg-[#e5f6ea] px-3 py-2 text-sm text-[#1d7a42]">
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="mt-0.5 shrink-0">
            <circle cx="8" cy="8" r="7" fill="none" stroke="#1d7a42" strokeWidth="1.4" />
            <path d="M4.5 8.2 7 10.5 11.5 5.5" fill="none" stroke="#1d7a42" strokeWidth="1.4" />
          </svg>
          Товары и поля формы меняются до кнопки «Оформить заказ». Дальше правка уходит запросом директору.
        </div>
      </div>
      <button type="button" className="text-sm text-[#8a8a8a] underline" onClick={onLogout}>
        Выйти
      </button>
    </div>
  )
}

function ServicesList({ onAdd }: { onAdd: (item: Omit<CartLine, "quantity"> & { quantity?: number }) => void | Promise<void> }) {
  const [section, setSection] = useState<string | null>(null)
  const [openName, setOpenName] = useState<string | null>(null)
  const [km, setKm] = useState("")
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const group = serviceGroups.find((item) => item.title === section) ?? null
  if (!group) {
    return (
      <div className="space-y-3">
        {serviceGroups.map((item) => (
          <button
            key={item.title}
            type="button"
            className="flex w-full items-center justify-between rounded-2xl bg-white px-4 py-4 text-left shadow-[0_1px_4px_rgba(0,0,0,0.05)]"
            onClick={() => {
              setSection(item.title)
              setOpenName(null)
              setError(null)
            }}
          >
            <span className="text-base font-medium">{item.title}</span>
            <span className="text-sm text-[#8a8a8a]">{item.items.length}</span>
          </button>
        ))}
      </div>
    )
  }
  return (
    <div className="space-y-3">
      <button type="button" className="text-sm text-[#666] underline" onClick={() => setSection(null)}>
        Все разделы услуг
      </button>
      <h2 className="text-2xl font-medium">{group.title}</h2>
      <FormSaved message={notice} />
      <FormError message={error} />
      {group.items.map((item) => {
        const opened = openName === item.name
        const kilometres = Number(km.replace(",", "."))
        const kmReady = item.perKm && Number.isFinite(kilometres) && kilometres > 0
        const kmSum = kmReady && typeof item.price === "number" ? item.price * kilometres : 0
        return (
          <div key={item.name} className="rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
            <button type="button" className="w-full text-left" onClick={() => setOpenName(opened ? null : item.name)}>
              <span className="flex items-start justify-between gap-3">
                <span className="text-[15px]">{item.name}</span>
                <span className="shrink-0 text-[15px]">{item.perKm ? "75 ₽/км" : servicePrice(item.price)}</span>
              </span>
            </button>
            {opened && item.includes ? (
              <div className="mt-2 space-y-1 text-sm text-[#666]">
                {item.includes.map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </div>
            ) : null}
            {item.perKm ? (
              <label className="mt-3 block text-sm">
                <span className="text-[#666]">Километры</span>
                <input
                  value={km}
                  inputMode="decimal"
                  onChange={(event) => setKm(event.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#e4e4e4] px-3 py-2 text-sm"
                />
                <span className="mt-1 block font-medium text-[#111]">
                  {kmReady ? `${formatMoney(String(kmSum))} ₽` : "Укажите километры, сумма посчитается как 75 ₽ × км"}
                </span>
              </label>
            ) : null}
            <button
              type="button"
              className="mt-3 rounded-xl bg-[#111] px-3 py-2 text-sm text-white disabled:opacity-50"
              disabled={Boolean(item.perKm) && !kmReady}
              onClick={() => {
                setError(null)
                void Promise.resolve(
                  onAdd({
                    key: `service:${item.name}`,
                    kind: "service",
                    name: item.name,
                    price: item.price,
                    quantity: item.perKm ? kilometres : undefined,
                  }),
                )
                  .then(() => setNotice(`В корзине: ${item.name}`))
                  .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Не добавилось"))
              }}
            >
              В корзину
            </button>
          </div>
        )
      })}
    </div>
  )
}

function Strip({ label, art, onClick }: { label: string; art: ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-[108px] w-full items-center justify-between gap-3 overflow-hidden rounded-2xl bg-[#e15b56] px-5 py-3 text-left text-white shadow-[0_1px_3px_rgba(0,0,0,0.12)]"
    >
      <span className="max-w-[11rem] text-[22px] leading-tight font-medium">{label}</span>
      <span className="shrink-0">{art}</span>
    </button>
  )
}

function GoodsCatalog({
  sectionId,
  productId,
  onSection,
  onProduct,
  onBack,
  onAdd,
}: {
  sectionId: string | null
  productId: string | null
  onSection: (id: string) => void
  onProduct: (id: string) => void
  onBack: () => void
  onAdd: (item: Omit<CartLine, "quantity">) => void | Promise<void>
}) {
  const sections = useQuery<Page<Section>>("/api/directories/sections/?filled=1")
  const products = useQuery<Page<CatalogItem>>(sectionId ? "/api/directories/products/" : null)
  const rows = sections.data ? unwrap(sections.data) : []
  const ordered = [...rows].sort((a, b) => sectionsOrder.indexOf(a.name) - sectionsOrder.indexOf(b.name) || a.sort_order - b.sort_order)
  const current = ordered.find((item) => String(item.id) === sectionId) ?? null
  const goods = (products.data ? unwrap(products.data) : []).filter((item) => String(item.section) === sectionId)
  if (current) {
    return (
      <SectionGoods
        section={current}
        goods={goods}
        productId={productId}
        loading={products.loading}
        error={products.error}
        onRetry={() => void products.reload()}
        onBack={onBack}
        onClose={() => onSection(String(current.id))}
        onProduct={onProduct}
        onAdd={onAdd}
      />
    )
  }
  return (
    <div>
      {sections.loading ? <Loading /> : null}
      {sections.error ? <LoadError message={sections.error} onRetry={() => void sections.reload()} /> : null}
      <div className="grid grid-cols-3 gap-3">
        {ordered.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onSection(String(item.id))}
            className="flex min-h-44 flex-col rounded-2xl bg-white px-2 pt-3 pb-3 shadow-[0_1px_4px_rgba(0,0,0,0.06)]"
          >
            <span className="flex flex-1 items-center justify-center">
              <CategoryArt name={item.name} />
            </span>
            <span className="mt-2 text-center text-[13px] leading-tight text-[#4a4a4a]">{item.name}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function SectionGoods({
  section,
  goods,
  productId,
  loading,
  error,
  onRetry,
  onBack,
  onClose,
  onProduct,
  onAdd,
}: {
  section: Section
  goods: CatalogItem[]
  productId: string | null
  loading: boolean
  error: string | null
  onRetry: () => void
  onBack: () => void
  onClose: () => void
  onProduct: (id: string) => void
  onAdd: (item: Omit<CartLine, "quantity">) => void | Promise<void>
}) {
  const groups = section.groups ?? []
  const [open, setOpen] = useState(groups.length > 0)
  const [groupId, setGroupId] = useState<number | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const chosen = groups.find((item) => item.id === groupId) ?? null
  const visible = (chosen ? goods.filter((item) => item.group === chosen.id) : goods)
    .slice()
    .sort((left, right) => priceRank(right) - priceRank(left) || left.name.localeCompare(right.name, "ru"))
  const opened = productId ? goods.find((item) => String(item.id) === productId) ?? null : null
  if (productId) {
    return (
      <div className="space-y-3">
        <button type="button" className="text-sm text-[#666] underline" onClick={onClose}>
          К списку
        </button>
        {loading ? <Loading /> : null}
        {error ? <LoadError message={error} onRetry={onRetry} /> : null}
        {!loading && !opened ? <PlainNote title="Товар не найден" text="Вернитесь к списку раздела." /> : null}
        {opened ? <CatalogProductCard item={opened} onAdd={onAdd} onNotice={setNotice} /> : null}
        <FormSaved message={notice} />
      </div>
    )
  }
  return (
    <div className="space-y-3">
      <button type="button" className="text-sm text-[#666] underline" onClick={onBack}>
        Все разделы
      </button>
      <h2 className="text-2xl font-medium">{section.name}</h2>
      {groups.length ? (
        <div className="overflow-hidden rounded-xl border border-[#d7d2c6] bg-white">
          <button
            type="button"
            aria-expanded={open}
            className="flex w-full items-center justify-between bg-[#f7f4ee] px-4 py-3 text-left"
            onClick={() => setOpen((value) => !value)}
          >
            <span>{chosen?.name || "Выберите категорию"}</span>
            <span aria-hidden>{open ? "⌃" : "⌄"}</span>
          </button>
          {open ? (
            <div className="divide-y divide-[#eeeae2]">
              {groups.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`block w-full px-4 py-3 text-left ${item.id === groupId ? "bg-[#f3f0e8]" : ""}`}
                  onClick={() => {
                    setGroupId(item.id)
                    setOpen(false)
                  }}
                >
                  {item.name}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
      {loading ? <Loading /> : null}
      {error ? <LoadError message={error} onRetry={onRetry} /> : null}
      {!loading && chosen && visible.length === 0 ? (
        <PlainNote title="В категории пока нет позиций" text="Состав и цены задаёт администратор-логист." />
      ) : null}
      {!loading && !chosen && groups.length === 0 && goods.length === 0 ? (
        <PlainNote title="В разделе пока нет позиций" text="Состав и цены задаёт администратор-логист." />
      ) : null}
      <FormSaved message={notice} />
      {(chosen || groups.length === 0 ? visible : []).map((item) => {
        const price = shownPrice(item)
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onProduct(String(item.id))}
            className="flex w-full items-center gap-3 overflow-hidden rounded-2xl bg-white p-3 text-left shadow-[0_1px_4px_rgba(0,0,0,0.05)]"
          >
            {item.image ? (
              <img src={item.image} alt="" className="size-16 shrink-0 rounded-lg bg-white object-contain" />
            ) : (
              <span className="flex size-16 shrink-0 items-center justify-center rounded-lg border border-[#e4e0d6] bg-[#f7f4ee] text-center text-[10px] leading-tight text-[#8a8a8a]">Нет фото</span>
            )}
            <span className="min-w-0 grow">
              {item.sku ? <span className="block text-xs text-[#8a8a8a]">Артикул: {item.sku}</span> : null}
              <span className="block font-medium">{item.name}</span>
              {item.options?.crematorium ? (
                <span className="mt-1 inline-block rounded-full bg-[#e7f2ea] px-2 py-0.5 text-xs text-[#1d6b3a]">Подходит в крематорий</span>
              ) : null}
              <CatalogDescription text={item.options?.description} compact />
              <span className="mt-1 block text-base font-semibold text-[#111]">
                {price ? `${formatMoney(price)} ₽` : "Цена не указана"}
                {item.unit ? ` · ${item.unit}` : ""}
              </span>
            </span>
          </button>
        )
      })}
    </div>
  )
}

function OptionChip({ label, on, onPick }: { label: string; on: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      className={`rounded-xl border px-3 py-2 text-sm ${on ? "border-[#b7d4ef] bg-[#e7f2fb] text-[#1d4e89]" : "border-[#d7d2c6] bg-white"}`}
      onClick={onPick}
    >
      {label}
    </button>
  )
}

function PhotoZoom({ name, src, onClose }: { name: string; src: string; onClose: () => void }) {
  const [scale, setScale] = useState(1)
  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-black text-white outline-none"
      role="dialog"
      aria-modal="true"
      aria-label={name}
      tabIndex={-1}
      autoFocus
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose()
      }}
    >
      <div className="flex items-center justify-between gap-3 px-3 py-2">
        <p className="min-w-0 truncate text-sm">{name}</p>
        <button type="button" className="shrink-0 rounded-xl bg-white px-3 py-1.5 text-sm text-[#111]" onClick={onClose}>
          Закрыть
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <div className="flex min-h-full w-max min-w-full items-center justify-center p-2">
          <img src={src} alt={name} className="max-w-none" style={{ height: `${85 * scale}vh` }} />
        </div>
      </div>
      <div className="flex justify-center gap-2 px-3 py-3">
        <button
          type="button"
          className="rounded-xl bg-white px-3 py-2 text-sm text-[#111] disabled:opacity-40"
          disabled={scale <= 1}
          onClick={() => setScale((value) => Math.max(1, value - 0.5))}
        >
          Меньше
        </button>
        <button
          type="button"
          className="rounded-xl bg-white px-3 py-2 text-sm text-[#111] disabled:opacity-40"
          disabled={scale >= 3}
          onClick={() => setScale((value) => Math.min(3, value + 0.5))}
        >
          Крупнее
        </button>
      </div>
    </div>
  )
}

function CatalogProductCard({
  item,
  onAdd,
  onNotice,
}: {
  item: CatalogItem
  onAdd: (item: Omit<CartLine, "quantity">) => void | Promise<void>
  onNotice: (text: string) => void
}) {
  const colors = item.options?.colors || []
  const lengths = item.options?.lengths || []
  const inscriptions = item.options?.inscriptions || []
  const rawSizes = item.options?.sizes || []
  const rawHeights = item.options?.heights || []
  const sizes = pricedOptions(rawSizes)
  const heights = pricedOptions(rawHeights)
  const [color, setColor] = useState(colors.includes("Бордо") ? "Бордо" : colors[0] || "")
  const [length, setLength] = useState(lengths.includes("1.90") ? "1.90" : lengths[0] || "")
  const [size, setSize] = useState(rawSizes.find((row) => row.name === "Стандарт")?.name || rawSizes[0]?.name || "")
  const [height, setHeight] = useState(rawHeights[0]?.name || "")
  const [inscription, setInscription] = useState(inscriptions[0] || "")
  const [photoOpen, setPhotoOpen] = useState(false)
  const chosenPrice =
    sizes.find((row) => row.name === size)?.price ||
    heights.find((row) => row.name === height)?.price ||
    item.default_price
  const picked = [
    colors.length ? color : "",
    lengths.length ? length : "",
    sizes.length ? size : "",
    heights.length ? height : "",
    inscriptions.length ? inscription : "",
  ].filter(Boolean)
  const titled = picked.length ? `${item.name} (${picked.join(", ")})` : item.name
  return (
    <article className="overflow-hidden rounded-2xl bg-white shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
      {item.image ? (
        <button
          type="button"
          className="block w-full bg-white"
          aria-label={`Увеличить фото: ${item.name}`}
          onClick={() => setPhotoOpen(true)}
        >
          <img src={item.image} alt={item.name} className="h-56 w-full object-contain" />
          <span className="block pb-2 text-center text-xs text-[#8a8a8a]">Нажмите, чтобы увеличить</span>
        </button>
      ) : null}
      <div className="space-y-1 px-4 py-3">
        {item.sku ? <p className="text-xs text-[#8a8a8a]">Артикул: {item.sku}</p> : null}
        <p className="font-medium">{item.name}</p>
        {item.options?.crematorium ? (
          <p className="pt-1">
            <span className="inline-block rounded-full bg-[#e7f2ea] px-2 py-0.5 text-xs text-[#1d6b3a]">Подходит в крематорий</span>
          </p>
        ) : null}
        {item.options?.description ? (
          <div className="pt-2">
            <p className="text-xs text-[#8a8a8a]">Описание</p>
            <CatalogDescription text={item.options.description} />
          </div>
        ) : null}
        {colors.length ? (
          <div className="pt-2">
            <p className="mb-2 text-sm text-[#666]">Цвет</p>
            <div className="flex flex-wrap gap-2">
              {colors.map((value) => (
                <OptionChip key={value} label={value} on={color === value} onPick={() => setColor(value)} />
              ))}
            </div>
          </div>
        ) : null}
        {lengths.length ? (
          <div className="pt-2">
            <p className="mb-2 text-sm text-[#666]">Длина</p>
            <div className="flex flex-wrap gap-2">
              {lengths.map((value) => (
                <OptionChip key={value} label={value} on={length === value} onPick={() => setLength(value)} />
              ))}
            </div>
          </div>
        ) : null}
        {sizes.length ? (
          <div className="pt-2">
            <p className="mb-2 text-sm text-[#666]">Полнота</p>
            <div className="flex flex-wrap gap-2">
              {sizes.map((value) => (
                <OptionChip key={value.name} label={value.name} on={size === value.name} onPick={() => setSize(value.name)} />
              ))}
            </div>
          </div>
        ) : null}
        {heights.length ? (
          <div className="pt-2">
            <p className="mb-2 text-sm text-[#666]">Высота</p>
            <div className="flex flex-wrap gap-2">
              {heights.map((value) => (
                <OptionChip key={value.name} label={value.name} on={height === value.name} onPick={() => setHeight(value.name)} />
              ))}
            </div>
          </div>
        ) : null}
        {inscriptions.length ? (
          <label className="block pt-2 text-sm text-[#666]">
            Текст ленты
            <select
              className="mt-2 w-full rounded-xl border border-[#d7d2c6] bg-white px-3 py-2 text-sm text-[#222]"
              value={inscription}
              onChange={(event) => setInscription(event.target.value)}
            >
              {inscriptions.map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </label>
        ) : null}
        <p className="text-sm text-[#888]">
          {chosenPrice ? `${formatMoney(chosenPrice)} ₽` : "Цена не указана"}
          {item.unit ? ` · ${item.unit}` : ""}
        </p>
        <button
          type="button"
          className="mt-2 rounded-xl bg-[#111] px-3 py-2 text-sm text-white"
          onClick={() => {
            const line = {
              key: picked.length ? `product:${item.id}:${picked.join(":")}` : `product:${item.id}`,
              kind: "product" as const,
              productId: item.id,
              name: titled,
              sku: item.sku,
              price: chosenPrice ? Number(chosenPrice) : "",
              image: item.image,
              color: colors.length ? color : undefined,
              length: lengths.length ? length : undefined,
              size: sizes.length ? size : undefined,
              height: heights.length ? height : undefined,
              inscription: inscriptions.length ? inscription : undefined,
            }
            void Promise.resolve(onAdd(line))
              .then(() => onNotice(`В корзине: ${titled}`))
              .catch((reason: unknown) => onNotice(reason instanceof Error ? reason.message : "Не добавилось"))
          }}
        >
          В корзину
        </button>
      </div>
      {item.image && photoOpen ? (
        <PhotoZoom name={item.name} src={item.image} onClose={() => setPhotoOpen(false)} />
      ) : null}
    </article>
  )
}

const burials = [
  ["burial", "погребение"],
  ["cremation", "кремация"],
  ["cargo_200", "груз 200 - самолет"],
  ["other_city_auto", "другой город - авто"],
] as const

const CREMATORIUM_NAME = "Крематорий Шафировский 12"

function crematoriumId(places?: Array<{ id: number; name: string }>) {
  const row = places?.find((item) => item.name === CREMATORIUM_NAME)
  return row ? String(row.id) : ""
}

const origins = [
  ["own", "свой заказ"],
  ["walk_in", "пешеход"],
  ["company", "заказ компании"],
] as const

const payments = [
  ["cash", "наличные"],
  ["card", "карта"],
  ["online", "онлайн"],
  ["sbp", "СБП"],
] as const

const coverages = [
  ["partial", "Частичная"],
  ["full", "Полная"],
] as const

function goodsWord(count: number) {
  const mod10 = count % 10
  const mod100 = count % 100
  if (mod10 === 1 && mod100 !== 11) return "товар"
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "товара"
  return "товаров"
}

function Choice({
  label,
  value,
  current,
  onPick,
}: {
  label: string
  value: string
  current: string
  onPick: (value: string) => void
}) {
  const on = current === value
  return (
    <button type="button" className="flex items-center gap-2 py-1 text-left text-sm" onClick={() => onPick(value)}>
      <span className={`grid size-4 shrink-0 place-items-center rounded-full border ${on ? "border-[#1d4e89]" : "border-[#b9b3a6]"}`}>
        {on ? <span className="size-2 rounded-full bg-[#1d4e89]" /> : null}
      </span>
      {label}
    </button>
  )
}

function CartScreen({
  lines,
  onChange,
  onCheckout,
}: {
  lines: CartLine[]
  onChange: (next: CartLine[]) => void
  onCheckout: () => void
}) {
  const total = lines.reduce((sum, line) => (typeof line.price === "number" ? sum + line.price * line.quantity : sum), 0)
  const unpriced = lines.filter((line) => typeof line.price !== "number")

  function setQuantity(key: string, quantity: number) {
    onChange(quantity < 1 ? lines.filter((line) => line.key !== key) : lines.map((line) => (line.key === key ? { ...line, quantity } : line)))
  }

  if (lines.length === 0) {
    return <PlainNote title="Корзина пуста" text="Добавляйте товары из каталога и услуги из прайса." />
  }
  return (
    <div className="space-y-3 pb-16">
      {lines.map((line) => (
        <article key={line.key} className="rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
          <div className="flex items-start gap-3">
            {line.image ? <img src={line.image} alt="" className="h-16 w-20 shrink-0 object-contain" /> : null}
            <div className="min-w-0 flex-1">
              {line.sku ? <p className="text-xs text-[#8a8a8a]">Артикул: {line.sku}</p> : null}
              <p className="font-medium">{line.name}</p>
              {line.name === KM_SERVICE && typeof line.price === "number" ? (
                <p className="text-sm font-medium text-[#111]">
                  {formatMoney(String(line.price))} ₽ × {line.quantity} км = {formatMoney(String(line.price * line.quantity))} ₽
                </p>
              ) : null}
            </div>
            <div className="flex items-center gap-2">
              <p className="text-sm">{typeof line.price === "number" ? `${formatMoney(String(line.price))} ₽` : line.price}</p>
              <button type="button" aria-label="Убрать" className="text-[#8a8a8a]" onClick={() => onChange(lines.filter((item) => item.key !== line.key))}>
                <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
                  <path d="M4 5h10M7 5V4h4v1M6 5l.6 9h4.8L12 5" fill="none" stroke="currentColor" strokeWidth="1.3" />
                </svg>
              </button>
            </div>
          </div>
          <div className="mt-3 flex items-center justify-end gap-2">
            <button type="button" className="size-8 rounded-lg border border-[#d7d2c6]" onClick={() => setQuantity(line.key, line.quantity - 1)}>
              −
            </button>
            <span className="min-w-6 text-center text-sm">{line.name === KM_SERVICE ? `${line.quantity} км` : line.quantity}</span>
            <button type="button" className="size-8 rounded-lg border border-[#d7d2c6]" onClick={() => setQuantity(line.key, line.quantity + 1)}>
              +
            </button>
          </div>
        </article>
      ))}
      {unpriced.length ? <p className="text-sm text-[#8a8a8a]">Позиции без фиксированной суммы в итог не входят и в заказ не переносятся.</p> : null}
      <div className="fixed bottom-[calc(3.5rem+env(safe-area-inset-bottom))] left-1/2 z-20 flex w-full max-w-[920px] -translate-x-1/2 items-center bg-[#1d4e89] px-4 py-3 text-white">
        <span className="w-24 text-sm">
          {lines.length} {goodsWord(lines.length)}
        </span>
        <button type="button" className="flex-1 text-center text-sm font-medium" onClick={onCheckout}>
          Перейти к оформлению
        </button>
        <span className="w-24 text-right text-sm">{formatMoney(String(total))} ₽</span>
      </div>
    </div>
  )
}

type CheckoutDraft = {
  customerName: string
  phone: string
  email: string
  address: string
  origin: string
  deceasedName: string
  birth: string
  death: string
  deathPlace: string
  burial: string
  morgueDate: string
  morgueId: string
  burialPlaceId: string
  departure: string
  route: string
  comment: string
  payWhen: string
  payCoverage: string
  relatedOrderId: string
  relatedNote: string
}

const CHECKOUT_STORAGE = "ritual.agent.checkout"

function emptyDraft(): CheckoutDraft {
  return {
    customerName: "",
    phone: "",
    email: "",
    address: "",
    origin: "own",
    deceasedName: "",
    birth: "",
    death: "",
    deathPlace: "",
    burial: "burial",
    morgueDate: "",
    morgueId: "",
    burialPlaceId: "",
    departure: "",
    route: "",
    comment: "",
    payWhen: "cash",
    payCoverage: "",
    relatedOrderId: "",
    relatedNote: "",
  }
}

function loadDraft(): CheckoutDraft {
  try {
    const raw = JSON.parse(sessionStorage.getItem(CHECKOUT_STORAGE) || "null") as Partial<CheckoutDraft> | null
    if (!raw || typeof raw !== "object") return emptyDraft()
    const next = { ...emptyDraft(), ...raw }
    if (!origins.some(([value]) => value === next.origin)) next.origin = "own"
    if (!payments.some(([value]) => value === next.payWhen)) next.payWhen = "cash"
    if (!coverages.some(([value]) => value === next.payCoverage)) next.payCoverage = ""
    return next
  } catch {
    return emptyDraft()
  }
}

function CheckoutScreen({
  lines,
  onChange,
  onDone,
  onSent,
}: {
  lines: CartLine[]
  onChange: (next: CartLine[]) => void
  onDone: () => void
  onSent: () => void
}) {
  const orders = useQuery<Page<OrderListItem>>("/api/orders/")
  const morgues = useQuery<PlaceLists>("/api/orders/checkout/")
  const [draft, setDraft] = useState<CheckoutDraft>(() => loadDraft())
  const [picker, setPicker] = useState(false)
  const [pending, setPending] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [created, setCreated] = useState<{ id: number; number: string; created_at: string } | null>(null)
  const priced = lines.filter((line) => typeof line.price === "number")
  const total = priced.reduce((sum, line) => sum + (line.price as number) * line.quantity, 0)
  const rows = orders.data ? unwrap(orders.data) : []
  const crematorium = crematoriumId(morgues.data?.cemeteries)

  useEffect(() => {
    if (draft.burial !== "cremation" || draft.burialPlaceId || !crematorium) return
    update({ burialPlaceId: crematorium })
  }, [crematorium, draft.burial, draft.burialPlaceId])

  function update(patch: Partial<CheckoutDraft>) {
    setDraft((current) => {
      const next = { ...current, ...patch }
      sessionStorage.setItem(CHECKOUT_STORAGE, JSON.stringify(next))
      return next
    })
  }

  async function fillFrom(orderId: number) {
    setError(null)
    setPending(true)
    try {
      const row = await api<{
        id: number
        number: string
        customer_name: string
        customer_phone: string
        client_email: string
        client_address: string
        phone_hidden: boolean
      }>(`/api/orders/${orderId}/customer/`)
      update({
        customerName: row.customer_name,
        phone: row.phone_hidden ? "" : row.customer_phone,
        email: row.client_email,
        address: row.client_address,
        relatedOrderId: String(row.id),
        relatedNote: row.phone_hidden
          ? `Из ${row.number} подтянуты только данные заказчика. Телефон этого заказа агенту не передаётся.`
          : `Из ${row.number} подтянуты только данные заказчика.`,
      })
      setPicker(false)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Данные заказа не подтянулись.")
    } finally {
      setPending(false)
    }
  }

  async function submit() {
    if (!draft.payCoverage) {
      setError("Укажите вместе с заказчиком, оплата частичная или полная.")
      return
    }
    setPending(true)
    setNotice(null)
    setError(null)
    try {
      const order = await api<{ id: number; number: string; created_at: string }>("/api/orders/checkout/", {
        method: "POST",
        body: {
          customer_name: draft.customerName,
          customer_phone: draft.phone,
          client_email: draft.email,
          client_address: draft.address,
          origin_kind: draft.origin,
          deceased_name: draft.deceasedName,
          birth_date: draft.birth || null,
          death_date: draft.death || null,
          death_place: draft.deathPlace,
          burial_method: draft.burial,
          morgue_id: draft.morgueId ? Number(draft.morgueId) : null,
          burial_place_id: draft.burialPlaceId ? Number(draft.burialPlaceId) : null,
          belongings_delivery_at: draft.morgueDate || null,
          farewell_departure_at: draft.departure || null,
          route: draft.route,
          comment: draft.comment,
          pay_when: draft.payWhen,
          pay_coverage: draft.payCoverage,
          related_order_id: draft.relatedOrderId ? Number(draft.relatedOrderId) : null,
          lines: priced.map((line) =>
            line.kind === "product" && line.productId
              ? {
                  product_id: line.productId,
                  quantity: String(line.quantity),
                  color: line.color || "",
                  length: line.length || "",
                  size: line.size || "",
                  height: line.height || "",
                  inscription: line.inscription || "",
                }
              : { name: line.name, quantity: String(line.quantity) },
          ),
        },
      })
      const left = lines.filter((line) => typeof line.price !== "number")
      onChange(left)
      sessionStorage.removeItem(CHECKOUT_STORAGE)
      setDraft(emptyDraft())
      setCreated(order)
      onSent()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заказ не оформлен.")
    } finally {
      setPending(false)
    }
  }

  if (created) {
    return (
      <div className="flex min-h-[70vh] flex-col items-center justify-center px-6 text-center">
        <p className="font-serif text-4xl">Заказ отправлен</p>
        <p className="mt-6 text-lg">№ {created.number}</p>
        <p className="mt-2 text-sm text-[#8a8a8a]">{stamp(created.created_at)}</p>
        <button type="button" className="mt-8 rounded-xl bg-[#1d4e89] px-5 py-3 text-sm text-white" onClick={onDone}>
          К истории заказов
        </button>
      </div>
    )
  }

  const inputClass = "w-full bg-transparent text-left text-sm outline-none"

  return (
    <div className="space-y-4 pb-16">
      <button type="button" className="rounded-xl bg-[#1d4e89] px-4 py-2 text-sm text-white" onClick={() => setPicker((value) => !value)}>
        Заполнить данные из заказа
      </button>
      {draft.relatedNote ? <p className="text-sm text-[#3d5c32]">{draft.relatedNote}</p> : null}
      {picker ? (
        <div className="space-y-2 rounded-2xl bg-white p-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
          <p className="text-sm text-[#666]">Повторное обращение. Выберите свой заказ: подтянутся только данные заказчика.</p>
          {orders.loading ? <p className="text-sm text-[#8a8a8a]">Загружаю заказы…</p> : null}
          {orders.error ? <LoadError message={orders.error} onRetry={() => void orders.reload()} /> : null}
          {!orders.loading && rows.length === 0 ? <p className="text-sm text-[#8a8a8a]">Своих заказов пока нет.</p> : null}
          {rows.map((item) => (
            <button
              key={item.id}
              type="button"
              className="block w-full rounded-xl border border-[#ece7df] px-3 py-2 text-left text-sm"
              onClick={() => void fillFrom(item.id)}
            >
              {item.number}
              <span className="text-[#8a8a8a]"> · {item.customer_name || "заказчик не указан"}</span>
            </button>
          ))}
        </div>
      ) : null}
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <h2 className="py-2 text-sm font-medium">Данные клиента</h2>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">ФИО</span>
          <input className={inputClass} value={draft.customerName} onChange={(event) => update({ customerName: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Телефон</span>
          <input className={inputClass} value={draft.phone} onChange={(event) => update({ phone: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Email</span>
          <input className={inputClass} value={draft.email} onChange={(event) => update({ email: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Адрес клиента</span>
          <input className={inputClass} value={draft.address} onChange={(event) => update({ address: event.target.value })} />
        </label>
        <div className="grid grid-cols-1 gap-1 border-t border-[#eee] py-2 sm:grid-cols-2">
          {origins.map(([value, label]) => (
            <Choice key={value} label={label} value={value} current={draft.origin} onPick={(next) => update({ origin: next })} />
          ))}
        </div>
      </section>
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <h2 className="py-2 text-sm font-medium">Данные усопшего</h2>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">ФИО</span>
          <input className={inputClass} value={draft.deceasedName} onChange={(event) => update({ deceasedName: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Дата рождения</span>
          <input className={inputClass} type="date" value={draft.birth} onChange={(event) => update({ birth: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Дата смерти</span>
          <input className={inputClass} type="date" value={draft.death} onChange={(event) => update({ death: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Место смерти</span>
          <input className={inputClass} value={draft.deathPlace} onChange={(event) => update({ deathPlace: event.target.value })} />
        </label>
      </section>
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <h2 className="py-2 text-sm font-medium">Логистика</h2>
        <p className="text-sm text-[#666]">Способ захоронения</p>
        <div className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-2">
          {burials.map(([value, label]) => (
            <Choice
              key={value}
              label={label}
              value={value}
              current={draft.burial}
              onPick={(next) => {
                if (next === "cremation" && crematorium) {
                  update({ burial: next, burialPlaceId: crematorium })
                  return
                }
                if (next !== "cremation" && crematorium && draft.burialPlaceId === crematorium) {
                  update({ burial: next, burialPlaceId: "" })
                  return
                }
                update({ burial: next })
              }}
            />
          ))}
        </div>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Дата доставки в морг</span>
          <input className={inputClass} type="date" value={draft.morgueDate} onChange={(event) => update({ morgueDate: event.target.value })} />
        </label>
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Название морга</span>
          <select className={`${inputClass} h-9`} value={draft.morgueId} onChange={(event) => update({ morgueId: event.target.value })}>
            <option value="">не выбран</option>
            {(morgues.data?.morgues || []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.address ? `${item.name} — ${item.address}` : item.name}
              </option>
            ))}
          </select>
        </label>
        {morgues.data && morgues.data.morgues.length === 0 ? (
          <p className="pb-2 text-xs text-[#8a8a8a]">Список моргов пуст. Его заполняет администратор-логист.</p>
        ) : null}
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Место погребения</span>
          <select className={`${inputClass} h-9`} value={draft.burialPlaceId} onChange={(event) => update({ burialPlaceId: event.target.value })}>
            <option value="">не выбрано</option>
            {(morgues.data?.cemeteries || []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.address ? `${item.name} — ${item.address}` : item.name}
              </option>
            ))}
          </select>
        </label>
        {morgues.data && morgues.data.cemeteries.length === 0 ? (
          <p className="pb-2 text-xs text-[#8a8a8a]">Список мест погребения пуст.</p>
        ) : null}
        <label className="flex items-center gap-3 border-t border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Дата выезда</span>
          <input className={inputClass} type="date" value={draft.departure} onChange={(event) => update({ departure: event.target.value })} />
        </label>
        <label className="block border-t border-[#eee] py-2">
          <span className="text-sm text-[#666]">Маршрут</span>
          <input
            className="mt-1 w-full bg-transparent text-left text-sm outline-none"
            value={draft.route}
            onChange={(event) => update({ route: event.target.value })}
          />
        </label>
      </section>
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <h2 className="py-2 text-sm font-medium">Комментарий к заказу</h2>
        <textarea
          className="mb-2 min-h-24 w-full bg-transparent text-sm outline-none"
          value={draft.comment}
          onChange={(event) => update({ comment: event.target.value })}
        />
      </section>
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <h2 className="py-2 text-sm font-medium">Сумма к оплате</h2>
        <p className="text-sm text-[#666]">Тип оплаты, как договорились с заказчиком</p>
        <div className="grid grid-cols-2 gap-2 py-2">
          {coverages.map(([value, label]) => (
            <Choice key={value} label={label} value={value} current={draft.payCoverage} onPick={(next) => update({ payCoverage: next })} />
          ))}
        </div>
        <p className="text-sm text-[#666]">Способ оплаты</p>
        <div className="grid grid-cols-2 gap-2 py-2">
          {payments.map(([value, label]) => (
            <Choice key={value} label={label} value={value} current={draft.payWhen} onPick={(next) => update({ payWhen: next })} />
          ))}
        </div>
        <p className="text-xs text-[#8a8a8a]">Поля и состав можно менять до кнопки «Оформить заказ». Деньги при оформлении не списываются.</p>
        <div className="mt-2 flex justify-between border-t border-[#eee] py-2 text-sm">
          <span>
            Товар ({priced.length} {goodsWord(priced.length)}) на сумму
          </span>
          <span>{formatMoney(String(total))} ₽</span>
        </div>
        <div className="flex justify-between border-t border-[#eee] py-2 text-sm font-medium">
          <span>ИТОГО</span>
          <span>{formatMoney(String(total))} ₽</span>
        </div>
      </section>
      <FormSaved message={notice} />
      <FormError message={error} />
      <div className="fixed bottom-[calc(3.5rem+env(safe-area-inset-bottom))] left-1/2 z-20 w-full max-w-[920px] -translate-x-1/2 bg-[#1d4e89] px-4 py-3 text-center">
        <button type="button" disabled={pending} className="text-sm font-medium text-white disabled:opacity-60" onClick={() => void submit()}>
          {pending ? "Загружаю…" : "Оформить заказ"}
        </button>
      </div>
    </div>
  )
}

function NewAppealScreen() {
  const morgueList = useQuery<PlaceLists>("/api/orders/checkout/")
  const [kind, setKind] = useState<"company" | "recommendation" | "repeat">("company")
  const [pulled, setPulled] = useState("")
  const [morgueId, setMorgueId] = useState("")
  const [burialPlaceId, setBurialPlaceId] = useState("")
  const [personName, setPersonName] = useState("")
  const [phone, setPhone] = useState("")
  const [summary, setSummary] = useState("")
  const [recommenderName, setRecommenderName] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [created, setCreated] = useState("")

  useEffect(() => {
    if (kind !== "repeat") return
    let cancelled = false
    void api<{
      id: number | null
      number: string
      customer_name: string
      customer_phone: string
      phone_hidden: boolean
    }>("/api/orders/previous-customer/")
      .then((row) => {
        if (cancelled) return
        if (!row.id) {
          setPulled("Предыдущего заказа нет. Укажите заказчика вручную.")
          return
        }
        setPersonName(row.customer_name)
        if (!row.phone_hidden) setPhone(row.customer_phone)
        setPulled(
          row.phone_hidden
            ? `Из ${row.number} подтянуто имя заказчика. Телефон этого заказа агенту не передаётся.`
            : `Из ${row.number} подтянуты данные заказчика.`,
        )
      })
      .catch(() => {
        if (!cancelled) setPulled("Данные предыдущего заказа не подтянулись.")
      })
    return () => {
      cancelled = true
    }
  }, [kind])

  async function submit() {
    if (kind === "recommendation" && !recommenderName.trim()) {
      setError("Укажите, кто порекомендовал.")
      return
    }
    setPending(true)
    setError(null)
    try {
      const result = await api<{ number: string; is_repeat: boolean }>("/api/appeals/", {
        body: {
          person_name: personName,
          phone,
          summary,
          channel: "call",
          morgue_id: morgueId ? Number(morgueId) : null,
          burial_place_id: burialPlaceId ? Number(burialPlaceId) : null,
          declared_kind: kind,
          recommender_name: kind === "recommendation" ? recommenderName.trim() : "",
          is_test: false,
        },
      })
      setCreated(result.number)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Заявка не создана.")
    } finally {
      setPending(false)
    }
  }

  if (created) {
    return (
      <div className="space-y-3 rounded-2xl bg-white px-4 py-4 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <p className="text-lg">Заявка {created} создана и закреплена за вами.</p>
        <p className="text-sm text-[#666]">Удалить её нельзя. Диспетчер увидит заявку и сможет зафиксировать разговор.</p>
      </div>
    )
  }

  const inputClass = "w-full bg-transparent text-sm outline-none"
  return (
    <div className="space-y-4">
      <section className="rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <p className="text-sm text-[#666]">Какая заявка</p>
        <div className="mt-2 grid gap-2">
          {(
            [
              ["company", "Заказ компании"],
              ["recommendation", "Рекомендация"],
              ["repeat", "Повторная"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`rounded-xl border px-3 py-2 text-left text-sm ${kind === value ? "border-[#1d4e89] bg-[#e7f2fb]" : "border-[#ece7df] bg-white"}`}
              onClick={() => {
                setKind(value)
                if (value !== "repeat") setPulled("")
              }}
            >
              {label}
            </button>
          ))}
        </div>
        {kind === "repeat" && pulled ? <p className="mt-2 text-sm text-[#3d5c32]">{pulled}</p> : null}
      </section>
      <section className="rounded-2xl bg-white px-4 py-2 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
        <label className="flex items-center gap-3 border-b border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Морг</span>
          <select className={inputClass} value={morgueId} onChange={(event) => setMorgueId(event.target.value)}>
            <option value="">Не выбран</option>
            {(morgueList.data?.morgues ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.address ? `${item.name} — ${item.address}` : item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-3 border-b border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Место погребения</span>
          <select className={inputClass} value={burialPlaceId} onChange={(event) => setBurialPlaceId(event.target.value)}>
            <option value="">Не выбрано</option>
            {(morgueList.data?.cemeteries ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.address ? `${item.name} — ${item.address}` : item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-3 border-b border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Имя</span>
          <input className={inputClass} value={personName} onChange={(event) => setPersonName(event.target.value)} />
        </label>
        <label className="flex items-center gap-3 border-b border-[#eee] py-2">
          <span className="w-36 shrink-0 text-sm text-[#666]">Телефон</span>
          <input className={inputClass} value={phone} onChange={(event) => setPhone(event.target.value)} />
        </label>
        {kind === "recommendation" ? (
          <label className="flex items-center gap-3 border-b border-[#eee] py-2">
            <span className="w-36 shrink-0 text-sm text-[#666]">Кто порекомендовал</span>
            <input className={inputClass} value={recommenderName} onChange={(event) => setRecommenderName(event.target.value)} />
          </label>
        ) : null}
        <label className="block py-2">
          <span className="text-sm text-[#666]">Суть</span>
          <textarea className="mt-1 min-h-24 w-full bg-transparent text-sm outline-none" value={summary} onChange={(event) => setSummary(event.target.value)} />
        </label>
      </section>
      <FormError message={error} />
      <button type="button" disabled={pending} className="w-full rounded-xl bg-[#1d4e89] py-3 text-sm text-white disabled:opacity-60" onClick={() => void submit()}>
        {pending ? "Сохраняю…" : "Создать заявку"}
      </button>
    </div>
  )
}

function OrderHistory() {
  const [filter, setFilter] = useState<"current" | "completed" | "cancelled">("current")
  const [query, setQuery] = useState("")
  const orders = useQuery<Page<OrderListItem>>("/api/orders/")
  const rows = (orders.data ? unwrap(orders.data) : [])
    .filter((order) => {
      if (filter === "completed") return order.stage === "completed"
      if (filter === "cancelled") return order.stage === "cancelled"
      return canOpen(order)
    })
    .filter((order) => {
      const haystack = `${order.number} ${order.customer_name} ${order.deceased_name || ""}`.toLowerCase()
      return haystack.includes(query.trim().toLowerCase())
    })
  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <label className="flex h-10 flex-1 items-center gap-2 rounded-xl bg-white px-3 shadow-[0_1px_3px_rgba(0,0,0,0.05)]">
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
            <circle cx="7" cy="7" r="4.5" fill="none" stroke="#9a9a9a" strokeWidth="1.4" />
            <path d="M10.5 10.5 14 14" stroke="#9a9a9a" strokeWidth="1.4" strokeLinecap="round" />
          </svg>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Поиск"
            className="w-full bg-transparent text-sm outline-none"
          />
        </label>
        <div className="grid grid-cols-3 gap-2 sm:w-[340px]">
          {(
            [
              ["current", "Текущие"],
              ["completed", "Выполненные"],
              ["cancelled", "Отмененные"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`rounded-xl px-2 py-2 text-sm ${filter === value ? "bg-white shadow-[0_1px_4px_rgba(0,0,0,0.12)]" : "bg-white/50"}`}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {orders.loading ? <Loading /> : null}
      {orders.error ? <LoadError message={orders.error} onRetry={() => void orders.reload()} /> : null}
      {!orders.loading && rows.length === 0 ? <PlainNote title="Заказов нет" text="В списке только ваши заказы." /> : null}
      <div className="space-y-2.5">
        {rows.map((order) => (
          <OrderRow key={order.id} order={order} />
        ))}
      </div>
    </div>
  )
}

function OrderRow({ order }: { order: OrderListItem }) {
  const paid =
    order.settlement_status === "settled" ? "Оплачено" : order.settlement_status === "partial" ? "Частично" : "Не оплачен"
  const done = order.stage === "completed"
  const body = (
    <div className="rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
      <div className="flex items-start justify-between gap-3">
        <p className="text-lg font-medium">{order.deceased_name || "Усопший не указан"}</p>
        {order.lines_total ? <p className="shrink-0 text-[15px]">{formatMoney(order.lines_total)} ₽</p> : null}
      </div>
      <p className="text-xs text-[#8a8a8a]">{order.customer_name || "Заказчик не указан"}</p>
      <p className="mt-1 text-xs text-[#8a8a8a]">
        Заказ № {order.number} от {stamp(order.created_at)}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        <span className={`rounded-md px-2.5 py-1 text-xs ${done ? "bg-[#3aaa6a] text-white" : "border border-[#d7d7d7] bg-white"}`}>
          {order.stage_label}
        </span>
        <span className={`rounded-md px-2.5 py-1 text-xs ${paid === "Оплачено" ? "bg-[#3aaa6a] text-white" : "border border-[#d7d7d7] bg-white"}`}>
          {paid}
        </span>
      </div>
      {canOpen(order) ? null : <p className="mt-2 text-xs text-[#8a8a8a]">Закрыт директором. Карточка для просмотра недоступна.</p>}
    </div>
  )
  if (!canOpen(order)) return body
  return (
    <Link to={`/orders/${order.id}`} className="block">
      {body}
    </Link>
  )
}

function PlainNote({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-2xl bg-white px-4 py-8 text-center shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
      <p className="text-base">{title}</p>
      <p className="mt-1 text-sm text-[#8a8a8a]">{text}</p>
    </div>
  )
}

function ReceiptBox({ orderId, onSaved }: { orderId: number; onSaved: () => void }) {
  const [amount, setAmount] = useState("")
  const [paidOn, setPaidOn] = useState(() => new Date().toISOString().slice(0, 10))
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit() {
    if (!amount.trim()) {
      setError("Укажите сумму, полученную на руки.")
      return
    }
    const form = new FormData()
    form.set("amount", amount)
    form.set("paid_on", paidOn)
    form.set("method", "cash")
    setPending(true)
    setError(null)
    try {
      await api(`/api/orders/${orderId}/payments/`, { method: "POST", form })
      setSaved("Сумма сохранена.")
      setAmount("")
      onSaved()
    } catch (reason) {
      setSaved(null)
      setError(reason instanceof Error ? reason.message : "Не сохранилось")
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="space-y-3 rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
      <h3 className="text-sm">Наличные, полученные на руки</h3>
      <input
        value={amount}
        onChange={(event) => setAmount(event.target.value)}
        inputMode="decimal"
        placeholder="Сумма"
        className="w-full rounded-xl border border-[#e4e4e4] px-3 py-2 text-sm"
      />
      <input
        type="date"
        value={paidOn}
        onChange={(event) => setPaidOn(event.target.value)}
        className="w-full rounded-xl border border-[#e4e4e4] px-3 py-2 text-sm"
      />
      <FormError message={error} />
      <FormSaved message={saved} />
      <button
        type="button"
        disabled={pending || !amount.trim()}
        className="rounded-xl bg-[#111] px-4 py-2 text-sm text-white disabled:opacity-50"
        onClick={() => void submit()}
      >
        {pending ? "Сохраняю…" : "Сохранить сумму"}
      </button>
    </section>
  )
}

export function AgentOrderPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const order = useQuery<OrderDetail>(id ? `/api/orders/${id}/` : null)
  const morgueChoices = useQuery<PlaceLists>("/api/orders/checkout/")
  const [text, setText] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  function back() {
    navigate("/orders?screen=history")
  }

  function leave(next: Screen) {
    navigate(next === "home" ? "/orders" : `/orders?screen=${next}`)
  }

  if (order.loading) {
    return (
      <AgentFrame title="Заказ" screen="history" onBack={back} onScreen={leave}>
        <Loading />
      </AgentFrame>
    )
  }
  if (order.error || !order.data) {
    return (
      <AgentFrame title="Заказ" screen="history" onBack={back} onScreen={leave}>
        <LoadError message={order.error || "Заказ не найден."} onRetry={() => void order.reload()} />
      </AgentFrame>
    )
  }
  const card = order.data

  async function sendRequest() {
    setError(null)
    setSaved(null)
    setPending(true)
    try {
      await api(`/api/orders/${card.id}/change-request/`, { method: "POST", body: { text } })
      setText("")
      setSaved("Запрос отправлен директору.")
      await order.reload()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Запрос не отправлен.")
    } finally {
      setPending(false)
    }
  }

  return (
    <AgentFrame title={card.number} screen="history" onBack={back} onScreen={leave}>
      <div className="space-y-3">
        <section className="rounded-2xl bg-white px-4 py-3 text-sm shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs text-[#8a8a8a]">{stamp(card.created_at)}</p>
              <h2 className="text-xl">{card.deceased?.full_name || card.deceased_name || "Усопший не указан"}</h2>
              <p className="text-xs text-[#8a8a8a]">{card.customer_name || "Заказчик не указан"}</p>
            </div>
            <span className="flex flex-col items-end gap-1">
              {card.access.see_settlement ? (
                <span
                  className={`rounded-md px-2.5 py-1 text-xs ${
                    card.settlement_status === "settled" ? "bg-[#2f9e44] text-white" : "bg-[#ffe566] text-[#2b2508]"
                  }`}
                >
                  {card.settlement_status === "settled" ? "Оплачен" : "Не оплачен"}
                </span>
              ) : null}
              <span
                className={`rounded-md px-2.5 py-1 text-xs ${card.stage === "completed" ? "bg-[#3aaa6a] text-white" : "border border-[#d7d7d7]"}`}
              >
                {card.stage === "completed" ? "Заказ выполнен" : card.stage_label}
              </span>
            </span>
          </div>
          <div className="mt-3 space-y-1">
            <p>Телефон: {card.phone_hidden ? "номер скрыт, его оставил диспетчер" : card.customer_phone || "не указан"}</p>
            <p>Дата рождения: {card.deceased?.birth_date ? formatDay(card.deceased.birth_date) : "не указана"}</p>
            <p>Дата смерти: {card.deceased?.death_date ? formatDay(card.deceased.death_date) : "не указана"}</p>
            {card.checked_out ? (
              <>
                <p>Морг: {card.morgue ? (card.morgue.address ? `${card.morgue.name} — ${card.morgue.address}` : card.morgue.name) : "не выбран"}</p>
                <p>Место погребения: {card.burial_place ? (card.burial_place.address ? `${card.burial_place.name} — ${card.burial_place.address}` : card.burial_place.name) : "не выбрано"}</p>
              </>
            ) : (
            <>
            <label className="block">
              Морг
              <select
                className="mt-1 w-full rounded-lg border border-[#ece7df] bg-white px-2 py-2 text-sm"
                value={card.morgue ? String(card.morgue.id) : ""}
                onChange={(event) => {
                  const value = event.target.value
                  void api(`/api/orders/${card.id}/`, {
                    method: "PATCH",
                    body: { morgue_id: value ? Number(value) : null },
                  }).then(() => order.reload())
                }}
              >
                <option value="">Не выбран</option>
                {(morgueChoices.data?.morgues ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.address ? `${item.name} — ${item.address}` : item.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              Место погребения
              <select
                className="mt-1 w-full rounded-lg border border-[#ece7df] bg-white px-2 py-2 text-sm"
                value={card.burial_place ? String(card.burial_place.id) : ""}
                onChange={(event) => {
                  const value = event.target.value
                  void api(`/api/orders/${card.id}/`, {
                    method: "PATCH",
                    body: { burial_place_id: value ? Number(value) : null },
                  }).then(() => order.reload())
                }}
              >
                <option value="">Не выбрано</option>
                {(morgueChoices.data?.cemeteries ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.address ? `${item.name} — ${item.address}` : item.name}
                  </option>
                ))}
              </select>
            </label>
            </>
            )}
            {card.burial_label ? <p>Захоронение: {card.burial_label}</p> : null}
            {card.client_address ? <p>Адрес: {card.client_address}</p> : null}
            {card.route ? <p>Маршрут: {card.route}</p> : null}
            {card.related_order ? <p>Связан с {card.related_order.number}</p> : null}
            <p>Доставка принадлежностей: {formatDateTime(card.belongings_delivery_at)}</p>
            <p>Отъезд на прощание: {formatDateTime(card.farewell_departure_at)}</p>
            <p>Тип оплаты: {card.pay_coverage_label || "не указан"}</p>
            <p>
              Оплата: {card.pay_when_label ? `${card.pay_when_label}, ` : ""}
              {card.settlement_status === "settled" ? "Оплачено" : card.payment_made_label || card.settlement_label || "Не оплачено"}
            </p>
            {card.totals ? (
              <>
                <p>Сумма: {formatMoney(card.totals.lines_total)} ₽</p>
                <p className={Number(card.totals.paid) > 0 ? "font-medium text-[#1f7a32]" : undefined}>
                  Оплачено: {formatMoney(card.totals.paid)} ₽
                </p>
                <p>Остаток: {formatMoney(card.totals.remainder)} ₽</p>
              </>
            ) : null}
            {card.comment ? <p>Комментарий: {card.comment}</p> : null}
          </div>
        </section>
        <section className="rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
          <h3 className="text-sm">Состав</h3>
          <p className="mt-1 text-sm text-[#8a8a8a]">Состав фиксируется кнопкой «Оформить заказ».</p>
          {card.lines.length === 0 ? <p className="mt-1 text-sm text-[#8a8a8a]">Позиций нет.</p> : null}
          {card.lines.map((line) => (
            <p key={line.id} className="mt-2 text-sm">
              {line.name}
              <span className="text-[#8a8a8a]">
                {" "}
                · {line.quantity} {line.unit} · {formatMoney(line.amount)} ₽
              </span>
            </p>
          ))}
        </section>
        {card.access.record_payment ? <ReceiptBox orderId={card.id} onSaved={() => order.reload()} /> : null}
        {card.assignments.length ? (
          <section className="rounded-2xl bg-white px-4 py-3 text-sm shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
            <h3 className="mb-1">Фаворит и транспорт</h3>
            {card.assignments.map((item) => (
              <p key={item.id}>
                {item.work_type}: {item.status_label}
                {item.contractor ? ` · ${item.contractor.name}` : ""}
              </p>
            ))}
          </section>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {card.access.take_appeal ? (
            <button
              type="button"
              className="rounded-xl border border-[#d7d7d7] bg-white px-3 py-2 text-sm"
              onClick={() => void api(`/api/orders/${card.id}/take/`, { method: "POST", body: {} }).then(() => order.reload())}
            >
              Принять заявку
            </button>
          ) : null}
          {card.phone_hidden ? (
            <button
              type="button"
              className="rounded-xl border border-[#d7d7d7] bg-white px-3 py-2 text-sm"
              onClick={() => void api(`/api/orders/${card.id}/will-call/`, { method: "POST", body: {} }).then(() => order.reload())}
            >
              Позвонит
            </button>
          ) : null}
        </div>
        <section className="space-y-3 rounded-2xl bg-white px-4 py-3 shadow-[0_1px_4px_rgba(0,0,0,0.05)]">
          <h3 className="text-sm">Запрос директору</h3>
          <p className="text-sm text-[#8a8a8a]">
            Сведения диспетчера и всё, что уже ушло кнопкой «Оформить заказ», здесь не меняются. Напишите, что поправить.
          </p>
          {card.change_requests.map((item) => (
            <p key={item.id} className="text-sm">
              {item.state_label}: {item.text}
            </p>
          ))}
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Что поправить"
            className="min-h-24 w-full rounded-xl border border-[#e4e4e4] px-3 py-2 text-sm"
          />
          <FormError message={error} />
          <FormSaved message={saved} />
          <button
            type="button"
            disabled={pending || !text.trim()}
            className="rounded-xl bg-[#111] px-4 py-2 text-sm text-white disabled:opacity-50"
            onClick={() => void sendRequest()}
          >
            {pending ? "Отправляю…" : "Отправить запрос"}
          </button>
        </section>
      </div>
    </AgentFrame>
  )
}
