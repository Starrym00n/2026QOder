/** 像素几何量：骨架、主路径、距离变换宽度与 PCA 方向。 */

import type { BinaryMask, PixelRect } from './mask'
import { contentBounds, countMask } from './mask'

export const DEFAULT_MIN_WIDTH_PX = 2
const SQRT2 = Math.SQRT2
const INF = 1e20

export interface PixelGeometry {
  readonly areaPx: number
  readonly perimeterPx: number
  readonly bbox: PixelRect | null
  readonly skeletonLengthPx: number
  readonly longestPathPx: number
  readonly meanWidthPx: number | null
  readonly maxWidthPx: number | null
  readonly orientationDeg: number | null
  readonly widthMeasurable: boolean
}

export interface MeasureOptions {
  readonly minWidthPx?: number
}

interface CroppedMask {
  readonly width: number
  readonly height: number
  readonly data: Uint8Array
}

/** 把内容区域外扩 1 px 背景后返回，骨架与距离变换都在此缓冲上计算。 */
function cropWithPadding(mask: BinaryMask, bounds: PixelRect, padding: number): CroppedMask {
  const width = bounds.width + padding * 2
  const height = bounds.height + padding * 2
  const data = new Uint8Array(width * height)
  for (let y = 0; y < bounds.height; y += 1) {
    const sourceRow = (bounds.y + y) * mask.width + bounds.x
    const targetRow = (y + padding) * width + padding
    data.set(mask.data.subarray(sourceRow, sourceRow + bounds.width), targetRow)
  }
  return { width, height, data }
}

/** 4 邻域前景—背景边数，用于面积误差的一阶边界传播。 */
function boundaryEdges(mask: BinaryMask): number {
  let edges = 0
  const { width, height, data } = mask
  for (let y = 0; y < height; y += 1) {
    const row = y * width
    for (let x = 0; x < width; x += 1) {
      if (!data[row + x]) continue
      if (x === 0 || !data[row + x - 1]) edges += 1
      if (x === width - 1 || !data[row + x + 1]) edges += 1
      if (y === 0 || !data[row - width + x]) edges += 1
      if (y === height - 1 || !data[row + width + x]) edges += 1
    }
  }
  return edges
}

function at(data: Uint8Array, width: number, x: number, y: number): number {
  return data[y * width + x]
}

/** Zhang-Suen 细化；输入与输出均为逐行二值缓冲。 */
export function zhangSuenThin(
  source: Uint8Array,
  width: number,
  height: number,
): Uint8Array {
  const paddedWidth = width + 2
  const paddedHeight = height + 2
  const image = new Uint8Array(paddedWidth * paddedHeight)
  for (let y = 0; y < height; y += 1) {
    image.set(
      source.subarray(y * width, (y + 1) * width),
      (y + 1) * paddedWidth + 1,
    )
  }

  const remove: number[] = []
  let changed = true
  const passes = [
    (p2: number, p4: number, p6: number, p8: number) => p2 * p4 * p6 === 0 && p4 * p6 * p8 === 0,
    (p2: number, p4: number, p6: number, p8: number) => p2 * p4 * p8 === 0 && p2 * p6 * p8 === 0,
  ]

  while (changed) {
    changed = false
    for (const pass of passes) {
      remove.length = 0
      for (let y = 1; y <= height; y += 1) {
        for (let x = 1; x <= width; x += 1) {
          if (image[y * paddedWidth + x] === 0) continue
          const p2 = at(image, paddedWidth, x, y - 1)
          const p3 = at(image, paddedWidth, x + 1, y - 1)
          const p4 = at(image, paddedWidth, x + 1, y)
          const p5 = at(image, paddedWidth, x + 1, y + 1)
          const p6 = at(image, paddedWidth, x, y + 1)
          const p7 = at(image, paddedWidth, x - 1, y + 1)
          const p8 = at(image, paddedWidth, x - 1, y)
          const p9 = at(image, paddedWidth, x - 1, y - 1)
          const count = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
          if (count < 2 || count > 6) continue
          const ring = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
          let transitions = 0
          for (let index = 0; index < 8; index += 1) {
            if (ring[index] === 0 && ring[index + 1] === 1) transitions += 1
          }
          if (transitions !== 1) continue
          if (pass(p2, p4, p6, p8)) remove.push(y * paddedWidth + x)
        }
      }
      if (remove.length > 0) {
        changed = true
        for (const index of remove) image[index] = 0
      }
    }
  }

  const result = new Uint8Array(width * height)
  for (let y = 0; y < height; y += 1) {
    result.set(
      image.subarray((y + 1) * paddedWidth + 1, (y + 1) * paddedWidth + 1 + width),
      y * width,
    )
  }
  return result
}

