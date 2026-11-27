import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { recognizeImage } from '@/api/endpoints'
import { ApiError } from '@/api/errors'
import type { InferenceResponse } from '@/api/types'
import RecognitionView from '@/views/RecognitionView.vue'
import { useSessionStore } from '@/stores/session'
import metrics from '../../assets/gadaseg/metrics.json'

vi.mock('@/api/endpoints', () => ({ recognizeImage: vi.fn() }))

const MASK_PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='

function response(): InferenceResponse {
  return {
    schema_version: '1.0',
    model_id: 'gadaseg-t10-r800',
    model_version: 't10-r800',
    model_sha256_prefix: '69bd6bb5e321',
    device: 'cpu',
    image: { width: 16, height: 12 },
    conf: 0.25,
    iou: 0.7,
    max_det: 300,
    instances: [
      {
        class_id: 0,
        class_name: 'crack',
        score: 0.912,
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
    timings_ms: { preprocess: 1.2, forward: 52.3, postprocess: 3.4, total: 60.1 },
  }
}

function imageFile(name = 'crack.png', type = 'image/png'): File {
  return new File([new Uint8Array([137, 80, 78, 71])], name, { type })
}

async function choose(wrapper: ReturnType<typeof mount>, file: File): Promise<void> {
  const input = wrapper.get('[data-test="image-input"]')
  Object.defineProperty(input.element, 'files', { configurable: true, value: [file] })
  await input.trigger('change')
}

describe('病害识别页面', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
    useSessionStore().connect('audit-token', 'p1')
    vi.mocked(recognizeImage).mockReset()
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(() => 'blob:mock'),
    })
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(),
    })
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('上传图片后提交并展示实例表与安全提示', async () => {
    vi.mocked(recognizeImage).mockResolvedValue(response())
    const wrapper = mount(RecognitionView)
    await choose(wrapper, imageFile())

    expect(wrapper.text()).toContain('crack.png')
    const submit = wrapper.get('[data-test="recognize-submit"]')
    expect(submit.attributes('disabled')).toBeUndefined()
    await submit.trigger('click')
    await flushPromises()

    expect(recognizeImage).toHaveBeenCalledWith(
      'p1',
      expect.any(File),
      expect.objectContaining({ conf: 0.25, device: 'cpu', contentType: 'image/png' }),
    )
    expect(wrapper.text()).toContain('置信度不是结构安全概率，结果需人工复核')
    expect(wrapper.text()).toContain('Mask AP50')
    expect(wrapper.text()).toContain(
      `${metrics.accuracy_onnx_3seed.mask_AP50_mean.toFixed(2)}%`,
    )
    expect(wrapper.text()).toContain('T10 valid 247 张，实验室口径，非现场验收')
    expect(wrapper.text()).toContain(`${metrics.latency.P50_ms.segment_sum.toFixed(2)} ms 为`)
    expect(wrapper.text()).not.toContain('本次请求实测')
    expect(wrapper.text()).toContain(metrics.model.sha256.slice(0, 12))
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('0.912')
    wrapper.unmount()
  })

  it('类别筛选可隐藏实例而不伪造结果', async () => {
    vi.mocked(recognizeImage).mockResolvedValue(response())
    const wrapper = mount(RecognitionView)
    await choose(wrapper, imageFile())
    await wrapper.get('[data-test="recognize-submit"]').trigger('click')
    await flushPromises()

    const chip = wrapper.get('[data-test="class-chip"]')
    expect(chip.attributes('aria-pressed')).toBe('true')
    await chip.trigger('click')
    expect(chip.attributes('aria-pressed')).toBe('false')
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(0)
    expect(wrapper.text()).toContain('已隐藏全部类别')
    wrapper.unmount()
  })

  it('错误码映射为可读提示并保留追踪信息', async () => {
    vi.mocked(recognizeImage).mockRejectedValue(
      new ApiError('IMAGE_TOO_LARGE', '图片超过 10 MiB 上限', 413, 'trace-01'),
    )
    const wrapper = mount(RecognitionView)
    await choose(wrapper, imageFile())
    await wrapper.get('[data-test="recognize-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('图片超过 10 MiB 上限')
    expect(wrapper.text()).toContain('trace-01')
    wrapper.unmount()
  })

  it('置信度输入下限与接口一致，低于下限不可提交', async () => {
    const wrapper = mount(RecognitionView)
    const input = wrapper.get('[data-test="conf-input"]')
    expect(input.attributes('min')).toBe('0.05')
    await choose(wrapper, imageFile())
    await input.setValue('0.01')
    expect(wrapper.get('[data-test="recognize-submit"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('调整置信度阈值后旧结果失效，避免不同口径混用', async () => {
    vi.mocked(recognizeImage).mockResolvedValue(response())
    const wrapper = mount(RecognitionView)
    await choose(wrapper, imageFile())
    await wrapper.get('[data-test="recognize-submit"]').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(1)

    await wrapper.get('[data-test="conf-input"]').setValue('0.5')
    await flushPromises()
    expect(wrapper.findAll('[data-test="instance-row"]')).toHaveLength(0)
    expect(wrapper.text()).toContain('尚未执行识别')
    wrapper.unmount()
  })

  it('拒绝非图片文件且不发起请求', async () => {
    const wrapper = mount(RecognitionView)
    await choose(wrapper, imageFile('notes.txt', 'text/plain'))

    expect(wrapper.text()).toContain('仅支持 JPEG 或 PNG 图片')
    expect(wrapper.get('[data-test="recognize-submit"]').attributes('disabled')).toBeDefined()
    expect(recognizeImage).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})