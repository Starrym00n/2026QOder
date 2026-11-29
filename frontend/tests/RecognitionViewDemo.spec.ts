import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { loadDemoManifest, loadDemoResult } from '@/demo/catalog'
import type { DemoManifest, DemoSample } from '@/demo/catalog'
import type { InferenceResponse } from '@/api/types'
import RecognitionView from '@/views/RecognitionView.vue'

vi.mock('@/demo/config', () => ({ isDemoMode: () => true }))
vi.mock('@/demo/catalog', () => ({
  demoAssetUrl: (file: string) => `/demo/${file}`,
  loadDemoManifest: vi.fn(),
  loadDemoResult: vi.fn(),
}))

const MASK_PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='

const MANIFEST: DemoManifest = {
  schema_version: 1,
  generated_at: '2026-11-29T05:15:23+00:00',
  model: {
    id: 'gadaseg-t10-r800',
    version: '2026-11-29 v3.9 冻结版',
    sha256: '4f42dd591377217801631fd0e4b46d3258c961c07cf294c21edb183337d49722',
    sha256_prefix: '4f42dd591377',
  },
  source: {
    file: 'frontend/public/optical/concrete-specimen.webp',
    sha256: 'b1500fe2c0043a26fb86af0f96e30f040d93788c43619a38f41edf87244250bb',
    license: '用户确认可公开展示',
  },
  conf: 0.25,
  device: 'cpu',
  note: '预先计算的结果',
  samples: [
    {
      id: 'sample-01',
      title: '样例 01 · 全幅墙面',
      description: '全幅',
      image: 'sample-01.png',
      result: 'sample-01.json',
      width: 1280,
      height: 720,
      instance_count: 1,
    },
    {
      id: 'sample-02',
      title: '样例 02 · 中央区段',
      description: '中央',
      image: 'sample-02.png',
      result: 'sample-02.json',
      width: 1100,
      height: 800,
      instance_count: 1,
    },
  ],
}

function response(prefix: string): InferenceResponse {
  return {
    schema_version: '1.0',
    model_id: 'gadaseg-t10-r800',
    model_version: 't10-r800',
    model_sha256_prefix: '4f42dd591377',
    device: 'cpu',
    image: { width: 1280, height: 720 },
    conf: 0.25,
    iou: 0.7,
    max_det: 300,
    instances: [
      {
        class_id: 0,
        class_name: 'crack',
        score: prefix === 'sample-01' ? 0.912 : 0.812,
        bbox: [1, 2, 9, 10] as const,
        mask: {
          encoding: 'png-base64',
          x: 1,
          y: 2,
          width: 8,
          height: 8,
          data: MASK_PNG,
        },
      },
    ],
    timings_ms: { total: 1 },
  }
}

describe('病害识别静态演示模式', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
    vi.mocked(loadDemoManifest).mockReset()
    vi.mocked(loadDemoResult).mockReset()
    vi.mocked(loadDemoManifest).mockResolvedValue(MANIFEST)
    vi.mocked(loadDemoResult).mockImplementation(async (sample: DemoSample) => response(sample.id))
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('自动载入第一个样例，锁定阈值并展示预计算说明', async () => {
    const wrapper = mount(RecognitionView)
    await flushPromises()
    await flushPromises()

    expect(loadDemoManifest).toHaveBeenCalled()
    expect(loadDemoResult).toHaveBeenCalledWith(MANIFEST.samples[0])
    expect(wrapper.text()).toContain('演示使用预先计算的结果；在线识别需本地启动后端')
    expect(wrapper.get('[data-test="conf-input"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-test="demo-samples"]').findAll('button')).toHaveLength(2)
    expect(wrapper.findAll('.toggle-btn')[0].attributes('aria-pressed')).toBe('false')
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('0.912')
    wrapper.unmount()
  })

  it('选择其他样例后清空旧结果，点击载入再展示对应结果', async () => {
    const wrapper = mount(RecognitionView)
    await flushPromises()
    await flushPromises()
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(1)

    const cards = wrapper.findAll('.sample-card')
    await cards[1].trigger('click')
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(0)

    await wrapper.get('[data-test="recognize-submit"]').trigger('click')
    await flushPromises()
    expect(loadDemoResult).toHaveBeenLastCalledWith(MANIFEST.samples[1], expect.anything())
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('0.812')
    wrapper.unmount()
  })

  it('清单加载失败时显示错误且不伪造结果', async () => {
    vi.mocked(loadDemoManifest).mockRejectedValue(new Error('清单缺失'))
    const wrapper = mount(RecognitionView)
    await flushPromises()
    await flushPromises()

    expect(wrapper.text()).toContain('清单缺失')
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(0)
    expect(loadDemoResult).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})
