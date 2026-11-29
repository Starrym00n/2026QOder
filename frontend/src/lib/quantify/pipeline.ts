/** 把一次识别结果转换为按类别聚合的像素几何量。 */

import type { ClassRule } from './classes'
import { classRuleFor } from './classes'
import type { PixelGeometry } from './geometry'
import { measureMask } from './geometry'
import type { BinaryMask, PixelRect } from './mask'
import { clipMask, createMask, decodeMaskPng, placeMask } from './mask'

export interface QuantifyMaskInput {
  readonly data: string
  readonly x: number
  readonly y: number
}

export interface QuantifyInstanceInput {
  readonly class_id: number
  readonly class_name: string
  readonly mask: QuantifyMaskInput
}

export interface QuantifyRequest {
  readonly width: number
  readonly height: number
  readonly instances: readonly QuantifyInstanceInput[]
  readonly roi?: PixelRect | null
}

export interface ClassGeometryResult {
  readonly class_id: number
  readonly class_name: string
  readonly instance_count: number
  readonly rule: ClassRule
  readonly geometry: PixelGeometry
}

export interface QuantifyResult {
  readonly classes: readonly ClassGeometryResult[]
  readonly imageAreaPx: number
  readonly denominatorAreaPx: number
  readonly roi: PixelRect | null
  readonly roiUsed: boolean
}

interface ClassAccumulator {
  name: string
  count: number
  mask: BinaryMask
}

function normalizeRoi(roi: PixelRect | null | undefined, width: number, height: number): PixelRect | null {
  if (!roi) return null
  const left = Math.max(0, Math.min(width, Math.round(roi.x)))
  const top = Math.max(0, Math.min(height, Math.round(roi.y)))
  const right = Math.max(left, Math.min(width, Math.round(roi.x + roi.width)))
  const bottom = Math.max(top, Math.min(height, Math.round(roi.y + roi.height)))
  if (right - left <= 0 || bottom - top <= 0) return null
  return { x: left, y: top, width: right - left, height: bottom - top }
}

/**
 * 逐实例解码掩膜并按类别求并集，再计算像素几何量。
 *
 * 同类实例先并集再计面积，重叠区域不会重复计数；ROI 存在时只统计
 * ROI 内像素，面积占比分母为 ROI 面积，否则分母为整图。
 */
export async function computeQuantify(request: QuantifyRequest): Promise<QuantifyResult> {
  const { width, height } = request
  if (width <= 0 || height <= 0) throw new Error('原图尺寸无效')
  const imageAreaPx = width * height
  const roi = normalizeRoi(request.roi, width, height)
  const accumulator = new Map<number, ClassAccumulator>()

  for (const instance of request.instances) {
    let entry = accumulator.get(instance.class_id)
    if (!entry) {
      entry = { name: instance.class_name, count: 0, mask: createMask(width, height) }
      accumulator.set(instance.class_id, entry)
    }
    entry.count += 1
    const decoded = await decodeMaskPng(instance.mask.data)
    placeMask(entry.mask, decoded, instance.mask.x, instance.mask.y)
  }

  const classes: ClassGeometryResult[] = []
  for (const [classId, entry] of [...accumulator.entries()].sort((a, b) => a[0] - b[0])) {
    const mask = roi ? clipMask(entry.mask, roi) : entry.mask
    classes.push({
      class_id: classId,
      class_name: entry.name,
      instance_count: entry.count,
      rule: classRuleFor(classId),
      geometry: measureMask(mask),
    })
  }

  const denominatorAreaPx = roi ? roi.width * roi.height : imageAreaPx
  return {
    classes,
    imageAreaPx,
    denominatorAreaPx,
    roi,
    roiUsed: roi !== null,
  }
}

export function areaRatio(areaPx: number, denominatorAreaPx: number): number | null {
  if (denominatorAreaPx <= 0) return null
  return areaPx / denominatorAreaPx
}
