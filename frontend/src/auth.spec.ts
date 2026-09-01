import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * 前端认证接线
 * =====================================
 * 服务端切到严格 JWT 模式后，前端必须在请求上带 Authorization。此前它只带
 * X-User-ID（一个任何人都能改写的自述请求头），且登录成功后<b>没有任何代码
 * 保存令牌</b>——两者叠加的表现是"登录成功，然后处处 401"。
 *
 * 这里锁定三件事：登录会持久化令牌、原生 fetch 调用会带上令牌、退出会清除它。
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

describe('frontend auth wiring', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.resetModules()
    stubLocalStorage()
  })

  it('persists the token returned by /auth/login', async () => {
    const post = vi.fn().mockResolvedValue({
      data: {
        code: 200,
        message: 'ok',
        data: {
          token: 'header.payload.signature',
          type: 'Bearer',
          username: 'farmer_zhang',
          role: 'FARMER',
          tenantId: 'tenant_jinhua_01'
        }
      }
    })
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    const { apiService } = await import('./api')
    await apiService.login('farmer_zhang', 'correct-horse')

    expect(localStorage.getItem('auth_token')).toBe('header.payload.signature')
    // 租户取服务端签发的声明，而不是前端自己填的值。
    expect(localStorage.getItem('user_id')).toBe('tenant_jinhua_01')
    expect(JSON.parse(localStorage.getItem('user_info')!)).toMatchObject({
      username: 'farmer_zhang',
      role: 'FARMER'
    })
  })

  it('does not store anything when login fails without a token', async () => {
    const post = vi.fn().mockResolvedValue({
      data: { code: 401, message: '用户名或密码错误', data: null }
    })
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    const { apiService } = await import('./api')
    await apiService.login('farmer_zhang', 'wrong')

    expect(localStorage.getItem('auth_token')).toBeNull()
  })

  it('sends Authorization on raw fetch calls once a token exists', async () => {
    vi.doMock('./utils', () => ({
      default: { post: vi.fn(), get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'a.b.c')
    localStorage.setItem('user_id', 'tenant-a')

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ success: true, content: 'ok' })
    })
    vi.stubGlobal('fetch', fetchMock)

    const { apiService } = await import('./api')
    await apiService.chatWithPigBot([{ role: 'user', content: 'hi' }], [], null, {})

    const [, init] = fetchMock.mock.calls[0]
    expect(init.headers).toMatchObject({
      'Content-Type': 'application/json',
      Authorization: 'Bearer a.b.c'
    })
  })

  it('omits Authorization entirely when no token is stored', async () => {
    vi.doMock('./utils', () => ({
      default: { post: vi.fn(), get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ success: true, content: 'ok' })
    })
    vi.stubGlobal('fetch', fetchMock)

    const { apiService } = await import('./api')
    await apiService.chatWithPigBot([{ role: 'user', content: 'hi' }], [], null, {})

    const [, init] = fetchMock.mock.calls[0]
    // 发一个 "Bearer null" 会让服务端把它当作格式错误的令牌处理，
    // 而不是当作"未认证"，两者的排障路径完全不同。
    expect(init.headers.Authorization).toBeUndefined()
  })

  it('logout clears the token', async () => {
    vi.doMock('./utils', () => ({
      default: {
        post: vi.fn().mockResolvedValue({ data: { data: { revoked: true } } }),
        get: vi.fn(),
        put: vi.fn(),
        delete: vi.fn()
      },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'a.b.c')
    localStorage.setItem('user_info', '{}')

    const { apiService } = await import('./api')
    expect(apiService.isAuthenticated()).toBe(true)

    await apiService.logout()

    expect(apiService.isAuthenticated()).toBe(false)
    expect(localStorage.getItem('user_info')).toBeNull()
  })

  it('logout asks the server to revoke the token, not just the browser copy', async () => {
    const post = vi.fn().mockResolvedValue({ data: { data: { revoked: true } } })
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'a.b.c')

    const { apiService } = await import('./api')
    const result = await apiService.logout()

    // 只清 localStorage 是不够的：此前被复制走的令牌副本在到期前仍然可用。
    expect(post).toHaveBeenCalledWith('/auth/logout')
    expect(result.revoked).toBe(true)
  })

  it('logout still clears local state when the server call fails', async () => {
    const post = vi.fn().mockRejectedValue(new Error('network down'))
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'a.b.c')
    localStorage.setItem('user_info', '{}')

    const { apiService } = await import('./api')
    const result = await apiService.logout()

    // 网络失败也要退出本地会话，否则用户卡在"点了退出仍是登录态"。
    expect(apiService.isAuthenticated()).toBe(false)
    // 但不能谎称已吊销——服务端那一份可能还有效。
    expect(result.revoked).toBe(false)
  })

  it('logout does not call the server when no token is held', async () => {
    const post = vi.fn()
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    const { apiService } = await import('./api')
    const result = await apiService.logout()

    expect(post).not.toHaveBeenCalled()
    expect(result.revoked).toBe(false)
  })

  // ------------------------------------------------------------------
  // 续期
  // ------------------------------------------------------------------

  it('refresh replaces the stored token', async () => {
    const post = vi.fn().mockResolvedValue({
      data: {
        code: 200,
        data: {
          token: 'renewed.token.signature',
          username: 'farmer_zhang',
          role: 'FARMER',
          tenantId: 'tenant_jinhua_01',
          sessionExpiresIn: 30000
        }
      }
    })
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'old.token.signature')

    const { apiService } = await import('./api')
    const result = await apiService.refreshToken()

    expect(post).toHaveBeenCalledWith('/auth/refresh')
    expect(localStorage.getItem('auth_token')).toBe('renewed.token.signature')
    expect(result?.sessionExpiresIn).toBe(30000)
  })

  it('refresh overwrites the cached role, so a demotion takes effect', async () => {
    // 服务端续期时会重新读库。账号已从 ADMIN 降为 FARMER，若此处只换令牌
    // 不换 user_info，界面会继续按 ADMIN 渲染菜单。
    const post = vi.fn().mockResolvedValue({
      data: {
        code: 200,
        data: {
          token: 'renewed.token.signature',
          username: 'was_admin',
          role: 'FARMER',
          tenantId: 'tenant_jinhua_01',
          sessionExpiresIn: 30000
        }
      }
    })
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'old.token.signature')
    localStorage.setItem('user_info', JSON.stringify({ username: 'was_admin', role: 'ADMIN' }))

    const { apiService } = await import('./api')
    await apiService.refreshToken()

    expect(JSON.parse(localStorage.getItem('user_info')!).role).toBe('FARMER')
  })

  it('refresh does not call the server when no token is held', async () => {
    const post = vi.fn()
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    const { apiService } = await import('./api')

    expect(await apiService.refreshToken()).toBeNull()
    expect(post).not.toHaveBeenCalled()
  })

  it('refresh discards the new token when the user logged out mid-flight', async () => {
    // 续期请求发出后用户点了退出：响应带回的令牌是吊销之前签发的，jti 与被
    // 吊销的那个不同，因此仍然有效。写回去会让界面显示已登出而 localStorage
    // 里躺着一枚可用凭证，下次打开页面被静默重新登录。
    let resolveRefresh: (value: any) => void = () => {}
    const post = vi.fn().mockImplementation(
      () => new Promise((resolve) => { resolveRefresh = resolve })
    )
    vi.doMock('./utils', () => ({
      default: { post, get: vi.fn(), put: vi.fn(), delete: vi.fn() },
      AUTH_TOKEN_KEY: 'auth_token'
    }))

    localStorage.setItem('auth_token', 'old.token.signature')

    const { apiService } = await import('./api')
    const pending = apiService.refreshToken()

    // 请求在途期间登出。
    localStorage.removeItem('auth_token')

    resolveRefresh({
      data: { code: 200, data: { token: 'renewed.token.signature', sessionExpiresIn: 30000 } }
    })

    expect(await pending).toBeNull()
    expect(localStorage.getItem('auth_token')).toBeNull()
  })
})
