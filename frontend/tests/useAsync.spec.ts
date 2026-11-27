import { describe, expect, it } from 'vitest'

import { useAsync } from '@/composables/useAsync'

describe('异步请求生命周期', () => {
  it('新请求发出后旧响应不能覆盖结果', async () => {
    const resolvers: Array<(value: string) => void> = []
    const request = useAsync(() => new Promise<string>((resolve) => resolvers.push(resolve)))
    const first = request.run()
    const second = request.run()
    resolvers[1]!('新项目')
    await second
    resolvers[0]!('旧项目')
    await first
    expect(request.data.value).toBe('新项目')
  })

  it('重置后迟到响应不再写入', async () => {
    let finish!: (value: string) => void
    const request = useAsync(() => new Promise<string>((resolve) => { finish = resolve }))
    const pending = request.run()
    request.reset()
    finish('迟到结果')
    await pending
    expect(request.state.value).toBe('idle')
    expect(request.data.value).toBeNull()
  })
})
