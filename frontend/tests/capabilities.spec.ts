import { describe, expect, it } from 'vitest'

import { ENDPOINTS, findEndpoint, isImplemented } from '@/api/capabilities'

describe('接口能力登记', () => {
  it('已实现的接口与后端代码一致', () => {
    const implemented = ENDPOINTS.filter((item) => item.status === 'implemented').map(
      (item) => item.id,
    )
    expect(implemented).toEqual([
      'health',
      'training-recipes',
      'training-plan-validate',
      'inference',
    ])
  })

  it('设计稿中的业务接口一律标记为待实现', () => {
    for (const id of ['projects', 'assets', 'files', 'inference-tasks', 'reviews', 'reports']) {
      expect(isImplemented(id)).toBe(false)
    }
  })

  it('未实现的接口必须标明所属实施阶段', () => {
    for (const endpoint of ENDPOINTS.filter((item) => item.status === 'pending')) {
      expect(endpoint.stage).toBeTruthy()
    }
  })

  it('未登记标识视为未实现，不会绕过能力检查', () => {
    expect(findEndpoint('nonexistent')).toBeUndefined()
    expect(isImplemented('nonexistent')).toBe(false)
  })

  it('接口标识唯一', () => {
    const ids = ENDPOINTS.map((item) => item.id)
    expect(new Set(ids).size).toBe(ids.length)
  })
})
