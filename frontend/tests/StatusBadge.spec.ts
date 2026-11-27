import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import StatusBadge from '@/components/StatusBadge.vue'

describe('StatusBadge', () => {
  it('渲染推理状态的中文标签', () => {
    const wrapper = mount(StatusBadge, { props: { kind: 'inference', status: 'running' } })
    expect(wrapper.text()).toBe('处理中')
  })

  it('推理成功与审核确认使用不同标签', () => {
    const inference = mount(StatusBadge, { props: { kind: 'inference', status: 'succeeded' } })
    const review = mount(StatusBadge, { props: { kind: 'review', status: 'confirmed' } })
    expect(inference.text()).toBe('识别完成')
    expect(review.text()).toBe('已确认')
  })

  it('同一字符串在两种状态下含义不同，不会串用', () => {
    const review = mount(StatusBadge, { props: { kind: 'review', status: 'unreviewed' } })
    expect(review.text()).toBe('待复核')
  })

  it('未知状态显式提示而非留空', () => {
    const wrapper = mount(StatusBadge, { props: { kind: 'inference', status: 'mystery' } })
    expect(wrapper.text()).toBe('未知状态 mystery')
  })
})
