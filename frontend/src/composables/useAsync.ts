import { shallowRef, type ShallowRef } from 'vue'

import { toMessage } from '@/api/errors'

/** 页面数据加载的可见状态；`unavailable` 表示接口尚未由后端实现。 */
export type AsyncState = 'idle' | 'loading' | 'ready' | 'error' | 'unavailable'

/** 一次异步加载的结果与状态。 */
export interface AsyncRequest<T> {
  readonly state: ShallowRef<AsyncState>
  readonly data: ShallowRef<T | null>
  readonly error: ShallowRef<string | null>
  readonly run: () => Promise<void>
  readonly reset: () => void
}

/**
 * 运行一次可取消的异步任务，并暴露加载/成功/失败三态。
 *
 * 重复触发会中止上一次请求，避免切换项目或任务后旧响应覆盖新页面；
 * 组件卸载时应调用 `reset()`，使悬挂请求失效。
 */
export function useAsync<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  onErrorState: (error: unknown) => AsyncState = () => 'error',
): AsyncRequest<T> {
  const state = shallowRef<AsyncState>('idle')
  const data = shallowRef<T | null>(null)
  const error = shallowRef<string | null>(null)
  let controller: AbortController | null = null

  async function run(): Promise<void> {
    controller?.abort()
    const current = new AbortController()
    controller = current
    state.value = 'loading'
    error.value = null
    try {
      const result = await loader(current.signal)
      if (current.signal.aborted) return
      data.value = result
      state.value = 'ready'
    } catch (caught) {
      if (current.signal.aborted) return
      error.value = toMessage(caught)
      state.value = onErrorState(caught)
    }
  }

  function reset(): void {
    controller?.abort()
    controller = null
    state.value = 'idle'
    data.value = null
    error.value = null
  }

  return { state, data, error, run, reset }
}
