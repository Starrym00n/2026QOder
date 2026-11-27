/**
 * 推理叠加层使用的几何与类别配色。
 *
 * 掩膜偏移与外接框都来自原图坐标；这里只做“原图 → 容器”的换算，
 * 不修改任何检测结果。无法换算时返回 `null`，由调用方跳过绘制。
 */

import type { Viewport } from './geometry'

/** 掩膜在原图中的位置与尺寸。 */
export interface MaskRect {
  readonly x: number
  readonly y: number
  readonly width: number
  readonly height: number
}

/** 容器内的显示盒模型。 */
export interface Placement {
  readonly left: number
  readonly top: number
  readonly width: number
  readonly height: number
}

/** 十类病害的固定配色；刻意压低饱和度以贴合仪器界面。 */
export const CLASS_COLORS: Readonly<Record<number, string>> = {
  0: '#d9481e',
  1: '#b45309',
  2: '#7c3aed',
  3: '#0e7490',
  4: '#1f7a5c',
  5: '#a16207',
  6: '#be123c',
  7: '#4b5563',
  8: '#1d4ed8',
  9: '#0891b2',
}

/** 未知类别回退到中性灰，避免静默使用错误颜色。 */
export function classColor(classId: number): string {
  return CLASS_COLORS[classId] ?? '#8a8c92'
}

/** 把原图掩膜位置换算为容器坐标；非法尺寸或视口返回 `null`。 */
export function maskPlacement(mask: MaskRect, viewport: Viewport): Placement | null {
  const values = [
    mask.x,
    mask.y,
    mask.width,
    mask.height,
    viewport.scale,
    viewport.offsetX,
    viewport.offsetY,
  ]
  if (!values.every(Number.isFinite) || viewport.scale <= 0) return null
  if (mask.width <= 0 || mask.height <= 0) return null
  return {
    left: mask.x * viewport.scale + viewport.offsetX,
    top: mask.y * viewport.scale + viewport.offsetY,
    width: mask.width * viewport.scale,
    height: mask.height * viewport.scale,
  }
}