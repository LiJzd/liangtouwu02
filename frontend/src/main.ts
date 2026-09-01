import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './index.css'
import { revealDirective } from './directives/reveal'
import { AUTH_EXPIRED_EVENT } from './utils'
import { startSessionRenewal, stopSessionRenewal } from './sessionRenewal'

const app = createApp(App)

app.use(router)
app.directive('reveal', revealDirective)

/**
 * 令牌失效时送用户回登录页。
 *
 * 拦截器只负责清掉凭证并广播事件，跳转在这里做：拦截器所在的 utils.ts
 * 已被 router.ts 引用，反向再 import router 会形成循环依赖。
 *
 * 带上 redirect 参数，登录后可回到原来的位置。已经在登录页时不再跳转，
 * 否则页面上任何一个后台请求返回 401 都会把用户填了一半的表单刷掉。
 */
window.addEventListener(AUTH_EXPIRED_EVENT, () => {
  // 会话已经结束，再续期只会得到同一个 401。
  stopSessionRenewal()

  const current = router.currentRoute.value
  if (current.path === '/login') {
    return
  }
  void router.replace({ path: '/login', query: { redirect: current.fullPath } })
})

/**
 * 启动静默续期。
 *
 * 刷新页面时手上的令牌可能已经过了续期点——浏览器关闭期间没有定时器在跑——
 * 所以这里无条件启动，由 startSessionRenewal 自行判断是否需要立即续期。
 * 没有令牌时它会直接停下，等登录后再启动。
 */
startSessionRenewal()

app.mount('#app')
