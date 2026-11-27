import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { requestJson } from '@/api/client'
import { fetchHealth } from '@/api/endpoints'
import { useAsync } from '@/composables/useAsync'
import { useSessionStore } from '@/stores/session'
import { bboxToDisplay, fitViewport } from '@/lib/geometry'
import StatusBadge from '@/components/StatusBadge.vue'

describe('问题清单边界回归', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
  })
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it.each([null, 123, [], { error_code: 123 }])('非法错误结构仍保留HTTP状态：%j', async (body) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 400 })))
    await expect(requestJson({ method: 'GET', path: '/test' })).rejects.toMatchObject({ code: 'HTTP_400' })
  })

  it.each([200, 400])('读取响应体取消时不误报非法JSON或HTTP错误：%i', async (status) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: status === 200, status, headers: new Headers(),
      json: () => Promise.reject(new DOMException('取消', 'AbortError')),
    }))
    await expect(requestJson({ method: 'GET', path: '/test' })).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('存储失败不会产生已连接的内存会话', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    try {
      const session = useSessionStore()
      expect(() => session.connect('audit', 'p')).toThrow('会话存储不可用')
      expect(session.hasCredentials).toBe(false)
    } finally {
      spy.mockRestore()
    }
  })

  it('健康接口不会携带非法历史令牌', async () => {
    sessionStorage.setItem('xunzheng.operator-token', '中文令牌')
    const fetch = vi.fn().mockResolvedValue(new Response('{}'))
    vi.stubGlobal('fetch', fetch)
    await fetchHealth()
    expect(fetch.mock.calls[0][1].headers.Authorization).toBeUndefined()
    await expect(requestJson({ method: 'GET', path: '/private' })).rejects.toMatchObject({ code: 'CREDENTIALS_INVALID' })
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('外部取消错误会结束loading并保留可见错误', async () => {
    const request = useAsync(async () => { throw new DOMException('取消', 'AbortError') })
    await request.run()
    expect(request.state.value).toBe('error')
  })

  it('错误提示保留追踪ID并区分业务错误', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ error_code: 'DATASET_NOT_FOUND', request_id: 'audit-id' }), { status: 404 },
    )))
    const request = useAsync(() => requestJson({ method: 'GET', path: '/test' }))
    await request.run()
    expect(request.error.value).toContain('数据集不存在')
    expect(request.error.value).toContain('audit-id')
  })

  it('拒绝非有限尺寸、零视口与反向框', () => {
    expect(() => fitViewport({ width: NaN, height: 10 }, { width: 10, height: 10 })).toThrow(RangeError)
    const image = { width: 10, height: 10 }
    expect(bboxToDisplay([1, 1, 5, 5], { scale: 0, offsetX: 0, offsetY: 0 }, image)).toBeNull()
    expect(bboxToDisplay([5, 5, 1, 1], { scale: 1, offsetX: 0, offsetY: 0 }, image)).toBeNull()
  })

  it('对象原型键不会被当成合法状态', () => {
    const wrapper = mount(StatusBadge, { props: { kind: 'inference', status: 'constructor' } })
    expect(wrapper.text()).toBe('未知状态 constructor')
  })
})
