import { createRouter, createWebHistory } from 'vue-router'

import { useSessionStore } from '@/stores/session'

import { ROUTES } from './routes'

/**
 * 创建应用路由。
 *
 * 守卫只判断“是否已填写令牌与项目”，不校验其有效性：凭证正确性由后端
 * 判定，前端提前放行会让 401/403 在页面上可见，而不是悄悄跳转。
 */
export function createAppRouter() {
  const router = createRouter({
    history: createWebHistory(),
    routes: [...ROUTES],
    scrollBehavior: () => ({ top: 0 }),
  })

  router.beforeEach((to) => {
    const session = useSessionStore()
    if (to.meta.requiresCredentials !== true) return true
    if (session.hasCredentials) return true
    return { name: 'setup', query: { redirect: to.fullPath } }
  })

  router.afterEach((to) => {
    const title = typeof to.meta.title === 'string' ? to.meta.title : ''
    document.title = title ? `${title} · 桥智巡` : '桥智巡'
  })

  return router
}
