import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { createAppRouter } from '@/router'
import { useSessionStore } from '@/stores/session'

describe('路由凭证检查', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
  })

  it('未填写凭证时跳转连接页并保留目标地址', async () => {
    const router = createAppRouter()
    await router.push('/assets')
    expect(router.currentRoute.value.name).toBe('setup')
    expect(router.currentRoute.value.query.redirect).toBe('/assets')
  })

  it('无凭证打开首页时进入连接页', async () => {
    const router = createAppRouter()
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('setup')
  })

  it('旧训练结果地址进入未找到页面', async () => {
    const router = createAppRouter()
    await router.push('/training-results')
    expect(router.currentRoute.value.name).toBe('not-found')
  })

  it('填写凭证后可以进入业务页面', async () => {
    useSessionStore().connect('test-token', 'project-1')
    const router = createAppRouter()
    await router.push('/tasks')
    expect(router.currentRoute.value.name).toBe('tasks')
  })
})