interface SkeletonMetrics {
  readonly lengthPx: number
  readonly longestPathPx: number
}

class MinHeap {
  private readonly nodes: number[] = []
  private readonly costs: number[] = []

  get size(): number {
    return this.nodes.length
  }

  push(node: number, cost: number): void {
    this.nodes.push(node)
    this.costs.push(cost)
    let index = this.nodes.length - 1
    while (index > 0) {
      const parent = (index - 1) >> 1
      if (this.costs[parent] <= this.costs[index]) break
      this.swap(parent, index)
      index = parent
    }
  }

  pop(): { node: number; cost: number } {
    const node = this.nodes[0]
    const cost = this.costs[0]
    const lastNode = this.nodes.pop() as number
    const lastCost = this.costs.pop() as number
    if (this.nodes.length > 0) {
      this.nodes[0] = lastNode
      this.costs[0] = lastCost
      let index = 0
      while (true) {
        const left = index * 2 + 1
        const right = left + 1
        let smallest = index
        if (left < this.nodes.length && this.costs[left] < this.costs[smallest]) smallest = left
        if (right < this.nodes.length && this.costs[right] < this.costs[smallest]) smallest = right
        if (smallest === index) break
        this.swap(index, smallest)
        index = smallest
      }
    }
    return { node, cost }
  }

  private swap(left: number, right: number): void {
    ;[this.nodes[left], this.nodes[right]] = [this.nodes[right], this.nodes[left]]
    ;[this.costs[left], this.costs[right]] = [this.costs[right], this.costs[left]]
  }
}

function dijkstra(skeleton: Uint8Array, width: number, height: number, start: number): Float64Array {
  const distance = new Float64Array(width * height).fill(Infinity)
  distance[start] = 0
  const heap = new MinHeap()
  heap.push(start, 0)
  while (heap.size > 0) {
    const { node, cost } = heap.pop()
    if (cost > distance[node]) continue
    const x = node % width
    const y = (node - x) / width
    for (let dy = -1; dy <= 1; dy += 1) {
      for (let dx = -1; dx <= 1; dx += 1) {
        if (dx === 0 && dy === 0) continue
        const nx = x + dx
        const ny = y + dy
        if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue
        const next = ny * width + nx
        if (!skeleton[next]) continue
        const step = dx === 0 || dy === 0 ? 1 : SQRT2
        if (cost + step < distance[next]) {
          distance[next] = cost + step
          heap.push(next, cost + step)
        }
      }
    }
  }
  return distance
}

class UnionFind {
  private readonly parent: Int32Array

  constructor(size: number) {
    this.parent = new Int32Array(size).fill(-1)
  }

  add(node: number): void {
    this.parent[node] = node
  }

  find(node: number): number {
    let root = node
    while (this.parent[root] !== root) root = this.parent[root]
    while (this.parent[node] !== root) {
      const next = this.parent[node]
      this.parent[node] = root
      node = next
    }
    return root
  }

  union(left: number, right: number): boolean {
    const leftRoot = this.find(left)
    const rightRoot = this.find(right)
    if (leftRoot === rightRoot) return false
    this.parent[rightRoot] = leftRoot
    return true
  }
}

