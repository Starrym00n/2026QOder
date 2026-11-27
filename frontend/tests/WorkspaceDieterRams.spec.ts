import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import { resetWorkspaceState } from '@/composables/useWorkspaceState'
import { createAppRouter } from '@/router'
import { useSessionStore } from '@/stores/session'

describe('博朗光学工作台、项目概览解码动效与全链路功能回归', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
    resetWorkspaceState()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    resetWorkspaceState()
  })

  it('校验精简主页、去除待接入徽标、恢复标题解码与游标动效、暗室联动与会话编辑', async () => {
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('/training-recipes')) {
        return new Response(JSON.stringify([]), { status: 200 })
      }
      return new Response(
        JSON.stringify({
          status: 'ok',
          stage: 'foundation',
          training_dispatch: 'not_configured',
        }),
        { status: 200 },
      )
    })
    vi.stubGlobal('fetch', fetchMock)

    const projectId = 'local-0e680b8e06b2484e'
    useSessionStore().connect('dev-token-01', projectId)

    const router = createAppRouter()
    await router.push('/')
    await router.isReady()

    const wrapper = mount(App, {
      global: { plugins: [router] },
      attachTo: document.body,
    })
    await flushPromises()

    // 1. 左侧导航无“待接入”照搬徽标，且保留 GSAP 游标与动态背景点阵
    expect(wrapper.get('aside.rail').text()).not.toContain('待接入')
    expect(wrapper.find('.nav-vernier').exists()).toBe(true)
    expect(wrapper.find('canvas.particle-canvas').exists()).toBe(true)
    expect(wrapper.find('.sim-switch').exists()).toBe(false)

    // 2. 项目概览恢复 PageHeader + DecryptedText 标题切换解码效果
    expect(wrapper.find('h1 [aria-label="项目概览"]').exists()).toBe(true)
    await router.push('/models')
    await flushPromises()
    expect(wrapper.find('h1 [aria-label="模型与训练"]').exists()).toBe(true)

    await router.push('/')
    await flushPromises()
    expect(wrapper.find('h1 [aria-label="项目概览"]').exists()).toBe(true)

    // 3. 真实健康检查字段呈现，且项目 ID 严格出现 2 次
    expect(wrapper.text()).toContain('后端连通')
    expect(wrapper.text()).toContain('foundation')
    expect(wrapper.text()).toContain('未配置')
    expect(wrapper.text().split(projectId).length - 1).toBe(2)

    // 4. 暗室一键联动 3D 视口与拓扑凹槽
    const themeBtn = wrapper.get('button.theme-toggle-btn')
    await themeBtn.trigger('click')
    expect(themeBtn.text()).toContain('明室图纸')
    expect(wrapper.get('.viewport-stage').classes()).toContain('darkroom')
    expect(wrapper.get('.topology-bay').classes()).toContain('dark-plate')

    // 5. 拓扑节点切换检视、轮询间隔切换与 R 键触发刷新
    await wrapper.get('[data-node="worker"]').trigger('click')
    expect(wrapper.get('.bay-telemetry').text()).toContain('03 独立 Worker 训推进程')

    const interval15 = wrapper
      .findAll('button.interval-opt')
      .find((btn) => btn.text().trim() === '15s')!
    await interval15.trigger('click')
    expect(interval15.classes()).toContain('active')

    const callsBeforeKey = fetchMock.mock.calls.length
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'r' }))
    await flushPromises()
    expect(fetchMock.mock.calls.length).toBeGreaterThan(callsBeforeKey)

    // 6. 3D 视口内独立开启点位标注并聚焦
    const pinToggle = wrapper
      .findAll('button.vp-btn')
      .find((btn) => btn.text().includes('点位标注'))!
    await pinToggle.trigger('click')
    expect(wrapper.findAll('button.defect-pin.visible').length).toBe(3)

    // 7. 底部会话坞打开 SessionModal 原位更新项目标识
    await wrapper.get('button.dock-main-btn').trigger('click')
    const modalInput = document.body.querySelector<HTMLInputElement>('#modalProjectInput')
    expect(modalInput).not.toBeNull()
    if (modalInput) {
      modalInput.value = 'project-bridge-02'
      modalInput.dispatchEvent(new Event('input'))
    }
    const modalForm = document.body.querySelector<HTMLFormElement>('form.modal-form')
    modalForm?.dispatchEvent(new Event('submit', { cancelable: true }))
    await flushPromises()
    expect(useSessionStore().projectId).toBe('project-bridge-02')

    wrapper.unmount()
  })
})
