import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import OperationManual from '@/components/OperationManual.vue'
import ParticleBackground from '@/components/ParticleBackground.vue'
import { createAppRouter } from '@/router'
import { useSessionStore } from '@/stores/session'
import ManualView from '@/views/ManualView.vue'

describe('独立操作文档网页、鼠标视差登录页与粒子背景集成验证', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('右上角操作文档入口渲染为新标签页独立链接（/manual, target=_blank）', () => {
    const wrapper = mount(OperationManual)
    const trigger = wrapper.get('a.manual-trigger')
    expect(trigger.text()).toContain('操作文档')
    expect(trigger.attributes('href')).toBe('/manual')
    expect(trigger.attributes('target')).toBe('_blank')
    expect(trigger.attributes('rel')).toContain('noopener')
    wrapper.unmount()
  })

  it('独立操作文档页面（/manual）支持4个章节切换与预览截图渲染', async () => {
    const router = createAppRouter()
    await router.push('/manual')
    await router.isReady()

    const wrapper = mount(ManualView, {
      global: { plugins: [router] },
    })

    expect(wrapper.text()).toContain('连接后端与凭证校验')
    expect(wrapper.get('img.shot-img').attributes('src')).toBe('/manual/setup.png')

    const tabs = wrapper.findAll('[role="tab"]')
    expect(tabs.length).toBe(4)

    await tabs[1]!.trigger('click')
    expect(wrapper.text()).toContain('项目概览与健康轮询')
    expect(wrapper.get('img.shot-img').attributes('src')).toBe('/manual/overview.png')

    await tabs[2]!.trigger('click')
    expect(wrapper.text()).toContain('模型配方查询与训练计划校验')
    expect(wrapper.get('img.shot-img').attributes('src')).toBe('/manual/models.png')

    await tabs[3]!.trigger('click')
    expect(wrapper.text()).toContain('跨端接口状态与复核边界核查')
    expect(wrapper.get('img.shot-img').attributes('src')).toBe('/manual/endpoints.png')

    wrapper.unmount()
  })

  it('粒子背景在无 2D Canvas 上下文测试环境下安全降级', () => {
    const wrapper = mount(ParticleBackground)
    expect(wrapper.find('canvas.particle-canvas').exists()).toBe(true)
    wrapper.unmount()
  })

  it('登录页支持鼠标跟随视差属性更新，且未登录/已登录路由与操作手册独立页均正常工作', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: 'ok',
            stage: 'foundation',
            training_dispatch: 'not_configured',
          }),
          { status: 200 },
        ),
      ),
    )

    const router = createAppRouter()
    await router.push('/setup')
    await router.isReady()

    const wrapper = mount(App, {
      global: { plugins: [router] },
    })

    expect(document.title).toBe('连接后端 · 桥智巡')
    expect(wrapper.find('canvas.particle-canvas').exists()).toBe(true)
    expect(wrapper.find('.holo-stage').exists()).toBe(true)
    expect(wrapper.find('a.manual-trigger').attributes('target')).toBe('_blank')

    // 触发鼠标移动事件验证视差变量更新
    await wrapper.get('.setup').trigger('mousemove', { clientX: 320, clientY: 200 })
    expect(wrapper.get('.setup').attributes('style')).toContain('--mx:')

    // 未登录直接访问独立操作手册页面 /manual 不被拦截
    await router.push('/manual')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('manual')
    expect(document.title).toBe('操作文档 · 桥智巡')
    expect(wrapper.text()).toContain('独立操作手册网页')

    // 登录后进入项目概览工作台
    useSessionStore().connect('dev-token-01', 'project-1')
    await router.push('/')
    await flushPromises()

    expect(wrapper.find('aside.rail').exists()).toBe(true)
    expect(wrapper.find('header.topbar').exists()).toBe(true)
    expect(wrapper.find('a.manual-trigger').attributes('href')).toBe('/manual')
    expect(wrapper.text()).toContain('后端连通')
    expect(wrapper.text()).toContain('foundation')

    wrapper.unmount()
  })
})
