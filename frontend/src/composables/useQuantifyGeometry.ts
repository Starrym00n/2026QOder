import { onBeforeUnmount, shallowRef } from 'vue'

import { computeQuantify, type QuantifyRequest, type QuantifyResult } from '@/lib/quantify'

interface WorkerResponse {
  readonly id: number
  readonly ok: boolean
  readonly result?: QuantifyResult
  readonly error?: string
}

/**
 * 在 Web Worker 中计算像素几何量；测试或旧环境无 Worker 时退回主线程。
 *
 * 每次请求创建独立 Worker 并在响应后终止，避免旧结果占用内存；
 * 快速连续请求用序号丢弃过期响应。
 */
export function useQuantifyGeometry() {
  const geometry = shallowRef<QuantifyResult | null>(null)
  const pending = shallowRef(false)
  const error = shallowRef<string | null>(null)
  let worker: Worker | null = null
  let sequence = 0

  function stopWorker(): void {
    worker?.terminate()
    worker = null
  }

  function clear(): void {
    sequence += 1
    stopWorker()
    geometry.value = null
    pending.value = false
    error.value = null
  }

  function compute(request: QuantifyRequest): void {
    const id = sequence + 1
    sequence = id
    stopWorker()
    pending.value = true
    error.value = null

    if (typeof Worker === 'undefined') {
      computeQuantify(request)
        .then((result) => {
          if (id !== sequence) return
          geometry.value = result
          pending.value = false
        })
        .catch((cause: unknown) => {
          if (id !== sequence) return
          error.value = cause instanceof Error ? cause.message : '像素几何计算失败'
          pending.value = false
        })
      return
    }

    const instance = new Worker(new URL('../lib/quantify/geometry.worker.ts', import.meta.url), {
      type: 'module',
    })
    worker = instance
    instance.onmessage = (event: MessageEvent<WorkerResponse>) => {
      if (id !== sequence) return
      const message = event.data
      if (message.ok && message.result) {
        geometry.value = message.result
      } else {
        error.value = message.error ?? '像素几何计算失败'
      }
      pending.value = false
      stopWorker()
    }
    instance.onerror = () => {
      if (id !== sequence) return
      error.value = '像素几何计算失败'
      pending.value = false
      stopWorker()
    }
    instance.postMessage({ id, request })
  }

  onBeforeUnmount(clear)

  return { geometry, pending, error, compute, clear }
}
