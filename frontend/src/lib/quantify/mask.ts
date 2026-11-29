/** 掩膜 PNG 解码与整图二值化工具；只支持后端契约中的 8 位 LA/RGBA PNG。 */

export interface DecodedMask {
  readonly width: number
  readonly height: number
  /** 与图像同序的 alpha 通道，0–255。 */
  readonly alpha: Uint8Array
}

export interface BinaryMask {
  readonly width: number
  readonly height: number
  /** 横向逐行存储，1 表示前景。 */
  readonly data: Uint8Array
}

export interface PixelRect {
  readonly x: number
  readonly y: number
  readonly width: number
  readonly height: number
}

export const FOREGROUND_ALPHA = 128
export const MAX_MASK_PIXELS = 40_000_000

const PNG_SIGNATURE = [137, 80, 78, 71, 13, 10, 26, 10]
const PNG_CHANNELS: Record<number, number> = { 4: 2, 6: 4 }

function toBytes(base64: string): Uint8Array {
  let binary: string
  try {
    binary = atob(base64)
  } catch {
    throw new Error('掩膜不是合法的 base64')
  }
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

function readChunkType(bytes: Uint8Array, offset: number): string {
  return String.fromCharCode(bytes[offset], bytes[offset + 1], bytes[offset + 2], bytes[offset + 3])
}

function paeth(left: number, up: number, upLeft: number): number {
  const estimate = left + up - upLeft
  const toLeft = Math.abs(estimate - left)
  const toUp = Math.abs(estimate - up)
  const toUpLeft = Math.abs(estimate - upLeft)
  if (toLeft <= toUp && toLeft <= toUpLeft) return left
  if (toUp <= toUpLeft) return up
  return upLeft
}

/** 逐行反滤波；PNG 的 filter 类型 0–4。 */
function unfilter(raw: Uint8Array, width: number, height: number, bpp: number): Uint8Array {
  const stride = width * bpp
  if (raw.length < height * (stride + 1)) {
    throw new Error('掩膜 PNG 像素数据不完整')
  }
  const output = new Uint8Array(height * stride)
  let source = 0
  for (let y = 0; y < height; y += 1) {
    const filter = raw[source]
    source += 1
    const row = y * stride
    for (let x = 0; x < stride; x += 1) {
      const left = x >= bpp ? output[row + x - bpp] : 0
      const up = y > 0 ? output[row - stride + x] : 0
      const upLeft = y > 0 && x >= bpp ? output[row - stride + x - bpp] : 0
      const value = raw[source]
      source += 1
      let restored = value
      if (filter === 1) restored = value + left
      else if (filter === 2) restored = value + up
      else if (filter === 3) restored = value + ((left + up) >> 1)
      else if (filter === 4) restored = value + paeth(left, up, upLeft)
      else if (filter !== 0) throw new Error(`掩膜 PNG 使用了不支持的滤波类型 ${filter}`)
      output[row + x] = restored & 0xff
    }
  }
  return output
}

/**
 * 解码后端返回的 base64 LA/RGBA PNG，提取 alpha 通道。
 *
 * 只接受 8 位、非隔行的 LA（colorType 4）或 RGBA（colorType 6）PNG；
 * 其他格式直接报错，不猜测颜色约定。
 */
export async function decodeMaskPng(base64: string): Promise<DecodedMask> {
  const bytes = toBytes(base64)
  if (bytes.length < PNG_SIGNATURE.length) throw new Error('掩膜 PNG 过短')
  for (let index = 0; index < PNG_SIGNATURE.length; index += 1) {
    if (bytes[index] !== PNG_SIGNATURE[index]) throw new Error('掩膜不是 PNG 文件')
  }

  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  let offset = PNG_SIGNATURE.length
  let width = 0
  let height = 0
  let channels = 0
  let sawHeader = false
  const idat: Uint8Array[] = []
  let idatLength = 0

  while (offset + 12 <= bytes.length) {
    const length = view.getUint32(offset)
    offset += 4
    const type = readChunkType(bytes, offset)
    offset += 4
    if (offset + length + 4 > bytes.length) throw new Error('掩膜 PNG 数据块长度越界')
    const data = bytes.subarray(offset, offset + length)
    offset += length + 4
    if (type === 'IHDR') {
      if (length !== 13) throw new Error('掩膜 PNG 头长度不正确')
      const header = new DataView(data.buffer, data.byteOffset, data.byteLength)
      width = header.getUint32(0)
      height = header.getUint32(4)
      const bitDepth = data[8]
      const colorType = data[9]
      const compression = data[10]
      const filter = data[11]
      const interlace = data[12]
      channels = PNG_CHANNELS[colorType] ?? 0
      if (bitDepth !== 8 || channels === 0) {
        throw new Error('掩膜 PNG 必须是 8 位 LA 或 RGBA')
      }
      if (compression !== 0 || filter !== 0 || interlace !== 0) {
        throw new Error('掩膜 PNG 使用了不支持的压缩、滤波或隔行方式')
      }
      sawHeader = true
    } else if (type === 'IDAT') {
      idat.push(data)
      idatLength += data.length
    } else if (type === 'IEND') {
      break
    }
  }

  if (!sawHeader || width <= 0 || height <= 0) throw new Error('掩膜 PNG 缺少有效尺寸')
  if (width * height > MAX_MASK_PIXELS) throw new Error('掩膜像素数超过上限')
  if (idat.length === 0) throw new Error('掩膜 PNG 缺少像素数据')

  const compressed = new Uint8Array(idatLength)
  let cursor = 0
  for (const chunk of idat) {
    compressed.set(chunk, cursor)
    cursor += chunk.length
  }
  let raw: Uint8Array
  try {
    const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream('deflate'))
    raw = new Uint8Array(await new Response(stream).arrayBuffer())
  } catch {
    throw new Error('掩膜 PNG 解压失败')
  }

  const pixels = unfilter(raw, width, height, channels)
  const alpha = new Uint8Array(width * height)
  const alphaOffset = channels - 1
  for (let index = 0; index < alpha.length; index += 1) {
    alpha[index] = pixels[index * channels + alphaOffset]
  }
  return { width, height, alpha }
}

