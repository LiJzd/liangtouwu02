import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * 路由守卫
 * =====================================
 * 这不是安全边界——真正的边界在服务端。守卫解决的是体验问题：没有它，
 * 未登录用户会停在一个每个请求都 401、却看不出原因的界面上。
 *
 * 这里把所有页面组件替换成占位符，只测跳转逻辑本身，避免把 Dashboard 等
 * 重组件（以及它们的图表依赖）拖进来。
 */

const STUB = { template: '<div />' }

vi.mock('./pages/Dashboard.vue', () => ({ default: STUB }))
vi.mock('./pages/Monitor.vue', () => ({ default: STUB }))
vi.mock('./pages/Alerts.vue', () => ({ default: STUB }))
vi.mock('./pages/GrowthCurve.vue', () => ({ default: STUB }))
vi.mock('./pages/DailyBriefing.vue', () => ({ default: STUB }))
vi.mock('./pages/PigBot.vue', () => ({ default: STUB }))
vi.mock('./pages/RemoteControl.vue', () => ({ default: STUB }))
vi.mock('./pages/Login.vue', () => ({ default: STUB }))
vi.mock('./Layout.vue', () => ({ default: { template: '<router-view />' } }))

function stubLocalStorage() {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: vi.fn((k: string) => store.get(k) ?? null),
    setItem: vi.fn((k: string, v: string) => store.set(k, v)),
    removeItem: vi.fn((k: string) => store.delete(k)),
    clear: vi.fn(() => store.clear())
  })
  return store
}

async function freshRouter() {
  vi.resetModules()
  const { default: router } = await import('./router')
  return router
}

describe('router auth guard', () => {
  beforeEach(() => {
    stubLocalStorage()
  })

  it('redirects an unauthenticated visit to the login page', async () => {
    const router = await freshRouter()

    await router.push('/dashboard')

    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('remembers the original destination so login can return to it', async () => {
    const router = await freshRouter()

    await router.push('/alerts')

    expect(router.currentRoute.value.query.redirect).toBe('/alerts')
  })

  it('lets an authenticated visit through', async () => {
    localStorage.setItem('auth_token', 'a.b.c')
    const router = await freshRouter()

    await router.push('/dashboard')

    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it('allows the login page itself without a token', async () => {
    const router = await freshRouter()

    await router.push('/login')

    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('guards every business route, not just the dashboard', async () => {
    const router = await freshRouter()
    const routes = ['/anatomy', '/monitor', '/growth-curve', '/daily-briefing',
      '/alerts', '/remote-control', '/pig-bot']

    for (const path of routes) {
      await router.push(path)
      expect(router.currentRoute.value.path, `${path} 未被守卫拦下`).toBe('/login')
    }
  })

  it('sends an unauthenticated root visit to login rather than looping on the redirect', async () => {
    const router = await freshRouter()

    await router.push('/')

    // '/' 会先 redirect 到 /dashboard，再被守卫拦下。若守卫与 redirect
    // 配合有误，这里会表现为跳转次数超限而抛错。
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('redirects unknown paths like /smart-barn to /dashboard when authenticated', async () => {
    localStorage.setItem('auth_token', 'a.b.c')
    const router = await freshRouter()

    await router.push('/smart-barn')

    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it('redirects unknown paths to /login via /dashboard when unauthenticated', async () => {
    const router = await freshRouter()

    await router.push('/smart-barn')

    expect(router.currentRoute.value.path).toBe('/login')
  })
})
