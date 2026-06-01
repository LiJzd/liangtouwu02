import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiService } from './api'

describe('apiService chat gateway contract', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    const store = new Map<string, string>()
    vi.stubGlobal('localStorage', {
      getItem: vi.fn((key: string) => store.get(key) ?? null),
      setItem: vi.fn((key: string, value: string) => store.set(key, value)),
      removeItem: vi.fn((key: string) => store.delete(key)),
      clear: vi.fn(() => store.clear())
    })
  })

  it('posts web chat messages to the unified gateway with tenant header', async () => {
    localStorage.setItem('user_id', 'tenant-a')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ success: true, content: 'ok' })
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await apiService.chatWithPigBot(
      [{ role: 'user', content: 'PIG-001 最近有异常吗？' }],
      ['https://example.test/pig.jpg'],
      null,
      { trace_id: 'trace-1' }
    )

    expect(result).toEqual({ success: true, content: 'ok' })
    expect(fetchMock).toHaveBeenCalledTimes(1)

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/gateway/handle')
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({
      'Content-Type': 'application/json',
      'X-User-ID': 'tenant-a'
    })
    expect(JSON.parse(init.body)).toMatchObject({
      channel: 'web',
      user_id: 'tenant-a',
      image_urls: ['https://example.test/pig.jpg'],
      metadata: { trace_id: 'trace-1' }
    })
  })
})
