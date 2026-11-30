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

/** 十类病害的固定配色：拉高明度以适配深色影像底，十色互相可辨。 */
export const CLASS_COLORS: Readonly<Record<number, string>> = {
  0: '#ff6b45',
  1: '#f5a524',
  2: '#c084fc',
  3: '#22d3ee',
  4: '#34d399',
  5: '#facc15',
  6: '#fb7185',
  7: '#9aa7b8',
  8: '#60a5fa',
  9: '#a3e635',
}

/** 未知类别回退到中性浅灰，避免静默使用错误颜色。 */
export function classColor(classId: number): string {
  return CLASS_COLORS[classId] ?? '#9aa7b8'
}

/**
 * 把掩膜 alpha 与类别颜色合成为画布着色。
 *
 * 后端掩膜为 LA PNG（背景 alpha 0、前景 255）；这里只负责颜色与透明度，
 * 不改变哪些像素属于实例。
 */
export function maskTint(classId: number, alpha: number, opacity = 1): string {
  const hex = classColor(classId).slice(1)
  const red = Number.parseInt(hex.slice(0, 2), 16)
  const green = Number.parseInt(hex.slice(2, 4), 16)
  const blue = Number.parseInt(hex.slice(4, 6), 16)
  const coverage = Number.isFinite(alpha) ? Math.min(255, Math.max(0, alpha)) / 255 : 0
  const strength = Number.isFinite(opacity) ? Math.min(1, Math.max(0, opacity)) : 0
  return `rgba(${red}, ${green}, ${blue}, ${(coverage * strength).toFixed(3)})`
}

/** 一个待绘制标签的框与标签尺寸（均为容器像素）。 */
export interface LabelBoxInput {
  readonly left: number
  readonly top: number
  readonly width: number
  readonly height: number
  readonly labelWidth: number
  readonly labelHeight: number
}

/** 标签在容器内的左上角坐标。 */
export interface LabelPosition {
  readonly x: number
  readonly y: number
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function rectsOverlap(
  a: { left: number; top: number; width: number; height: number },
  b: { left: number; top: number; width: number; height: number },
  gap: number,
): boolean {
  return (
    a.left < b.left + b.width + gap &&
    a.left + a.width + gap > b.left &&
    a.top < b.top + b.height + gap &&
    a.top + a.height + gap > b.top
  )
}

/**
 * 依次为每个外接框选择不重叠的标签位置。
 *
 * 优先放在框上方，其次框内左上、框下方，再沿框内向下或框外向上错开；
 * 坐标始终收在容器内，保证靠近边缘或彼此重叠的框也有可读标签。
 */
export function layoutBoxLabels(
  boxes: readonly LabelBoxInput[],
  viewport: { width: number; height: number },
  gap = 2,
): LabelPosition[] {
  const placed: { left: number; top: number; width: number; height: number }[] = []

  return boxes.map((box) => {
    const width = Math.min(box.labelWidth, Math.max(1, viewport.width))
    const height = box.labelHeight
    const maxX = Math.max(0, viewport.width - width)
    const maxY = Math.max(0, viewport.height - height)
    const candidates: LabelPosition[] = []
    const push = (x: number, y: number): void => {
      const point = { x: clamp(x, 0, maxX), y: clamp(y, 0, maxY) }
      if (!candidates.some((item) => item.x === point.x && item.y === point.y)) {
        candidates.push(point)
      }
    }

    const aboveY = box.top - height - 1
    const insideY = box.top + 1
    push(box.left, aboveY)
    push(box.left, insideY)
    push(box.left, box.top + box.height + 1)
    for (let step = 1; step <= 8; step += 1) {
      push(box.left, insideY + step * (height + 1))
    }
    for (let step = 1; step <= 4; step += 1) {
      push(box.left, aboveY - step * (height + 1))
    }

    const free =
      candidates.find((candidate) => {
        const rect = { left: candidate.x, top: candidate.y, width, height }
        return !placed.some((other) => rectsOverlap(rect, other, gap))
      }) ?? candidates[0]!

    placed.push({ left: free.x, top: free.y, width, height })
    return free
  })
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