export function createMask(width: number, height: number): BinaryMask {
  return { width, height, data: new Uint8Array(width * height) }
}

/** 把裁剪掩膜按原图偏移写入目标掩膜；越界像素忽略。 */
export function placeMask(
  target: BinaryMask,
  mask: DecodedMask,
  offsetX: number,
  offsetY: number,
): void {
  const startX = Math.max(0, -offsetX)
  const startY = Math.max(0, -offsetY)
  const endX = Math.min(mask.width, target.width - offsetX)
  const endY = Math.min(mask.height, target.height - offsetY)
  for (let y = startY; y < endY; y += 1) {
    const targetRow = (offsetY + y) * target.width + offsetX
    const maskRow = y * mask.width
    for (let x = startX; x < endX; x += 1) {
      if (mask.alpha[maskRow + x] >= FOREGROUND_ALPHA) {
        target.data[targetRow + x] = 1
      }
    }
  }
}

export function unionBinaryMasks(masks: readonly BinaryMask[]): BinaryMask {
  const first = masks[0]
  if (!first) throw new Error('没有可合并的掩膜')
  const result = createMask(first.width, first.height)
  for (const mask of masks) {
    if (mask.width !== result.width || mask.height !== result.height) {
      throw new Error('合并掩膜尺寸不一致')
    }
    for (let index = 0; index < result.data.length; index += 1) {
      result.data[index] |= mask.data[index]
    }
  }
  return result
}

/** 只保留矩形内像素，返回同尺寸掩膜；矩形先裁剪到图像范围。 */
export function clipMask(mask: BinaryMask, rect: PixelRect): BinaryMask {
  const left = Math.max(0, Math.min(mask.width, Math.floor(rect.x)))
  const top = Math.max(0, Math.min(mask.height, Math.floor(rect.y)))
  const right = Math.max(left, Math.min(mask.width, Math.floor(rect.x + rect.width)))
  const bottom = Math.max(top, Math.min(mask.height, Math.floor(rect.y + rect.height)))
  const result = createMask(mask.width, mask.height)
  for (let y = top; y < bottom; y += 1) {
    const row = y * mask.width
    for (let x = left; x < right; x += 1) {
      result.data[row + x] = mask.data[row + x]
    }
  }
  return result
}

/** 返回前景内容的最小外接矩形；空掩膜返回 null。 */
export function contentBounds(mask: BinaryMask): PixelRect | null {
  let minX = mask.width
  let minY = mask.height
  let maxX = -1
  let maxY = -1
  for (let y = 0; y < mask.height; y += 1) {
    const row = y * mask.width
    for (let x = 0; x < mask.width; x += 1) {
      if (!mask.data[row + x]) continue
      if (x < minX) minX = x
      if (x > maxX) maxX = x
      if (y < minY) minY = y
      if (y > maxY) maxY = y
    }
  }
  if (maxX < 0) return null
  return { x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1 }
}

export function countMask(mask: BinaryMask): number {
  let count = 0
  for (let index = 0; index < mask.data.length; index += 1) {
    count += mask.data[index]
  }
  return count
}
