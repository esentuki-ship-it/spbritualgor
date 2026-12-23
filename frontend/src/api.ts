import { useCallback, useEffect, useState } from "react"

import { enqueue, isLoginRequest, recall, remember } from "./offline.ts"
import type { Page } from "./types.ts"

const TOKEN_KEY = "ritual.token"

export function getToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token: string | null) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch {
    return
  }
}

export class ApiError extends Error {
  status: number
  payload: unknown

  constructor(message: string, status: number, payload: unknown) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.payload = payload
  }
}

type Options = {
  method?: string
  body?: unknown
  form?: FormData
  idempotencyKey?: string
  queueOffline?: boolean
  cacheRead?: boolean
  signal?: AbortSignal
  onResponseStatus?: (status: number) => void
}

function messageFrom(payload: unknown, status: number) {
  if (!payload || typeof payload !== "object") return `Не сохранилось. Код ответа ${status}.`
  const data = payload as Record<string, unknown>
  if (typeof data.detail === "string") return data.detail
  const parts: string[] = []
  for (const [key, value] of Object.entries(data)) {
    if (key === "conflicts") continue
    if (typeof value === "string") parts.push(value)
    else if (Array.isArray(value)) parts.push(value.map(String).join(" "))
  }
  return parts.length ? parts.join(" ") : `Не сохранилось. Код ответа ${status}.`
}

const queuedMessage = "Связи нет. Данные сохранены на устройстве и отправятся, когда она появится."

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const headers = new Headers()
  const login = isLoginRequest(path)
  const compactLogin = path === "/api/auth/login/" && options.method === "POST"
  if (login && !compactLogin) headers.set("Accept", "application/json")
  const token = login ? null : getToken()
  if (token) headers.set("Authorization", `Token ${token}`)
  const method = options.method ?? (options.form || options.body !== undefined ? "POST" : "GET")
  const mutating = method !== "GET" && method !== "HEAD"
  const cacheRead = !mutating && options.cacheRead !== false
  const idempotencyKey = options.idempotencyKey || (mutating && !login ? crypto.randomUUID() : "")
  if (idempotencyKey) headers.set("Idempotency-Key", idempotencyKey)
  if (mutating && typeof navigator !== "undefined" && !navigator.onLine) {
    if (login) throw new ApiError("Нет связи. Подключитесь к интернету и повторите вход.", 0, null)
    if (options.queueOffline === false) throw new ApiError("Проверьте подключение и повторите операцию.", 0, null)
    await enqueue(path, method, idempotencyKey, options.body, options.form)
    throw new ApiError(queuedMessage, 0, { queued: true })
  }
  let body: BodyInit | undefined
  if (options.form) body = options.form
  else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json")
    body = JSON.stringify(options.body)
  }
  let response: Response
  try {
    // Match the anonymous JSON transport used by the sequential connection test.
    // LoginView sets private, no-store on the response. Secrets stay in the POST body.
    const url = compactLogin ? `${path}?format=json&check=${Date.now()}&token_only=1` : path
    response = await fetch(url, {
      method, headers, body, signal: options.signal,
      cache: (login && !compactLogin) || options.cacheRead === false ? "no-store" : undefined,
      credentials: login ? "omit" : undefined,
      mode: login ? "same-origin" : undefined,
      redirect: login ? "error" : undefined,
    })
  } catch (error) {
    if (login || options.signal?.aborted) throw error
    if (mutating && error instanceof TypeError) {
      if (options.queueOffline === false) throw new ApiError("Сервер не подтвердил операцию. Проверьте каталог перед повтором.", 0, null)
      await enqueue(path, method, idempotencyKey, options.body, options.form)
      throw new ApiError(queuedMessage, 0, { queued: true })
    }
    if (cacheRead) {
      const cached = await recall<T>(path).catch(() => null)
      if (cached) return cached
    }
    throw error
  }
  options.onResponseStatus?.(response.status)
  if (response.status === 401 && token && !path.startsWith("/api/auth/")) {
    setToken(null)
    window.location.assign("/login")
  }
  const text = await response.text()
  let payload: unknown = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      throw new ApiError(
        response.ok
          ? "Ответ сервера не разобран. Не считаю это успешным сохранением."
          : "Сервер вернул неразборчивый ответ. Запись не подтверждена.",
        response.status,
        text,
      )
    }
  }
  if (!response.ok) throw new ApiError(messageFrom(payload, response.status), response.status, payload)
  if (cacheRead) void remember(path, payload).catch(() => undefined)
  return payload as T
}

export function refreshCabinet() {
  window.dispatchEvent(new Event("ritual-refresh"))
}

export function unwrap<T>(data: T[] | Page<T>) {
  return Array.isArray(data) ? data : data.results
}

export function withQuery(path: string, params: Record<string, string>) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value)
  }
  const text = search.toString()
  return text ? `${path}?${text}` : path
}

type QueryOptions = Pick<Options, "cacheRead"> & { timeoutMs?: number }

export function useQuery<T>(path: string | null, intervalMs = 0, { cacheRead = true, timeoutMs }: QueryOptions = {}) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(Boolean(path))

  const reload = useCallback(async (silent = false) => {
    if (!path) return
    if (!silent) setLoading(true)
    if (!silent) setError(null)
    const controller = timeoutMs ? new AbortController() : null
    const timer = controller ? window.setTimeout(() => controller.abort(), timeoutMs) : undefined
    try {
      setData(await api<T>(path, { cacheRead, signal: controller?.signal }))
      setError(null)
    } catch (reason) {
      if (controller?.signal.aborted) {
        if (!silent) setError("Сервер долго отвечает. Повторите загрузку раздела.")
        return
      }
      if (!silent) setData(null)
      setError(reason instanceof Error ? reason.message : "Не удалось загрузить данные.")
    } finally {
      if (timer !== undefined) window.clearTimeout(timer)
      if (!silent) setLoading(false)
    }
  }, [path, cacheRead, timeoutMs])

  useEffect(() => {
    void reload(false)
    if (!intervalMs || !path) return
    const timer = window.setInterval(() => {
      void reload(true)
    }, intervalMs)
    return () => window.clearInterval(timer)
  }, [reload, intervalMs, path])

  return { data, error, loading, reload, setData }
}

export async function downloadFile(url: string, filename: string) {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set("Authorization", `Token ${token}`)
  const response = await fetch(url, { headers })
  if (!response.ok) throw new ApiError("Файл не открылся.", response.status, null)
  const blob = await response.blob()
  const link = document.createElement("a")
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  URL.revokeObjectURL(link.href)
}
