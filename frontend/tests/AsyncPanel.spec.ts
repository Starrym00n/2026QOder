import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AsyncPanel from '@/components/AsyncPanel.vue'

describe('AsyncPanel', () => {
  it('加载中显示状态提示', () => {
    const wrapper = mount(AsyncPanel, { props: { state: 'loading' } })
    expect(wrapper.text()).toContain('正在读取')
  })

  it('后台刷新和刷新失败时保留已有内容', async () => {
    const wrapper = mount(AsyncPanel, {
      props: { state: 'ready', hasData: true, keepData: true },
      slots: { default: '<p class="payload">上次结果</p>' },
    })
    const payload = wrapper.get('.payload').element
    await wrapper.setProps({ state: 'loading' })
    expect(wrapper.get('[role="status"]').text()).toContain('正在刷新')
    expect(wrapper.get('.payload').element).toBe(payload)
    await wrapper.setProps({ state: 'error', error: '连接失败' })
    expect(wrapper.get('[role="alert"]').text()).toContain('连接失败')
    expect(wrapper.get('.payload').element).toBe(payload)
  })

  it('失败时显示错误文本并可以重试', async () => {
    const wrapper = mount(AsyncPanel, {
      props: { state: 'error', error: '后端尚未配置操作员令牌' },
    })
    expect(wrapper.text()).toContain('后端尚未配置操作员令牌')

    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('接口未实现时说明原因，不渲染插槽内容', () => {
    const wrapper = mount(AsyncPanel, {
      props: { state: 'unavailable', unavailableText: '接口尚未落地' },
      slots: { default: '<p class="payload">不应出现</p>' },
    })
    expect(wrapper.text()).toContain('接口尚未落地')
    expect(wrapper.find('.payload').exists()).toBe(false)
  })

  it('就绪且有数据时渲染默认插槽', () => {
    const wrapper = mount(AsyncPanel, {
      props: { state: 'ready', hasData: true },
      slots: { default: '<p class="payload">数据</p>' },
    })
    expect(wrapper.find('.payload').exists()).toBe(true)
  })

  it('就绪但无数据时显示空状态提示', () => {
    const wrapper = mount(AsyncPanel, {
      props: { state: 'ready', hasData: false, emptyText: '暂无训练配方' },
    })
    expect(wrapper.text()).toContain('暂无训练配方')
  })
})
