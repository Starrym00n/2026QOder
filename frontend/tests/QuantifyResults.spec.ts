import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import QuantifyResults from '@/components/quantify/QuantifyResults.vue'
import {
  buildCsv,
  classRuleFor,
  defaultScenarioState,
  type ClassGeometryResult,
  type PixelGeometry,
  type QuantifyResult,
} from '@/lib/quantify'

const EMPTY_GEOMETRY: PixelGeometry = {
  areaPx: 0,
  perimeterPx: 0,
  bbox: null,
  skeletonLengthPx: 0,
  longestPathPx: 0,
  meanWidthPx: null,
  maxWidthPx: null,
  orientationDeg: null,
  widthMeasurable: false,
}

function classEntry(
  classId: number,
  className: string,
  geometry: PixelGeometry,
  count = 1,
): ClassGeometryResult {
  return {
    class_id: classId,
    class_name: className,
    instance_count: count,
    rule: classRuleFor(classId),
    geometry,
  }
}

function result(classes: ClassGeometryResult[]): QuantifyResult {
  return {
    classes,
    imageAreaPx: 10_000,
    denominatorAreaPx: 10_000,
    roi: null,
    roiUsed: false,
  }
}

const SCALE_STATE = {
  ...defaultScenarioState(),
  params: { realLengthMm: 100, pixelLengthPx: 200 },
}

const STATE_RANGE = { nominal: 0.5, low: 0.5, high: 0.5 }

function mountResults(geometry: QuantifyResult) {
  return mount(QuantifyResults, {
    props: {
      geometry,
      state: SCALE_STATE,
      range: STATE_RANGE,
      imageSize: { width: 100, height: 100 },
      minWidthPx: 2,
    },
  })
}

describe('量化结果视图', () => {
  it('面状类显示面积、占比与像素量', () => {
    const geometry = result([
      classEntry(
        5,
        'repair',
        {
          areaPx: 1000,
          perimeterPx: 100,
          bbox: { x: 0, y: 0, width: 40, height: 25 },
          skeletonLengthPx: 50,
          longestPathPx: 60,
          meanWidthPx: 20,
          maxWidthPx: 25,
          orientationDeg: 10,
          widthMeasurable: true,
        },
        2,
      ),
    ])
    const wrapper = mountResults(geometry)
    const text = wrapper.text()

    expect(text).toContain('本图未检出裂缝')
    expect(text).toContain('250.00 mm²')
    expect(text).toContain('10.00 %')
    expect(text).toContain('整图 100×100')
    expect(text).toContain('1,000 px')
    expect(wrapper.find('[data-test="crack-empty"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('未设比例尺时仍给出像素面积占比', () => {
    const geometry = result([
      classEntry(5, 'repair', {
        areaPx: 1000,
        perimeterPx: 100,
        bbox: { x: 0, y: 0, width: 40, height: 25 },
        skeletonLengthPx: 50,
        longestPathPx: 60,
        meanWidthPx: 20,
        maxWidthPx: 25,
        orientationDeg: 10,
        widthMeasurable: true,
      }),
    ])
    const wrapper = mount(QuantifyResults, {
      props: {
        geometry,
        state: SCALE_STATE,
        range: null,
        imageSize: { width: 100, height: 100 },
        minWidthPx: 2,
      },
    })
    const text = wrapper.text()

    expect(text).toContain('面积占比（像素）')
    expect(text).toContain('10.00 %')
    expect(text).toContain('设置比例尺后显示')
    wrapper.unmount()
  })

  it('宽度不足 2 px 时只给长度与面积，并写明阈值', () => {
    const geometry = result([
      classEntry(0, 'crack', {
        areaPx: 40,
        perimeterPx: 80,
        bbox: { x: 0, y: 0, width: 40, height: 1 },
        skeletonLengthPx: 39,
        longestPathPx: 39,
        meanWidthPx: 1.03,
        maxWidthPx: 2,
        orientationDeg: 0,
        widthMeasurable: false,
      }),
    ])
    const wrapper = mountResults(geometry)
    const text = wrapper.text()

    expect(text).toContain('主路径长度')
    expect(text).toContain('当前尺度不足以量测宽度：最小可测宽度 2 px')
    expect(text).toContain('面积（宽度不可测时的补充）')
    expect(text).not.toContain('最大宽度')
    wrapper.unmount()
  })

  it('结果按类别卡片展示，不再使用横向滚动表格', () => {
    const geometry = result([
      classEntry(5, 'repair', {
        areaPx: 1000,
        perimeterPx: 100,
        bbox: { x: 0, y: 0, width: 40, height: 25 },
        skeletonLengthPx: 50,
        longestPathPx: 60,
        meanWidthPx: 20,
        maxWidthPx: 25,
        orientationDeg: 10,
        widthMeasurable: true,
      }),
    ])
    const wrapper = mountResults(geometry)
    expect(wrapper.findAll('.result-card')).toHaveLength(1)
    expect(wrapper.find('.table-wrap').exists()).toBe(false)
    expect(wrapper.find('.result-table').exists()).toBe(false)
    wrapper.unmount()
  })

  it('构件类只显示不量化原因', () => {
    const geometry = result([classEntry(4, 'pipe', EMPTY_GEOMETRY)])
    const wrapper = mountResults(geometry)
    const text = wrapper.text()

    expect(text).toContain('构件类')
    expect(text).toContain('不做病害量化')
    wrapper.unmount()
  })
})

describe('CSV 转义', () => {
  it('逗号、引号与换行使用 RFC 4180 转义并带 BOM', () => {
    const csv = buildCsv([
      ['类别', '说明'],
      ['repair', '含,逗号'],
      ['crack', '含"引号"'],
      ['seam', '含\n换行'],
    ])
    expect(csv.startsWith('\uFEFF')).toBe(true)
    expect(csv).toContain('"含,逗号"')
    expect(csv).toContain('"含""引号"""')
    expect(csv).toContain('"含\n换行"')
  })
})
