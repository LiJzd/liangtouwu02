import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Login from './Login.vue'

/**
 * 登录页
 * =====================================
 * 服务端切到严格 JWT 后，这是整个前端唯一能拿到令牌的入口，此前它并不存在。
 */

const replace = vi.fn()
let currentQuery: Record<string, string> = {}

vi.mock('vue-router', () => ({
  useRouter: () => ({ replace }),
  useRoute: () => ({ query: currentQuery })
}))

const login = vi.fn()
vi.mock('../api', () => ({
  apiService: {
    login: (...args: unknown[]) => login(...args)
  }
}))

function stubLocalStorage() {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: vi.fn((k: string) => store.get(k) ?? null),
    setItem: vi.fn((k: string, v: string) => store.set(k, v)),
    removeItem: vi.fn((k: string) => store.delete(k)),
    clear: vi.fn(() => store.clear())
  })
}

async function fillAndSubmit(wrapper: any, username: string, password: string) {
  await wrapper.find('#login-username').setValue(username)
  await wrapper.find('#login-password').setValue(password)
  await wrapper.find('form').trigger('submit')
  await wrapper.vm.$nextTick()
  await wrapper.vm.$nextTick()
}

describe('Login.vue', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    currentQuery = {}
    stubLocalStorage()
  })

  it('navigates to the dashboard after a successful login', async () => {
    login.mockResolvedValue({ code: 200, data: { token: 'a.b.c' }, message: 'ok' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'farmer_zhang', 'correct-horse')

    expect(login).toHaveBeenCalledWith('farmer_zhang', 'correct-horse')
    expect(replace).toHaveBeenCalledWith('/dashboard')
  })

  it('returns the user to the page they were originally heading for', async () => {
    currentQuery = { redirect: '/alerts' }
    login.mockResolvedValue({ code: 200, data: { token: 'a.b.c' }, message: 'ok' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'admin', 'password')

    expect(replace).toHaveBeenCalledWith('/alerts')
  })

  it('shows the server message verbatim on failure and does not navigate', async () => {
    // 服务端对"账号不存在"与"口令错误"返回同一句话；前端如实展示，
    // 不得自行区分，否则又成了用户名枚举工具。
    login.mockRejectedValue({ status: 401, message: '登录状态已失效，请重新登录' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'admin', 'wrong')

    expect(replace).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('登录状态已失效')
  })

  it('surfaces a business-level failure that arrives with HTTP 200', async () => {
    login.mockResolvedValue({ code: 401, data: null, message: '用户名或密码错误' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'ghost', 'whatever')

    expect(replace).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('用户名或密码错误')
  })

  it('does not call the API when a field is empty', async () => {
    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, '   ', '')

    expect(login).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('请输入账号与口令')
  })

  it('clears the password field after submitting', async () => {
    login.mockResolvedValue({ code: 401, data: null, message: '用户名或密码错误' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'admin', 'secret-value')

    // 失败后仍留着明文口令，等于把它暴露给之后任何能读 DOM 的脚本。
    expect((wrapper.find('#login-password').element as HTMLInputElement).value).toBe('')
  })

  it('marks the error message as an alert so screen readers announce it', async () => {
    login.mockResolvedValue({ code: 401, data: null, message: '用户名或密码错误' })

    const wrapper = mount(Login)
    await fillAndSubmit(wrapper, 'admin', 'wrong')

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('uses a password input so the value is masked', () => {
    const wrapper = mount(Login)
    expect(wrapper.find('#login-password').attributes('type')).toBe('password')
  })
})
