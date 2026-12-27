import { demoApi } from './demo'

export const TOKEN_KEY = 'tomato_admin_token'

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = sessionStorage.getItem(TOKEN_KEY)

  if (!token && !['/api/auth/login', '/ready', '/openapi.json'].includes(path)) {
    return demoApi(path, options) as T
  }

  const headers = new Headers(options.headers)

  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  if (options.body) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(path, {
    ...options,
    headers,
  })

  const data = await response.json().catch(() => null)

  if (!response.ok) {
    if (response.status === 401 && path !== '/api/auth/login') {
      window.dispatchEvent(new Event('tomato-expired'))
    }

    throw new Error(
      typeof data?.error?.message === 'string'
        ? data.error.message
        : typeof data?.detail === 'string'
          ? data.detail
          : `Request failed (${response.status})`,
    )
  }

  return data as T
}

export async function apiList<T>(path: string): Promise<T[]> {
  const data = await api<T[] | { teams?: T[], items?: T[] }>(path)

  if (Array.isArray(data)) return data

  return data.teams ?? data.items ?? []
}

export function query(
  values: Record<string, string | number | undefined>,
) {
  const params = new URLSearchParams()

  Object.entries(values).forEach(([key, value]) => {
    if (value !== undefined && value !== '') {
      params.set(key, String(value))
    }
  })

  return `?${params.toString()}`
}

export function count(value: number | string | undefined) {
  return Intl.NumberFormat('en-IN', {
    notation: 'compact',
    maximumFractionDigits: 2,
  }).format(Number(value ?? 0))
}

export function money(value: number | string | undefined) {
  const n = Number(value ?? 0)

  return Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: n > 0 && n < 1 ? 5 : 2,
  }).format(n)
}

export function latency(value: number | string | null | undefined) {
  if (value === null || value === undefined) return '--'

  const n = Number(value)

  return n >= 1000
    ? `${(n / 1000).toFixed(2)} s`
    : `${Math.round(n)} ms`
}

export function providerLabel(value: string) {
  const labels: Record<string, string> = {
    gemini: 'Gemini',
    groq: 'Groq',
    cache: 'Cache',
    unknown: 'Unknown',
  }

  return labels[value] ?? value
}

export function exportJSON(value: unknown, filename: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], {
      type: 'application/json',
    }),
  )

  const link = document.createElement('a')
  link.href = url
  link.download = filename

  link.click()

  setTimeout(() => URL.revokeObjectURL(url), 1000)
}