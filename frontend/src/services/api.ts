interface ApiRequestOptions {
  method?: 'GET' | 'POST' | 'PATCH'
  body?: unknown
}

function getCsrfToken(): string | null {
  const cookie = document.cookie.split('; ').find((item) => item.startsWith('csrftoken='))

  return cookie ? decodeURIComponent(cookie.slice('csrftoken='.length)) : null
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers = new Headers({ Accept: 'application/json' })
  let body: string | undefined

  if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(options.body)
  }

  if (method !== 'GET') {
    const csrfToken = getCsrfToken()
    if (!csrfToken) {
      throw new Error('Brak tokenu bezpieczeństwa. Odśwież stronę i spróbuj ponownie.')
    }
    headers.set('X-CSRFToken', csrfToken)
  }

  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body,
    credentials: 'same-origin',
  })
  const data: unknown = await response.json()

  if (!response.ok) {
    const detail =
      typeof data === 'object' &&
      data !== null &&
      'detail' in data &&
      typeof data.detail === 'string'
        ? data.detail
        : `Błąd serwera (${response.status}).`
    throw new Error(detail)
  }

  return data as T
}
