import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import MetricsPanel from '@/components/MetricsPanel.vue'
import metrics from '../../assets/gadaseg/metrics.json'

const testOnce = metrics.test_once
const testResult = testOnce.gadaseg_r800_s43

describe('模型指标面板', () => {
  it('并列展示 valid 最佳单模型与 3 seed 均值', () => {
    const wrapper = mount(MetricsPanel)
    const text = wrapper.text()

    expect(text).toContain('最佳单模型 s43')
    expect(text).toContain(`${metrics.accuracy_onnx_s43.mask_AP50.toFixed(2)}%`)
    expect(text).toContain('3 seed 均值')
    expect(text).toContain(`${metrics.accuracy_onnx_3seed.mask_AP50_mean.toFixed(2)}%`)
    expect(text).toContain(
      metrics.accuracy_onnx_3seed.mask_AP50_each.map((value) => value.toFixed(2)).join(' / '),
    )
    expect(text).toContain('T10 valid 247 张，实验室口径，非现场验收')
    wrapper.unmount()
  })

  it('展示冻结后一次性 test 指标与相对原配置提升', () => {
    const wrapper = mount(MetricsPanel)
    const section = wrapper.find('[data-test="test-once"]')

    expect(section.exists()).toBe(true)
    const text = section.text()
    expect(text).toContain('冻结后一次性 test')
    expect(text).toContain(`${testResult.mask_AP50.toFixed(2)}%`)
    expect(text).toContain(`${testResult.mask_AP50_95.toFixed(2)}%`)
    expect(text).toContain(`${testResult.weak_mask_AP50_95_M1.toFixed(2)}%`)
    expect(text).toContain(`+${testOnce.delta_vs_baseline.mask_AP50_95.toFixed(2)}`)
    expect(text).toContain(`+${testOnce.delta_vs_baseline.weak_mask_AP50_95_M1.toFixed(2)}`)
    expect(text).toContain(`${testOnce.baseline_b640_s44.mask_AP50_95.toFixed(2)}`)
    expect(text).toContain(`${testOnce.baseline_b640_s44.weak_mask_AP50_95_M1.toFixed(2)}`)
    wrapper.unmount()
  })

  it('完整展示 required_caveats 的四条说明', () => {
    const wrapper = mount(MetricsPanel)
    const caveats = wrapper.find('[data-test="test-caveats"]')
    const items = wrapper.findAll('[data-test="test-caveat"]')

    expect(caveats.exists()).toBe(true)
    expect(caveats.element.tagName).not.toBe('DETAILS')
    expect(testOnce.required_caveats).toHaveLength(4)
    expect(items).toHaveLength(testOnce.required_caveats.length)
    testOnce.required_caveats.forEach((note, index) => {
      expect(items[index].text()).toBe(note)
    })
    wrapper.unmount()
  })

  it('延迟与规模数值来自 metrics.json', () => {
    const wrapper = mount(MetricsPanel)
    const text = wrapper.text()

    expect(text).toContain(
      `${metrics.latency.P50_ms.segment_sum.toFixed(2)} ms 为 ${metrics.latency.device} 上的分段和`,
    )
    expect(text).toContain('不含读图')
    expect(text).toContain(`${(metrics.model.params / 1_000_000).toFixed(2)}M 参数`)
    expect(text).toContain(`${metrics.model.gflops.toFixed(1)} GFLOPs`)
    expect(text).toContain(`opset ${metrics.model.opset}`)
    expect(text).toContain(metrics.model.sha256.slice(0, 12))
    wrapper.unmount()
  })
})
