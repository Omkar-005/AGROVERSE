/**
 * Client-side photo compression (CLAUDE.md: capture from the camera, compress before upload,
 * target under 300 KB). A phone camera produces 3-8 MB; on mobile data that is the difference
 * between an upload that finishes and one that drops.
 */

export const PHOTO_BUDGET_BYTES = 300 * 1024
const MAX_EDGE = 1600
const MIN_EDGE = 640
const QUALITIES = [0.82, 0.7, 0.58, 0.46]

/** Encode the image at a longest-edge size and JPEG quality. Injected so the search is testable. */
export type Encoder = (maxEdge: number, quality: number) => Promise<Blob>

/**
 * Find the largest encoding that fits the budget: try each quality at the current size, then
 * shrink the picture by a quarter and try again. If even the smallest size at the lowest quality
 * is over budget, return that smallest attempt rather than failing; the server's own size limit
 * still applies.
 */
export async function fitUnderBudget(
  encode: Encoder, budget = PHOTO_BUDGET_BYTES, startEdge = MAX_EDGE,
): Promise<Blob> {
  let edge = startEdge
  let last: Blob | null = null
  for (;;) {
    for (const q of QUALITIES) {
      last = await encode(edge, q)
      if (last.size <= budget) return last
    }
    const next = Math.floor(edge * 0.75)
    if (next < MIN_EDGE) return last as Blob
    edge = next
  }
}

/** Browser path: decode with createImageBitmap, draw to a canvas, encode as JPEG. */
export async function compressPhoto(file: File): Promise<File> {
  if (file.size <= PHOTO_BUDGET_BYTES && file.type === 'image/jpeg') return file
  const bitmap = await createImageBitmap(file)
  const encode: Encoder = (maxEdge, quality) => {
    const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(bitmap.width * scale))
    canvas.height = Math.max(1, Math.round(bitmap.height * scale))
    canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('encode failed'))), 'image/jpeg', quality),
    )
  }
  try {
    const blob = await fitUnderBudget(encode)
    const name = file.name.replace(/\.[^.]+$/, '') || 'photo'
    return new File([blob], `${name}.jpg`, { type: 'image/jpeg' })
  } finally {
    bitmap.close()
  }
}
