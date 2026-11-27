/**
 * 原图坐标与显示坐标之间的换算。
 *
 * 掩膜和检测框都以标准方向原图像素坐标为准，缩放只影响显示。所有交互
 * （缩放、平移、点击定位）必须经过这里，避免出现“图上看着对、写回坐标错位”。
 */

/** 矩形框，与后端契约一致：`[x_min, y_min, x_max, y_max]`，半开区间。 */
export type Bbox = readonly [number, number, number, number]

/** 图片在容器内的实际摆放：缩放比例与左上角偏移。 */
export interface Viewport {
  /** 显示像素 / 原图像素。 */
  readonly scale: number
  /** 图片左上角相对容器左上角的偏移，单位显示像素。 */
  readonly offsetX: number
  readonly offsetY: number
}

/** 原图尺寸；掩膜必须与其一致，否则拒绝叠加。 */
export interface ImageSize {
  readonly width: number
  readonly height: number
}

/**
 * 计算等比“适应容器”的初始视口。
 *
 * 使用 `contain` 语义：整图可见，留白居中，不做裁剪。容器尺寸为 0 时
 * 返回 `scale = 0`，调用方应先渲染容器再测量。
 */
export function fitViewport(image: ImageSize, container: { width: number; height: number }):
  Viewport {
  if (![image.width, image.height, container.width, container.height].every(Number.isFinite)) {
    throw new RangeError('原图和容器尺寸必须为有限数值')
  }
  if (image.width <= 0 || image.height <= 0) {
    throw new RangeError('原图尺寸必须为正数')
  }
  if (container.width <= 0 || container.height <= 0) {
    return { scale: 0, offsetX: 0, offsetY: 0 }
  }
  const scale = Math.min(container.width / image.width, container.height / image.height)
  return {
    scale,
    offsetX: (container.width - image.width * scale) / 2,
    offsetY: (container.height - image.height * scale) / 2,
  }
}

/** 原图坐标 → 容器内显示坐标。 */
export function toDisplay(x: number, y: number, viewport: Viewport): { x: number; y: number } {
  checkCoordinates(x, y, viewport)
  return {
    x: x * viewport.scale + viewport.offsetX,
    y: y * viewport.scale + viewport.offsetY,
  }
}

/** 容器内显示坐标 → 原图坐标；结果可能落在图外，调用方需自行判定。 */
export function toImage(x: number, y: number, viewport: Viewport): { x: number; y: number } {
  checkCoordinates(x, y, viewport)
  return {
    x: (x - viewport.offsetX) / viewport.scale,
    y: (y - viewport.offsetY) / viewport.scale,
  }
}

/**
 * 把 bbox 裁剪到原图范围内并换算为显示用的 CSS 盒模型尺寸。
 *
 * 裁剪仅用于显示，不修改原始标注；当前后端会拒绝越界或无效框。
 * 拒绝非法端点或视口；返回 `null` 表示不能显示或裁剪后为空。
 */
export function bboxToDisplay(bbox: Bbox, viewport: Viewport, image: ImageSize):
  { left: number; top: number; width: number; height: number } | null {
  const [xMin, yMin, xMax, yMax] = bbox
  const values = [...bbox, viewport.scale, viewport.offsetX, viewport.offsetY, image.width, image.height]
  if (!values.every(Number.isFinite) || viewport.scale <= 0 || image.width <= 0
    || image.height <= 0 || xMax <= xMin || yMax <= yMin) return null
  const left = Math.max(0, xMin)
  const top = Math.max(0, yMin)
  const right = Math.min(image.width, xMax)
  const bottom = Math.min(image.height, yMax)
  if (right <= left || bottom <= top) return null
  return {
    left: left * viewport.scale + viewport.offsetX,
    top: top * viewport.scale + viewport.offsetY,
    width: (right - left) * viewport.scale,
    height: (bottom - top) * viewport.scale,
  }
}

/** 统计框的像素面积；界面必须说明它不是病害面积。 */
export function bboxPixelArea(bbox: Bbox): number {
  if (!bbox.every(Number.isFinite)) throw new RangeError('框坐标必须为有限数值')
  const [xMin, yMin, xMax, yMax] = bbox
  return Math.max(0, xMax - xMin) * Math.max(0, yMax - yMin)
}

/** 坐标换算仅接受有限数值和严格正的缩放比例。 */
function checkCoordinates(x: number, y: number, viewport: Viewport): void {
  if (![x, y, viewport.scale, viewport.offsetX, viewport.offsetY].every(Number.isFinite)
    || viewport.scale <= 0) throw new RangeError('坐标和视口必须有效且缩放比例大于 0')
}
