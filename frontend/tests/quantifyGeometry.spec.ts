import { describe, expect, it } from 'vitest'

import { areaRatio, measureMask, type BinaryMask } from '@/lib/quantify'

function fill(
  width: number,
  height: number,
  predicate: (x: number, y: number) => boolean,
): BinaryMask {
  const data = new Uint8Array(width * height)
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (predicate(x, y)) data[y * width + x] = 1
    }
  }
  return { width, height, data }
}

function between(value: number, low: number, high: number): void {
  expect(value).toBeGreaterThanOrEqual(low)
  expect(value).toBeLessThanOrEqual(high)
}

describe('像素几何量', () => {
  it('水平线段：面积、骨架长、平均/最大宽度与方向', () => {
    const mask = fill(60, 20, (x, y) => x >= 10 && x <= 49 && y >= 8 && y <= 10)
    const result = measureMask(mask)

    expect(result.areaPx).toBe(120)
    expect(result.perimeterPx).toBe(86)
    expect(result.bbox).toEqual({ x: 10, y: 8, width: 40, height: 3 })
    between(result.skeletonLengthPx, 35, 40)
    between(result.longestPathPx, 35, 40)
    between(result.meanWidthPx ?? 0, 2.8, 3.6)
    between(result.maxWidthPx ?? 0, 3, 5)
    between(result.orientationDeg ?? -1, -0.5, 0.5)
    expect(result.widthMeasurable).toBe(true)
  })

  it('45° 单像素斜线：长度按 √2 计步，方向 45°', () => {
    const mask = fill(50, 50, (x, y) => x === y && x >= 5 && x <= 44)
    const result = measureMask(mask)

    expect(result.areaPx).toBe(40)
    between(result.skeletonLengthPx, 39 * Math.SQRT2 - 2, 39 * Math.SQRT2 + 2)
    between(result.longestPathPx, 39 * Math.SQRT2 - 2, 39 * Math.SQRT2 + 2)
    between(result.orientationDeg ?? -1, 44, 46)
    expect(result.widthMeasurable).toBe(false)
  })

  it('分叉骨架：总长包含两臂，主路径取最长分支', () => {
    const mask = fill(
      60,
      41,
      (x, y) => (y === 20 && x >= 10 && x <= 50) || (x === 30 && y >= 10 && y <= 30),
    )
    const result = measureMask(mask)

    expect(result.areaPx).toBe(61)
    between(result.skeletonLengthPx, 58, 62)
    between(result.longestPathPx, 39, 41)
  })

  it('多个不连通骨架：主路径取最大连通分量，不产生 Infinity', () => {
    const mask = fill(
      80,
      20,
      (x, y) => (y === 5 && x >= 5 && x <= 44) || (y === 15 && x >= 50 && x <= 59),
    )
    const result = measureMask(mask)

    expect(Number.isFinite(result.longestPathPx)).toBe(true)
    between(result.longestPathPx, 35, 40)
    between(result.skeletonLengthPx, 40, 55)
  })

  it('空掩膜返回零值且不参与宽度判断', () => {
    const result = measureMask(fill(20, 20, () => false))

    expect(result.areaPx).toBe(0)
    expect(result.bbox).toBeNull()
    expect(result.skeletonLengthPx).toBe(0)
    expect(result.meanWidthPx).toBeNull()
    expect(result.maxWidthPx).toBeNull()
    expect(result.orientationDeg).toBeNull()
    expect(result.widthMeasurable).toBe(false)
  })

  it('单像素宽线低于 2 px 阈值，不报告可测宽度', () => {
    const mask = fill(50, 5, (x, y) => y === 2 && x >= 5 && x <= 44)
    const result = measureMask(mask)

    expect(result.areaPx).toBe(40)
    between(result.skeletonLengthPx, 38, 40)
    between(result.meanWidthPx ?? 0, 0.9, 1.1)
    expect(result.maxWidthPx ?? 0).toBe(2)
    expect(result.widthMeasurable).toBe(false)
  })

  it('带空洞区域：面积扣除孔洞，宽度仍可测', () => {
    const mask = fill(
      40,
      20,
      (x, y) => !(x >= 15 && x <= 24 && y >= 5 && y <= 14),
    )
    const result = measureMask(mask)

    expect(result.areaPx).toBe(700)
    expect(result.perimeterPx).toBe(2 * (40 + 20) + 2 * (10 + 10))
    expect(result.skeletonLengthPx).toBeGreaterThan(0)
    expect(result.meanWidthPx ?? 0).toBeGreaterThan(1)
    expect(result.widthMeasurable).toBe(true)
  })

  it('面积占比按给定分母计算', () => {
    expect(areaRatio(120, 1200)).toBeCloseTo(0.1)
    expect(areaRatio(120, 0)).toBeNull()
  })
})