/** 骨架图的生成森林总长：先取正交边，再取对角边，避免交叉点捷径重复计数。 */
function skeletonLength(skeleton: Uint8Array, width: number, height: number): number {
  const unionFind = new UnionFind(width * height)
  for (let index = 0; index < skeleton.length; index += 1) {
    if (skeleton[index]) unionFind.add(index)
  }
  let lengthPx = 0
  const orthogonal = [[1, 0], [0, 1]] as const
  const diagonal = [[1, 1], [1, -1]] as const
  for (const [dx, dy] of orthogonal) {
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const index = y * width + x
        const nx = x + dx
        const ny = y + dy
        if (!skeleton[index] || nx >= width || ny >= height) continue
        if (skeleton[ny * width + nx] && unionFind.union(index, ny * width + nx)) {
          lengthPx += 1
        }
      }
    }
  }
  for (const [dx, dy] of diagonal) {
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const index = y * width + x
        const nx = x + dx
        const ny = y + dy
        if (!skeleton[index] || nx < 0 || ny < 0 || nx >= width || ny >= height) continue
        if (skeleton[ny * width + nx] && unionFind.union(index, ny * width + nx)) {
          lengthPx += SQRT2
        }
      }
    }
  }
  return lengthPx
}

/** 返回骨架中像素最多的连通分量；主路径只在该分量上计算。 */
function largestComponent(
  skeleton: Uint8Array,
  width: number,
  height: number,
): number[] {
  const visited = new Uint8Array(skeleton.length)
  let largest: number[] = []
  for (let start = 0; start < skeleton.length; start += 1) {
    if (!skeleton[start] || visited[start]) continue
    const nodes: number[] = []
    const queue: number[] = [start]
    visited[start] = 1
    for (let head = 0; head < queue.length; head += 1) {
      const node = queue[head]
      nodes.push(node)
      const x = node % width
      const y = (node - x) / width
      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          if (dx === 0 && dy === 0) continue
          const nx = x + dx
          const ny = y + dy
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue
          const next = ny * width + nx
          if (skeleton[next] && !visited[next]) {
            visited[next] = 1
            queue.push(next)
          }
        }
      }
    }
    if (nodes.length > largest.length) largest = nodes
  }
  return largest
}

function skeletonMetrics(skeleton: Uint8Array, width: number, height: number): SkeletonMetrics {
  const component = largestComponent(skeleton, width, height)
  if (component.length === 0) return { lengthPx: 0, longestPathPx: 0 }
  const lengthPx = skeletonLength(skeleton, width, height)
  const first = component[0]
  const startDistance = dijkstra(skeleton, width, height, first)
  let far = first
  let farDistance = 0
  for (const node of component) {
    if (startDistance[node] > farDistance) {
      farDistance = startDistance[node]
      far = node
    }
  }
  const endDistance = dijkstra(skeleton, width, height, far)
  let longestPathPx = 0
  for (const node of component) {
    if (endDistance[node] > longestPathPx) longestPathPx = endDistance[node]
  }
  return { lengthPx, longestPathPx }
}

function edt1d(f: Float64Array, length: number): Float64Array {
  const d = new Float64Array(length)
  const v = new Int32Array(length)
  const z = new Float64Array(length + 1)
  let k = 0
  v[0] = 0
  z[0] = -Infinity
  z[1] = Infinity
  for (let q = 1; q < length; q += 1) {
    let s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
    while (s <= z[k]) {
      k -= 1
      s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
    }
    k += 1
    v[k] = q
    z[k] = s
    z[k + 1] = Infinity
  }
  k = 0
  for (let q = 0; q < length; q += 1) {
    while (z[k + 1] < q) k += 1
    const delta = q - v[k]
    d[q] = delta * delta + f[v[k]]
  }
  return d
}

