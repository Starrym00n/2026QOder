import { describe, expect, it } from 'vitest'

import { classColor, maskPlacement, maskTint } from '@/lib/inferenceOverlay'

describe('推理叠加坐标换算', () => {
  const viewport = { scale: 0.5, offsetX: 5, offsetY: 7 }

  it('把原图掩膜偏移换算为容器坐标', () => {
    expect(maskPlacement({ x: 10, y: 20, width: 100, height: 50 }, viewport)).toEqual({
      left: 10,
      top: 17,
      width: 50,
      height: 25,
    })
  })

  it('零视口或退化掩膜不绘制', () => {
    expect(
      maskPlacement({ x: 0, y: 0, width: 10, height: 10 }, { scale: 0, offsetX: 0, offsetY: 0 }),
    ).toBeNull()
    expect(
      maskPlacement({ x: 0, y: 0, width: 0, height: 10 }, { scale: 1, offsetX: 0, offsetY: 0 }),
    ).toBeNull()
  })

  it('未知类别回退到中性灰而不是复用其他类别颜色', () => {
    expect(classColor(0)).not.toBe(classColor(9))
    expect(classColor(99)).toBe('#9aa7b8')
  })

  it('按掩膜 alpha 合成着色，背景保持全透明', () => {
    expect(maskTint(0, 0, 0.38)).toBe('rgba(255, 107, 69, 0.000)')
    expect(maskTint(0, 255, 0.38)).toBe('rgba(255, 107, 69, 0.380)')
    expect(maskTint(99, 255)).toBe('rgba(154, 167, 184, 1.000)')
  })
})