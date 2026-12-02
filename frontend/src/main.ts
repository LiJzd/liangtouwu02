import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './index.css'
import { revealDirective } from './directives/reveal'
import { magneticDirective, springTiltDirective } from './composables/useSpringTilt'
import { AUTH_EXPIRED_EVENT } from './utils'
import { startSessionRenewal, stopSessionRenewal } from './sessionRenewal'

const app = createApp(App)

app.use(router)
app.directive('reveal', revealDirective)
app.directive('spring-tilt', springTiltDirective)
app.directive('magnetic', magneticDirective)

window.addEventListener(AUTH_EXPIRED_EVENT, () => {
  stopSessionRenewal()

  const current = router.currentRoute.value
  if (current.path === '/login') {
    return
  }
  void router.replace({ path: '/login', query: { redirect: current.fullPath } })
})

startSessionRenewal()

app.mount('#app')
