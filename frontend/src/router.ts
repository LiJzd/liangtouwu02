import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from './pages/Dashboard.vue'
import Monitor from './pages/Monitor.vue'
import Alerts from './pages/Alerts.vue'
import GrowthCurve from './pages/GrowthCurve.vue'
import DailyBriefing from './pages/DailyBriefing.vue'
import PigBot from './pages/PigBot.vue'
import RemoteControl from './pages/RemoteControl.vue'
import Login from './pages/Login.vue'
import Layout from './Layout.vue'
import { AUTH_TOKEN_KEY } from './utils'

const routes = [
    {
        // 登录页在 Layout 之外：带侧边导航的登录页会让未认证用户看到
        // 一整套点进去只会 401 的入口。
        path: '/login',
        name: 'Login',
        component: Login,
        meta: { public: true }
    },
    {
        path: '/',
        component: Layout,
        children: [
            {
                path: '',
                redirect: '/dashboard'
            },
            {
                path: 'pig-bot',
                name: 'PigBot',
                component: PigBot
            },
            {
                path: 'dashboard',
                name: 'Dashboard',
                component: Dashboard
            },
            {
                path: 'anatomy',
                name: 'AnatomyDiagnosis',
                component: () => import('./pages/AnatomyDiagnosis.vue')
            },
            {
                path: 'monitor',
                name: 'Monitor',
                component: Monitor
            },
            {
                path: 'growth-curve',
                name: 'GrowthCurve',
                component: GrowthCurve
            },
            {
                path: 'daily-briefing',
                name: 'DailyBriefing',
                component: DailyBriefing
            },
            {
                path: 'alerts',
                name: 'Alerts',
                component: Alerts
            },
            {
                path: 'remote-control',
                name: 'RemoteControl',
                component: RemoteControl
            }
        ]
    },
    {
        path: '/:pathMatch(.*)*',
        redirect: '/dashboard'
    }
]

const router = createRouter({
    history: createWebHistory(import.meta.env.BASE_URL),
    routes
})

/**
 * 路由守卫。
 *
 * 这<b>不是</b>安全边界——真正的边界在服务端，令牌校验与 RBAC 都在那边。
 * 前端守卫只解决体验问题：没有它，未登录用户会看到一个各处都在报 401 的
 * 界面，而不是被引导去登录。
 *
 * 因此这里只检查"本地是否存有令牌"，不解析、不验签：前端解出来的声明是
 * 未经验证的，拿它做判断毫无意义。令牌真伪由服务端裁定，过期时响应
 * 拦截器会清掉它，下一次跳转即落回登录页。
 */
router.beforeEach((to) => {
    const isPublic = to.matched.some((record) => record.meta?.public)
    if (isPublic) {
        return true
    }

    if (localStorage.getItem(AUTH_TOKEN_KEY)) {
        return true
    }

    // 记下原目标，登录成功后送回去，避免用户重新找一遍入口。
    return { path: '/login', query: { redirect: to.fullPath } }
})

export default router
