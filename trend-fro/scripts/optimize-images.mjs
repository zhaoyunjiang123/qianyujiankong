/**
 * 构建期图片压缩（纯内存处理）
 *
 * 单文件版要把所有图片转成 base64 内联，体积直接决定文件大小。
 * public 里的 logo.png 有 1536×1536、1.3MB，作为 favicon 太奢侈。
 *
 * 这里用 Node 内置 zlib 手写 PNG 解码/编码，把过大的图在内存中缩到
 * 合理尺寸 —— 不引入 sharp/imagemagick 等额外依赖
 * （本项目 @vitejs/plugin-vue@5 与 vite 7 存在 peer 冲突，
 *   再装第三方包会加剧依赖问题）。
 *
 * 重要：只做内存处理，不改动 public/ 下的原始文件。
 */

import { deflateSync, inflateSync } from 'zlib'

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])

/** 读取 PNG 的 IHDR / IDAT */
function readChunks(buf) {
  if (!buf.subarray(0, 8).equals(PNG_SIGNATURE)) {
    throw new Error('不是 PNG 文件')
  }
  let offset = 8
  let ihdr = null
  const idat = []

  while (offset < buf.length) {
    const length = buf.readUInt32BE(offset)
    const type = buf.toString('ascii', offset + 4, offset + 8)
    const data = buf.subarray(offset + 8, offset + 8 + length)
    offset += 12 + length

    if (type === 'IHDR') ihdr = data
    else if (type === 'IDAT') idat.push(data)
    else if (type === 'IEND') break
  }

  if (!ihdr) throw new Error('缺少 IHDR')
  return { ihdr, idat: Buffer.concat(idat) }
}

/** PNG 反滤波，还原原始像素 */
function unfilter(raw, width, height, bytesPerPixel) {
  const stride = width * bytesPerPixel
  const out = Buffer.alloc(stride * height)
  let pos = 0

  for (let y = 0; y < height; y++) {
    const filterType = raw[pos++]
    const rowStart = y * stride
    const prevStart = (y - 1) * stride

    for (let x = 0; x < stride; x++) {
      const rawByte = raw[pos + x]
      const a = x >= bytesPerPixel ? out[rowStart + x - bytesPerPixel] : 0
      const b = y > 0 ? out[prevStart + x] : 0
      const c = x >= bytesPerPixel && y > 0 ? out[prevStart + x - bytesPerPixel] : 0

      let value
      switch (filterType) {
        case 0: value = rawByte; break
        case 1: value = rawByte + a; break
        case 2: value = rawByte + b; break
        case 3: value = rawByte + ((a + b) >> 1); break
        case 4: {
          const p = a + b - c
          const pa = Math.abs(p - a)
          const pb = Math.abs(p - b)
          const pc = Math.abs(p - c)
          const pred = pa <= pb && pa <= pc ? a : pb <= pc ? b : c
          value = rawByte + pred
          break
        }
        default: throw new Error('未知的 PNG 过滤器类型: ' + filterType)
      }
      out[rowStart + x] = value & 0xff
    }
    pos += stride
  }
  return out
}

/** 盒式降采样 */
function downsample(pixels, srcW, srcH, dstW, dstH, bytesPerPixel) {
  const out = Buffer.alloc(dstW * dstH * bytesPerPixel)
  const xRatio = srcW / dstW
  const yRatio = srcH / dstH

  for (let y = 0; y < dstH; y++) {
    const y0 = Math.floor(y * yRatio)
    const y1 = Math.min(srcH, Math.max(y0 + 1, Math.floor((y + 1) * yRatio)))

    for (let x = 0; x < dstW; x++) {
      const x0 = Math.floor(x * xRatio)
      const x1 = Math.min(srcW, Math.max(x0 + 1, Math.floor((x + 1) * xRatio)))

      const sums = new Array(bytesPerPixel).fill(0)
      let count = 0
      for (let sy = y0; sy < y1; sy++) {
        for (let sx = x0; sx < x1; sx++) {
          const si = (sy * srcW + sx) * bytesPerPixel
          for (let c = 0; c < bytesPerPixel; c++) sums[c] += pixels[si + c]
          count++
        }
      }
      const di = (y * dstW + x) * bytesPerPixel
      for (let c = 0; c < bytesPerPixel; c++) {
        out[di + c] = Math.round(sums[c] / count)
      }
    }
  }
  return out
}

/** CRC32 */
const CRC_TABLE = (() => {
  const table = new Int32Array(256)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    }
    table[n] = c
  }
  return table
})()

function crc32(buf) {
  let c = 0xffffffff
  for (let i = 0; i < buf.length; i++) {
    c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8)
  }
  return (c ^ 0xffffffff) >>> 0
}

/** 组装 PNG chunk */
function makeChunk(type, data) {
  const typeBuf = Buffer.from(type, 'ascii')
  const len = Buffer.alloc(4)
  len.writeUInt32BE(data.length)
  const crcBuf = Buffer.alloc(4)
  crcBuf.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])))
  return Buffer.concat([len, typeBuf, data, crcBuf])
}

/**
 * 缩放 PNG（仅支持 8bit 的 灰度/RGB/RGBA）
 * 尺寸已达标时返回 null（调用方保留原图）
 */
export function resizePng(buffer, maxSize) {
  const { ihdr, idat } = readChunks(buffer)

  const width = ihdr.readUInt32BE(0)
  const height = ihdr.readUInt32BE(4)
  const bitDepth = ihdr[8]
  const colorType = ihdr[9]

  if (bitDepth !== 8) return null
  const channelsByType = { 0: 1, 2: 3, 4: 2, 6: 4 }
  const bytesPerPixel = channelsByType[colorType]
  if (!bytesPerPixel) return null

  if (width <= maxSize && height <= maxSize) return null

  const scale = maxSize / Math.max(width, height)
  const dstW = Math.max(1, Math.round(width * scale))
  const dstH = Math.max(1, Math.round(height * scale))

  const raw = inflateSync(idat)
  const pixels = unfilter(raw, width, height, bytesPerPixel)
  const scaled = downsample(pixels, width, height, dstW, dstH, bytesPerPixel)

  // 重新编码（filter type 0 = None）
  const scanlines = Buffer.alloc((dstW * bytesPerPixel + 1) * dstH)
  for (let y = 0; y < dstH; y++) {
    const offset = y * (dstW * bytesPerPixel + 1)
    scanlines[offset] = 0
    scaled.copy(scanlines, offset + 1, y * dstW * bytesPerPixel, (y + 1) * dstW * bytesPerPixel)
  }

  const newIhdr = Buffer.alloc(13)
  newIhdr.writeUInt32BE(dstW, 0)
  newIhdr.writeUInt32BE(dstH, 4)
  newIhdr[8] = bitDepth
  newIhdr[9] = colorType

  const out = Buffer.concat([
    PNG_SIGNATURE,
    makeChunk('IHDR', newIhdr),
    makeChunk('IDAT', deflateSync(scanlines, { level: 9 })),
    makeChunk('IEND', Buffer.alloc(0))
  ])

  return { buffer: out, width: dstW, height: dstH }
}
