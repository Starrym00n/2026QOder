import { describe, expect, it } from 'vitest'

import { layoutBoxLabels, type LabelBoxInput } from '@/lib/inferenceOverlay'

function overlaps(
  a: { x: number; y: number },
  b: { x: number; y: number },
  width: number,
  height: number,
): boolean {
  return (
    a.x < b.x + width && a.x + width > b.x && a.y < b.y + height && a.y + height > b.y
  )
}

describe('外接框标签避让', () => {
  it('多个贴合左上角的框，标签互不重叠', () => {
    const boxes: LabelBoxInput[] = [
      { left: 0, top: 0, width: 60, height: 40, labelWidth: 70, labelHeight: 16 },
      { left: 2, top: 1, width: 60, height: 40, labelWidth: 70, labelHeight: 16 },
      { left: 4, top: 2, width: 60, height: 40, labelWidth: 70, labelHeight: 16 },
    ]
    const positions = layoutBoxLabels(boxes, { width: 320, height: 200 })

    expect(positions).toHaveLength(3)
    for (let i = 0; i < positions.length; i += 1) {
      expect(positions[i]!.x).toBeGreaterThanOrEqual(0)
      expect(positions[i]!.y).toBeGreaterThanOrEqual(0)
      expect(positions[i]!.x + 70).toBeLessThanOrEqual(320)
      expect(positions[i]!.y + 16).toBeLessThanOrEqual(200)
      for (let j = i + 1; j < positions.length; j += 1) {
        expect(overlaps(positions[i]!, positions[j]!, 70, 16)).toBe(false)
      }
    }
  })

  it('空间充足时优先放在框上方', () => {
    const [position] = layoutBoxLabels(
      [{ left: 40, top: 60, width: 80, height: 40, labelWidth: 60, labelHeight: 16 }],
      { width: 320, height: 200 },
    )
    expect(position).toEqual({ x: 40, y: 43 })
  })

  it('靠近右边缘时标签收进容器，不越界', () => {
    const [position] = layoutBoxLabels(
      [{ left: 300, top: 40, width: 60, height: 40, labelWidth: 80, labelHeight: 16 }],
      { width: 320, height: 200 },
    )
    expect(position!.x).toBe(240)
    expect(position!.x + 80).toBeLessThanOrEqual(320)
  })

  it('框高不足时向框外下方错开，标签仍互不重叠', () => {
    const boxes: LabelBoxInput[] = [
      { left: 10, top: 100, width: 40, height: 10, labelWidth: 64, labelHeight: 16 },
      { left: 12, top: 100, width: 40, height: 10, labelWidth: 64, labelHeight: 16 },
    ]
    const positions = layoutBoxLabels(boxes, { width: 320, height: 140 })
    expect(overlaps(positions[0]!, positions[1]!, 64, 16)).toBe(false)
  })
})
