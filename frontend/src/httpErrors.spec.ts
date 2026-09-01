import { beforeEach, describe, expect, it, vi } from 'vitest'

import { extractHttpError, AUTH_TOKEN_KEY, AUTH_EXPIRED_EVENT } from './utils'

/**
 * HTTP 失败的分类
 * =====================================
 * 401 与 503 都拒绝了这次请求，区别在于<b>该不该结束会话</b>。
 *
 * 401 表示凭证不可用（缺失、过期、已吊销），清掉它并把用户送回登录页是对的。
 * 503 表示服务端暂时无法确认登录状态——凭证本身没问题。若把两者一视同仁，
 * 一次几秒钟的后端抖动会把所有在线用户踢到登录页，而那个登录请求同样需要
 * 刚刚不可用的后端才能成功。
 */

function stubLocalStorage() {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: vi.fn((key: string) => store.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => store.set(key, value)),
    removeItem: vi.fn((key: string) => store.delete(key)),
    clear: vi.fn(() => store.clear())
  })
  return store
}

describe('extractHttpError', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    stubLocalStorage()
    localStorage.setItem(AUTH_TOKEN_KEY, 'a.b.c')
    localStorage.setItem('user_info', '{}')
  })

  it('clears the credential on 401', () => {
    const info = extractHttpError({ response: { status: 401, data: {} } })

    expect(info.status).toBe(401)
    expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem('user_info')).toBeNull()
  })

  it('broadcasts an auth-expired event on 401 so the router can redirect', () => {
    const listener = vi.fn()
    window.addEventListener(AUTH_EXPIRED_EVENT, listener)

    extractHttpError({ response: { status: 401, data: {} } })

    // 只清凭证不跳转，用户会停在一个所有请求都失败、却看不出原因的页面上。
    expect(listener).toHaveBeenCalledOnce()
    window.removeEventListener(AUTH_EXPIRED_EVENT, listener)
  })

  it('keeps the credential on 503 and says the failure is temporary', () => {
    const info = extractHttpError({
      response: { status: 503, data: { message: '暂时无法确认登录状态', retryable: true } }
    })

    expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe('a.b.c')
    expect(info.message).toContain('稍后重试')
  })

  it('does not broadcast auth-expired on 503', () => {
    const listener = vi.fn()
    window.addEventListener(AUTH_EXPIRED_EVENT, listener)

    extractHttpError({ response: { status: 503, data: {} } })

    expect(listener).not.toHaveBeenCalled()
    window.removeEventListener(AUTH_EXPIRED_EVENT, listener)
  })

  it('keeps the credential on 403: re-logging in would not help', () => {
    const info = extractHttpError({ response: { status: 403, data: {} } })

    expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe('a.b.c')
    expect(info.message).toContain('无权')
  })

  it('flags a request that never reached the server as a network error', () => {
    const info = extractHttpError({ message: 'Network Error' })

    expect(info.isNetworkError).toBe(true)
    // 没到服务端，谈不上凭证有问题。
    expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe('a.b.c')
  })
})
