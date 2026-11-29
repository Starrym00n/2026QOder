import { createRouter, createWebHashHistory, createWebHistory } from 'vue-router'

import { isDemoMode } from '@/demo/config'
import { useSessionStore } from '@/stores/session'

import { ROUTES } from './routes'

/**
 * 创建应用路由。
 *
 * 守卫只判断“是否已填写令牌与项目”，不校验其有效性：凭证正确性由后端
 * 判定，前端提前放行会让 401/403 在页面上可见，而不是悄悄跳转。
 * 静态演示模式只开放病害识别与操作文档，其余入口回到识别页，避免评委
 * 打开依赖后端的页面却看到连接失败。演示构建使用 hash 路由：即使托管
 * 平台没有 SPA 回退，刷新 `/#/recognition` 也只会请求站点根路径。
 */
export function createAppRouter() {
  const demo = isDemoMode()
  const router = createRouter({
    history: demo ? createWebHashHistory() : createWebHistory(),
    routes: [...ROUTES],
    scrollBehavior: () => ({ top: 0 }),
  })

  router.beforeEach((to) => {
    if (demo) {
      const allowed = new Set(['recognition', 'manual', 'not-found'])
      return allowed.has(String(to.name ?? '')) ? true : { name: 'recognition' }
    }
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