/** 精确平方欧氏距离变换；背景为 0，前景为到最近背景的距离。 */
export function distanceTransform(
  foreground: Uint8Array,
  width: number,
  height: number,
): Float64Array {
  const rows = new Float64Array(width * height)
  for (let index = 0; index < rows.length; index += 1) {
    rows[index] = foreground[index] ? INF : 0
  }
  const column = new Float64Array(height)
  for (let x = 0; x < width; x += 1) {
    for (let y = 0; y < height; y += 1) column[y] = rows[y * width + x]
    const transformed = edt1d(column, height)
    for (let y = 0; y < height; y += 1) rows[y * width + x] = transformed[y]
  }
  const rowBuffer = new Float64Array(width)
  const result = new Float64Array(width * height)
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) rowBuffer[x] = rows[y * width + x]
    const transformed = edt1d(rowBuffer, width)
    for (let x = 0; x < width; x += 1) result[y * width + x] = transformed[x]
  }
  return result
}

function maxForegroundDistance(
  distances: Float64Array,
  foreground: Uint8Array,
): number {
  let max = 0
  for (let index = 0; index < distances.length; index += 1) {
    if (foreground[index] && distances[index] > max) max = distances[index]
  }
  return Math.sqrt(max)
}

/** PCA 长轴方向，归一到 [0, 180)；前景退化时返回 null。 */
export function principalAngle(
  mask: BinaryMask,
  bounds: PixelRect,
): number | null {
  let count = 0
  let sumX = 0
  let sumY = 0
  let sumXX = 0
  let sumYY = 0
  let sumXY = 0
  for (let y = 0; y < bounds.height; y += 1) {
    const row = (bounds.y + y) * mask.width + bounds.x
    for (let x = 0; x < bounds.width; x += 1) {
      if (!mask.data[row + x]) continue
      const px = x
      const py = y
      count += 1
      sumX += px
      sumY += py
      sumXX += px * px
      sumYY += py * py
      sumXY += px * py
    }
  }
  if (count < 3) return null
  const meanX = sumX / count
  const meanY = sumY / count
  const covXX = sumXX / count - meanX * meanX
  const covYY = sumYY / count - meanY * meanY
  const covXY = sumXY / count - meanX * meanY
  if (Math.abs(covXX) + Math.abs(covYY) + Math.abs(covXY) < 1e-9) return null
  let angle = (0.5 * Math.atan2(2 * covXY, covXX - covYY) * 180) / Math.PI
  if (angle < 0) angle += 180
  if (angle >= 180) angle -= 180
  return angle
}

export function measureMask(
  mask: BinaryMask,
  options: MeasureOptions = {},
): PixelGeometry {
  const minWidthPx = options.minWidthPx ?? DEFAULT_MIN_WIDTH_PX
  const areaPx = countMask(mask)
  const bounds = contentBounds(mask)
  if (areaPx === 0 || bounds === null) {
    return {
      areaPx: 0,
      perimeterPx: 0,
      bbox: null,
      skeletonLengthPx: 0,
      longestPathPx: 0,
      meanWidthPx: null,
      maxWidthPx: null,
      orientationDeg: null,
      widthMeasurable: false,
    }
  }
  const perimeterPx = boundaryEdges(mask)
  const cropped = cropWithPadding(mask, bounds, 1)
  const skeleton = zhangSuenThin(cropped.data, cropped.width, cropped.height)
  const metrics = skeletonMetrics(skeleton, cropped.width, cropped.height)
  const distances = distanceTransform(cropped.data, cropped.width, cropped.height)
  const maxDistance = maxForegroundDistance(distances, cropped.data)
  const meanWidthPx = metrics.lengthPx > 0 ? areaPx / metrics.lengthPx : null
  const maxWidthPx = maxDistance > 0 ? maxDistance * 2 : null
  return {
    areaPx,
    perimeterPx,
    bbox: bounds,
    skeletonLengthPx: metrics.lengthPx,
    longestPathPx: metrics.longestPathPx,
    meanWidthPx,
    maxWidthPx,
    orientationDeg: principalAngle(mask, bounds),
    widthMeasurable: meanWidthPx !== null && meanWidthPx >= minWidthPx,
  }
}
