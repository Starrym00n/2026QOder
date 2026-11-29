import { describe, expect, it } from 'vitest'

import { classRuleFor, computeQuantify, type QuantifyInstanceInput } from '@/lib/quantify'

const LA_PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAQAAAAe/WZNAAAAHElEQVR4nGP8/5+BkeE/AyMThGL4z8TwnwEEGAFnTAYFf72+owAAAABJRU5ErkJggg=='

function instance(classId: number, className: string, x: number, y: number): QuantifyInstanceInput {
  return {
    class_id: classId,
    class_name: className,
    mask: { data: LA_PNG, x, y },
  }
}

describe('按类别聚合的像素几何', () => {
  it('同类实例先并集再计面积，重叠像素只算一次', async () => {
    const result = await computeQuantify({
      width: 10,
      height: 10,
      instances: [instance(5, 'repair', 0, 0), instance(5, 'repair', 2, 0)],
    })

    expect(result.classes).toHaveLength(1)
    expect(result.classes[0].instance_count).toBe(2)
    expect(result.classes[0].geometry.areaPx).toBe(10)
    expect(result.denominatorAreaPx).toBe(100)
    expect(result.roiUsed).toBe(false)
  })

  it('ROI 存在时只统计 ROI 内像素，分母为 ROI 面积', async () => {
    const result = await computeQuantify({
      width: 10,
      height: 10,
      instances: [instance(5, 'repair', 0, 0), instance(5, 'repair', 2, 0)],
      roi: { x: 0, y: 0, width: 2, height: 2 },
    })

    expect(result.roiUsed).toBe(true)
    expect(result.roi).toEqual({ x: 0, y: 0, width: 2, height: 2 })
    expect(result.classes[0].geometry.areaPx).toBe(2)
    expect(result.denominatorAreaPx).toBe(4)
  })

  it('构件类与 mark 不输出量化指标并给出原因', async () => {
    const structural = classRuleFor(4)
    const mark = classRuleFor(3)

    expect(structural.kind).toBe('structural')
    expect(structural.metrics).toEqual([])
    expect(structural.reason).toContain('构件类')
    expect(mark.kind).toBe('other')
    expect(mark.metrics).toEqual([])
    expect(mark.reason).toContain('mark')
    expect(classRuleFor(99).kind).toBe('other')
  })

  it('裂缝与面状类的指标集合符合规则', () => {
    expect(classRuleFor(0).metrics).toEqual(['length', 'maxWidth', 'meanWidth'])
    expect(classRuleFor(1).metrics).toContain('visibleLength')
    expect(classRuleFor(5).metrics).toEqual(['area', 'areaRatio'])
    expect(classRuleFor(9).metrics).toEqual(['area', 'areaRatio'])
  })
})
