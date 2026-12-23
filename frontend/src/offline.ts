const listeners = new Set<() => void>()
let count = 0

export function isLoginRequest(path: string) {
  return /^\/api\/auth\/(?:demo-)?login\/?(?:[?#]|$)/.test(path)
}

type FilePart = { name: string; type: string; buffer: ArrayBuffer }
type Entry = {
  id: string
  path: string
  method: string
  idempotencyKey: string
  json?: unknown
  form?: Array<{ key: string; text?: string; file?: FilePart }>
}

function notify() {
  listeners.forEach((listener) => listener())
}

function database() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("ritual-offline", 1)
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains("outbox")) {
        request.result.createObjectStore("outbox", { keyPath: "id" })
      }
      if (!request.result.objectStoreNames.contains("reads")) {
        request.result.createObjectStore("reads")
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function entries() {
  const db = await database()
  return new Promise<Entry[]>((resolve, reject) => {
    const tx = db.transaction("outbox", "readonly")
    const request = tx.objectStore("outbox").getAll()
    request.onsuccess = () => resolve((request.result as Entry[]).sort((a, b) => a.id.localeCompare(b.id)))
    request.onerror = () => reject(request.error)
  })
}

export function outboxCount() {
  return count
}

export function subscribeOutbox(listener: () => void) {
  listeners.add(listener)
  void entries()
    .then((rows) => {
      count = rows.length
      notify()
    })
    .catch(() => undefined)
  return () => listeners.delete(listener)
}

async function put(entry: Entry) {
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("outbox", "readwrite")
    tx.objectStore("outbox").put(entry)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
  count += 1
  notify()
}

async function remove(id: string) {
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("outbox", "readwrite")
    tx.objectStore("outbox").delete(id)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
  count = Math.max(0, count - 1)
  notify()
}

export async function enqueue(path: string, method: string, idempotencyKey: string, body?: unknown, form?: FormData) {
  if (isLoginRequest(path)) throw new Error("Для входа нужен интернет.")
  const entry: Entry = { id: crypto.randomUUID(), path, method, idempotencyKey }
  if (form) {
    const parts: Entry["form"] = []
    for (const [key, value] of form.entries()) {
      if (value instanceof File) {
        parts.push({ key, file: { name: value.name, type: value.type, buffer: await value.arrayBuffer() } })
      } else {
        parts.push({ key, text: String(value) })
      }
    }
    entry.form = parts
  } else {
    entry.json = body
  }
  await put(entry)
}

export async function remember(path: string, data: unknown) {
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("reads", "readwrite")
    tx.objectStore("reads").put(data, path)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
}

export async function recall<T>(path: string): Promise<T | null> {
  const db = await database()
  return new Promise((resolve, reject) => {
    const tx = db.transaction("reads", "readonly")
    const request = tx.objectStore("reads").get(path)
    request.onsuccess = () => resolve((request.result as T) ?? null)
    request.onerror = () => reject(request.error)
  })
}

// Older versions could queue sign-in data. Leave all business operations intact.
export async function discardQueuedLogins() {
  const db = await database()
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction("outbox", "readwrite")
      const request = tx.objectStore("outbox").openCursor()
      request.onsuccess = () => {
        const cursor = request.result
        if (!cursor) return
        if (isLoginRequest(cursor.value.path)) cursor.delete()
        cursor.continue()
      }
      tx.oncomplete = () => resolve()
      tx.onabort = () => reject(tx.error)
    })
  } finally {
    db.close()
  }
}

let flushing = false

export async function flushOutbox() {
  if (flushing || (typeof navigator !== "undefined" && !navigator.onLine)) return
  flushing = true
  try {
    const token = sessionStorage.getItem("ritual.token")
    for (const row of await entries()) {
      if (isLoginRequest(row.path)) {
        await remove(row.id)
        continue
      }
      const headers = new Headers()
      if (token) headers.set("Authorization", `Token ${token}`)
      headers.set("Idempotency-Key", row.idempotencyKey)
      let body: BodyInit | undefined
      if (row.form) {
        const form = new FormData()
        for (const part of row.form) {
          if (part.file) form.append(part.key, new File([part.file.buffer], part.file.name, { type: part.file.type }))
          else form.append(part.key, part.text ?? "")
        }
        body = form
      } else if (row.json !== undefined) {
        headers.set("Content-Type", "application/json")
        body = JSON.stringify(row.json)
      }
      try {
        const response = await fetch(row.path, { method: row.method, headers, body })
        if (response.status >= 500) break
        await remove(row.id)
      } catch {
        break
      }
    }
  } finally {
    flushing = false
  }
}

export function rememberOnline(flush: () => void) {
  void flush()
}
