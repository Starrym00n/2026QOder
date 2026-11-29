import { describe, expect, it } from 'vitest'

import {
  clipMask,
  contentBounds,
  countMask,
  decodeMaskPng,
  placeMask,
  unionBinaryMasks,
  type BinaryMask,
} from '@/lib/quantify'

const LA_PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAQAAAAe/WZNAAAAHElEQVR4nGP8/5+BkeE/AyMThGL4z8TwnwEEGAFnTAYFf72+owAAAABJRU5ErkJggg=='
const RGBA_PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAMAAAACCAYAAACddGYaAAAAFUlEQVR4nGNgYGD4zwABDSCCCyYAACJZAol/UgsiAAAAAElFTkSuQmCC'

function binary(width: number, height: number, points: readonly [number, number][]): BinaryMask {
  const data = new Uint8Array(width * height)
  for (const [x, y] of points) data[y * width + x] = 1
  return { width, height, data }
}

describe('掩膜 PNG 解码', () => {
  it('从 LA PNG 提取 alpha 通道', async () => {
    const decoded = await decodeMaskPng(LA_PNG)
    expect(decoded.width).toBe(4)
    expect(decoded.height).toBe(3)
    expect([...decoded.alpha]).toEqual([
      255, 0, 255, 0,
      0, 255, 0, 255,
      255, 255, 0, 0,
    ])
  })

  it('从 RGBA PNG 提取 alpha 通道', async () => {
    const decoded = await decodeMaskPng(RGBA_PNG)
    expect(decoded.width).toBe(3)
    expect(decoded.height).toBe(2)
    expect([...decoded.alpha]).toEqual([255, 0, 128, 10, 255, 0])
  })

  it('拒绝非 base64 或非 PNG 数据', async () => {
    await expect(decodeMaskPng('不是base64!')).rejects.toThrow()
    await expect(decodeMaskPng(btoa('not a png'))).rejects.toThrow('掩膜不是 PNG 文件')
  })
})

describe('整图掩膜操作', () => {
  it('按偏移写入并忽略越界像素', async () => {
    const decoded = await decodeMaskPng(LA_PNG)
    const target = binary(6, 4, [])
    placeMask(target, decoded, 2, 1)
    expect(countMask(target)).toBe(6)
    expect(target.data[1 * 6 + 2]).toBe(1)
    expect(target.data[0 * 6 + 0]).toBe(0)

    const clipped = binary(3, 3, [])
    placeMask(clipped, decoded, -1, -1)
    expect(countMask(clipped)).toBe(3)
  })

  it('同类并集不重复计数重叠像素', () => {
    const left = binary(10, 10, [
      [0, 0], [1, 0], [2, 0], [1, 1],
    ])
    const right = binary(10, 10, [
      [1, 0], [2, 0], [3, 0], [2, 1],
    ])
    const union = unionBinaryMasks([left, right])
    expect(countMask(union)).toBe(6)
    expect(countMask(left) + countMask(right)).toBe(8)
  })

  it('ROI 裁剪只保留矩形内像素', () => {
    const mask = binary(6, 4, [
      [1, 1], [2, 1], [3, 2], [5, 3],
    ])
    const clipped = clipMask(mask, { x: 1, y: 1, width: 2, height: 1 })
    expect(countMask(clipped)).toBe(2)
    expect(contentBounds(clipped)).toEqual({ x: 1, y: 1, width: 2, height: 1 })
  })

  it('空掩膜没有内容边界', () => {
    expect(contentBounds(binary(4, 4, []))).toBeNull()
  })
})
