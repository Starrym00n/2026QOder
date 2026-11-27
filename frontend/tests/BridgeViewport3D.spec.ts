import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'

import BridgeViewport3D from '@/components/BridgeViewport3D.vue'
import { resetWorkspaceState } from '@/composables/useWorkspaceState'

describe('BridgeViewport3D 正交斜拉桥视口与交互回归', () => {
  beforeEach(() => {
    resetWorkspaceState()
  })

  afterEach(() => {
    resetWorkspaceState()
  })

  it('无 WebGL 环境下安全降级为正交线框骨架，离线态呈现 STANDBY', async () => {
    const wrapper = mount(BridgeViewport3D, {
      props: { mode: 'offline', darkroom: false },
    })
    await nextTick()

    expect(wrapper.find('.webgl-fallback').exists()).toBe(true)
    expect(wrapper.text()).toContain('STANDBY')
    expect(wrapper.find('.viewport-stage').classes()).not.toContain('darkroom')

    wrapper.unmount()
  })

  it('支持在视口工具栏独立开启点位标注、点击聚焦、恢复全景与暗室/轮廓线切换', async () => {
    const wrapper = mount(BridgeViewport3D, {
      props: { mode: 'online', darkroom: true },
    })

    expect(wrapper.find('.viewport-stage').classes()).toContain('darkroom')
    expect(wrapper.findAll('button.defect-pin.visible').length).toBe(0)

    const pinToggle = wrapper.findAll('.vp-btn')[0]!
    expect(pinToggle.text()).toContain('点位标注')
    await pinToggle.trigger('click')

    const pins = wrapper.findAll('button.defect-pin.visible')
    expect(pins.length).toBe(3)

    await pins[0]!.trigger('click')
    expect(pins[0]!.classes()).toContain('focused')
    expect(wrapper.text()).toContain('CRACK-01 · 主跨梁面区域')
    expect(wrapper.find('.reset-inline-btn').exists()).toBe(true)

    await wrapper.get('.reset-inline-btn').trigger('click')
    expect(pins[0]!.classes()).not.toContain('focused')
    expect(wrapper.find('.reset-inline-btn').exists()).toBe(false)

    const edgeBtn = wrapper.findAll('.vp-btn')[1]!
    expect(edgeBtn.attributes('aria-pressed')).toBe('true')
    await edgeBtn.trigger('click')
    expect(edgeBtn.attributes('aria-pressed')).toBe('false')

    wrapper.unmount()
  })
})
