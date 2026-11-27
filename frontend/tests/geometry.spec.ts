import { describe, expect, it } from 'vitest'

import { bboxPixelArea, bboxToDisplay, fitViewport, toDisplay, toImage } from '@/lib/geometry'

describe('fitViewport', () => {
  it('按较紧的一边等比缩放并居中留白', () => {
    const viewport = fitViewport({ width: 1000, height: 500 }, { width: 500, height: 500 })
    expect(viewport.scale).toBe(0.5)
    expect(viewport.offsetX).toBe(0)
    expect(viewport.offsetY).toBe(125)
  })

  it('容器尺寸为零时返回零比例而不是抛错', () => {
    expect(fitViewport({ width: 100, height: 100 }, { width: 0, height: 0 }).scale).toBe(0)
  })

  it('原图尺寸非法时拒绝计算', () => {
    expect(() => fitViewport({ width: 0, height: 100 }, { width: 10, height: 10 })).toThrow(
      RangeError,
    )
  })
})

describe('坐标换算', () => {
  const viewport = { scale: 0.5, offsetX: 10, offsetY: 20 }

  it('原图坐标换算为显示坐标', () => {
    expect(toDisplay(100, 200, viewport)).toEqual({ x: 60, y: 120 })
  })

  it('显示坐标可还原为原图坐标', () => {
    expect(toImage(60, 120, viewport)).toEqual({ x: 100, y: 200 })
  })

  it('往返换算保持一致', () => {
    const display = toDisplay(320, 240, viewport)
    expect(toImage(display.x, display.y, viewport)).toEqual({ x: 320, y: 240 })
  })

  it('缩放为零时拒绝反向换算', () => {
    expect(() => toImage(1, 1, { scale: 0, offsetX: 0, offsetY: 0 })).toThrow(RangeError)
  })
})

describe('bboxToDisplay', () => {
  const viewport = { scale: 2, offsetX: 0, offsetY: 0 }
  const image = { width: 100, height: 80 }

  it('把原图框换算为显示盒模型', () => {
    expect(bboxToDisplay([10, 10, 30, 40], viewport, image)).toEqual({
      left: 20,
      top: 20,
      width: 40,
      height: 60,
    })
  })

  it('越界框裁剪到原图范围内', () => {
    expect(bboxToDisplay([-10, -10, 200, 200], viewport, image)).toEqual({
      left: 0,
      top: 0,
      width: 200,
      height: 160,
    })
  })

  it('退化框返回 null', () => {
    expect(bboxToDisplay([30, 30, 30, 40], viewport, image)).toBeNull()
    expect(bboxToDisplay([200, 200, 300, 300], viewport, image)).toBeNull()
  })
})

describe('bboxPixelArea', () => {
  it('计算框像素面积', () => {
    expect(bboxPixelArea([0, 0, 10, 5])).toBe(50)
  })

  it('反向坐标不产生负面积', () => {
    expect(bboxPixelArea([10, 5, 0, 0])).toBe(0)
  })
})
