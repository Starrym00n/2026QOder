import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import QuantifyPanel from '@/components/quantify/QuantifyPanel.vue'
import type { InferenceResponse } from '@/api/types'

function emptyResult(): InferenceResponse {
  return {
    schema_version: '1.0',
    model_id: 'gadaseg-t10-r800',
    model_version: 't10-r800',
    model_sha256_prefix: '4f42dd591377',
    device: 'cpu',
    image: { width: 100, height: 100 },
    conf: 0.25,
    iou: 0.7,
    max_det: 300,
    instances: [],
    timings_ms: {},
  }
}

describe('量化估算面板', () => {
  it('无识别结果时说明用途，不显示物理数字', () => {
    const wrapper = mount(QuantifyPanel, { props: { result: null, imageUrl: null } })
    const text = wrapper.text()

    expect(text).toContain('估算值，不是实测值')
    expect(text).toContain('识别完成后')
    expect(wrapper.find('[data-test="quantify-no-result"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('默认使用参照物比例尺，未填比例尺时不给出物理估算', async () => {
    const wrapper = mount(QuantifyPanel, {
      props: { result: emptyResult(), imageUrl: '/demo/sample-01.png' },
    })
    await flushPromises()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('参照物比例尺')
    expect(text).toContain('演示样例的真实尺度未知')
    expect(text).toContain('当前结果没有可用掩膜')
    expect(wrapper.findAll('.field-error')).toHaveLength(0)
    wrapper.unmount()
  })
})
