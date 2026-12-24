package io.github.maiduchung2004.arkysuite.core.image

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.min
import kotlin.math.roundToInt

object Resize {

    fun areaU8(src: Img, dw: Int, dh: Int): Img = areaU8(src, 0, 0, src.width, src.height, dw, dh)

    fun areaU8(src: Img, x0: Int, y0: Int, sw: Int, sh: Int, dw: Int, dh: Int, rows: Int = dh): Img {
        require(dw > 0 && dh > 0) { "bad size ${dw}x$dh" }
        require(rows in 1..dh) { "bad rows $rows of $dh" }
        require(x0 >= 0 && y0 >= 0 && x0 + sw <= src.width && y0 + sh <= src.height) { "rect outside the image" }
        require(sw >= dw && sh >= dh) { "areaU8 only downscales (${sw}x$sh -> ${dw}x$dh)" }
        val cn = src.channels
        val stride = src.width * cn
        val s = src.data
        if (sw == dw && sh == dh) {
            val out = ByteArray(dw * rows * cn)
            for (y in 0 until rows) System.arraycopy(s, (y0 + y) * stride + x0 * cn, out, y * dw * cn, dw * cn)
            return Img(dw, rows, cn, out)
        }
        val scaleX = 1.0 / (dw.toDouble() / sw)
        val scaleY = 1.0 / (dh.toDouble() / sh)
        val iscaleX = scaleX.roundToInt()
        val iscaleY = scaleY.roundToInt()
        if (abs(scaleX - iscaleX) < EPS && abs(scaleY - iscaleY) < EPS) {
            return boxU8(src, x0, y0, dw, rows, iscaleX, iscaleY)
        }

        val xt = areaTable(sw, dw, scaleX)
        val yt = areaTable(sh, dh, scaleY)
        val out = ByteArray(dw * rows * cn)
        val sum = FloatArray(dw * cn)
        var bufA = FloatArray(dw * cn)
        var rowA = -1
        var bufB = FloatArray(dw * cn)
        var rowB = -1
        fun hrow(sy: Int): FloatArray {
            if (sy == rowA) return bufA
            if (sy == rowB) return bufB
            val t = bufA; bufA = bufB; rowA = rowB; bufB = t; rowB = sy
            val buf = bufB
            java.util.Arrays.fill(buf, 0f)
            val rowOff = (y0 + sy) * stride + x0 * cn
            for (dx in 0 until dw) {
                val di = dx * cn
                for (k in xt.start[dx] until xt.start[dx + 1]) {
                    val a = xt.alpha[k]
                    val si = rowOff + xt.si[k] * cn
                    for (c in 0 until cn) buf[di + c] += (s[si + c].toInt() and 0xFF) * a
                }
            }
            return buf
        }
        for (dy in 0 until rows) {
            var first = true
            for (j in yt.start[dy] until yt.start[dy + 1]) {
                val beta = yt.alpha[j]
                val buf = hrow(yt.si[j])
                if (first) {
                    for (i in sum.indices) sum[i] = beta * buf[i]
                    first = false
                } else {
                    for (i in sum.indices) sum[i] += beta * buf[i]
                }
            }
            val o = dy * dw * cn
            for (i in sum.indices) out[o + i] = satU8(sum[i])
        }
        return Img(dw, rows, cn, out)
    }

    fun areaRgbaToBgrU8(
        buf: java.nio.ByteBuffer,
        rowStride: Int,
        pixelStride: Int,
        x0: Int,
        y0: Int,
        sw: Int,
        sh: Int,
        dw: Int,
        dh: Int,
        rows: Int = dh,
    ): Img {
        require(dw > 0 && dh > 0) { "bad size ${dw}x$dh" }
        require(rows in 1..dh) { "bad rows $rows of $dh" }
        require(sw >= dw && sh >= dh) { "areaRgbaToBgrU8 only downscales (${sw}x$sh -> ${dw}x$dh)" }
        require(pixelStride >= 3) { "bad pixelStride $pixelStride" }
        val rowBytes = (sw - 1) * pixelStride + 3
        val out = ByteArray(dw * rows * 3)

        if (sw == dw && sh == dh) {
            val tmp = ByteArray(rowBytes)
            for (y in 0 until rows) {
                buf.position((y0 + y) * rowStride + x0 * pixelStride)
                buf.get(tmp, 0, rowBytes)
                var i = 0
                var o = y * dw * 3
                for (x in 0 until dw) {
                    out[o] = tmp[i + 2]
                    out[o + 1] = tmp[i + 1]
                    out[o + 2] = tmp[i]
                    o += 3
                    i += pixelStride
                }
            }
            return Img(dw, rows, 3, out)
        }

        val scaleX = 1.0 / (dw.toDouble() / sw)
        val scaleY = 1.0 / (dh.toDouble() / sh)
        val iscaleX = scaleX.roundToInt()
        val iscaleY = scaleY.roundToInt()
        if (abs(scaleX - iscaleX) < EPS && abs(scaleY - iscaleY) < EPS) {
            if (iscaleX == 2 && iscaleY == 2) {
                val r0 = ByteArray(rowBytes)
                val r1 = ByteArray(rowBytes)
                val step2 = pixelStride shl 1
                for (dy in 0 until rows) {
                    val sy = y0 + (dy shl 1)
                    buf.position(sy * rowStride + x0 * pixelStride)
                    buf.get(r0, 0, rowBytes)
                    buf.position((sy + 1) * rowStride + x0 * pixelStride)
                    buf.get(r1, 0, rowBytes)
                    var i = 0
                    var o = dy * dw * 3
                    for (dx in 0 until dw) {
                        val j = i + pixelStride
                        out[o] = (((r0[i + 2].toInt() and 0xFF) + (r0[j + 2].toInt() and 0xFF) +
                            (r1[i + 2].toInt() and 0xFF) + (r1[j + 2].toInt() and 0xFF) + 2) shr 2).toByte()
                        out[o + 1] = (((r0[i + 1].toInt() and 0xFF) + (r0[j + 1].toInt() and 0xFF) +
                            (r1[i + 1].toInt() and 0xFF) + (r1[j + 1].toInt() and 0xFF) + 2) shr 2).toByte()
                        out[o + 2] = (((r0[i].toInt() and 0xFF) + (r0[j].toInt() and 0xFF) +
                            (r1[i].toInt() and 0xFF) + (r1[j].toInt() and 0xFF) + 2) shr 2).toByte()
                        i += step2
                        o += 3
                    }
                }
                return Img(dw, rows, 3, out)
            }
            val area = iscaleX * iscaleY
            val sc = 1f / area
            val srcRows = Array(iscaleY) { ByteArray(rowBytes) }
            for (dy in 0 until rows) {
                for (yy in 0 until iscaleY) {
                    buf.position((y0 + dy * iscaleY + yy) * rowStride + x0 * pixelStride)
                    buf.get(srcRows[yy], 0, rowBytes)
                }
                for (dx in 0 until dw) {
                    var ab = 0; var ag = 0; var ar = 0
                    val base = dx * iscaleX * pixelStride
                    for (yy in 0 until iscaleY) {
                        val rr = srcRows[yy]
                        var idx = base
                        for (xx in 0 until iscaleX) {
                            ab += rr[idx + 2].toInt() and 0xFF
                            ag += rr[idx + 1].toInt() and 0xFF
                            ar += rr[idx].toInt() and 0xFF
                            idx += pixelStride
                        }
                    }
                    val o = (dy * dw + dx) * 3
                    if (area == 4) {
                        out[o] = ((ab + 2) shr 2).toByte()
                        out[o + 1] = ((ag + 2) shr 2).toByte()
                        out[o + 2] = ((ar + 2) shr 2).toByte()
                    } else {
                        out[o] = satU8(ab * sc)
                        out[o + 1] = satU8(ag * sc)
                        out[o + 2] = satU8(ar * sc)
                    }
                }
            }
            return Img(dw, rows, 3, out)
        }

        val xt = areaTable(sw, dw, scaleX)
        val yt = areaTable(sh, dh, scaleY)
        val across = xt.threeTerms
        val down = yt.threeTerms
        if (across != null && down != null) {
            return threeTermsRgbaToBgrU8(buf, rowStride, pixelStride, x0, y0, rowBytes, dw, rows, across, down, out)
        }
        val tmp = ByteArray(rowBytes)
        val sum = FloatArray(dw * 3)
        var bufA = FloatArray(dw * 3)
        var rowA = -1
        var bufB = FloatArray(dw * 3)
        var rowB = -1
        fun hrow(sy: Int): FloatArray {
            if (sy == rowA) return bufA
            if (sy == rowB) return bufB
            val t = bufA; bufA = bufB; rowA = rowB; bufB = t; rowB = sy
            val dst = bufB
            java.util.Arrays.fill(dst, 0f)
            buf.position((y0 + sy) * rowStride + x0 * pixelStride)
            buf.get(tmp, 0, rowBytes)
            for (dx in 0 until dw) {
                val di = dx * 3
                for (k in xt.start[dx] until xt.start[dx + 1]) {
                    val a = xt.alpha[k]
                    val si = xt.si[k] * pixelStride
                    dst[di] += (tmp[si + 2].toInt() and 0xFF) * a
                    dst[di + 1] += (tmp[si + 1].toInt() and 0xFF) * a
                    dst[di + 2] += (tmp[si].toInt() and 0xFF) * a
                }
            }
            return dst
        }
        for (dy in 0 until rows) {
            var first = true
            for (j in yt.start[dy] until yt.start[dy + 1]) {
                val beta = yt.alpha[j]
                val h = hrow(yt.si[j])
                if (first) {
                    for (i in sum.indices) sum[i] = beta * h[i]
                    first = false
                } else {
                    for (i in sum.indices) sum[i] += beta * h[i]
                }
            }
            val o = dy * dw * 3
            for (i in sum.indices) out[o + i] = satU8(sum[i])
        }
        return Img(dw, rows, 3, out)
    }

    private fun threeTermsRgbaToBgrU8(
        buf: java.nio.ByteBuffer,
        rowStride: Int,
        pixelStride: Int,
        x0: Int,
        y0: Int,
        rowBytes: Int,
        dw: Int,
        rows: Int,
        across: ThreeTerms,
        down: ThreeTerms,
        out: ByteArray,
    ): Img {
        val source = ByteArray(rowBytes)
        val sums = Array(TERMS) { FloatArray(dw * 3) }
        val rowOf = IntArray(TERMS) { -1 }
        fun sumOf(sy: Int): FloatArray {
            val slot = sy % TERMS
            if (rowOf[slot] != sy) {
                buf.position((y0 + sy) * rowStride + x0 * pixelStride)
                buf.get(source, 0, rowBytes)
                sumAcross(source, pixelStride, across, dw, sums[slot])
                rowOf[slot] = sy
            }
            return sums[slot]
        }
        for (dy in 0 until rows) {
            val k = dy * TERMS
            sumDown(
                sumOf(down.si[k]), sumOf(down.si[k + 1]), sumOf(down.si[k + 2]),
                down.alpha[k], down.alpha[k + 1], down.alpha[k + 2], out, dy * dw * 3,
            )
        }
        return Img(dw, rows, 3, out)
    }

    private fun sumAcross(source: ByteArray, pixelStride: Int, terms: ThreeTerms, dw: Int, sums: FloatArray) {
        val si = terms.si
        val alpha = terms.alpha
        for (dx in 0 until dw) {
            val di = dx * 3
            val k = dx * TERMS
            val p = si[k] * pixelStride
            val q = si[k + 1] * pixelStride
            val r = si[k + 2] * pixelStride
            val a = alpha[k]
            val b = alpha[k + 1]
            val c = alpha[k + 2]
            sums[di] = (source[p + 2].toInt() and 0xFF) * a + (source[q + 2].toInt() and 0xFF) * b + (source[r + 2].toInt() and 0xFF) * c
            sums[di + 1] = (source[p + 1].toInt() and 0xFF) * a + (source[q + 1].toInt() and 0xFF) * b + (source[r + 1].toInt() and 0xFF) * c
            sums[di + 2] = (source[p].toInt() and 0xFF) * a + (source[q].toInt() and 0xFF) * b + (source[r].toInt() and 0xFF) * c
        }
    }

    private fun sumDown(p: FloatArray, q: FloatArray, r: FloatArray, a: Float, b: Float, c: Float, out: ByteArray, at: Int) {
        for (i in p.indices) out[at + i] = satU8(a * p[i] + b * q[i] + c * r[i])
    }

    fun areaF32(src: FImg, dw: Int, dh: Int): FImg {
        require(dw > 0 && dh > 0) { "bad size ${dw}x$dh" }
        val sw = src.width
        val sh = src.height
        require(sw > 0 && sh > 0) { "empty source" }
        if (sw == dw && sh == dh) return FImg(sw, sh, src.data.copyOf())
        val invX = dw.toDouble() / sw
        val invY = dh.toDouble() / sh
        val scaleX = 1.0 / invX
        val scaleY = 1.0 / invY
        val s = src.data
        if (scaleX >= 1.0 && scaleY >= 1.0) {
            val iscaleX = scaleX.roundToInt()
            val iscaleY = scaleY.roundToInt()
            if (abs(scaleX - iscaleX) < EPS && abs(scaleY - iscaleY) < EPS) {
                val area = iscaleX * iscaleY
                val sc = 1f / area
                val out = FloatArray(dw * dh)
                for (dy in 0 until dh) for (dx in 0 until dw) {
                    var acc = 0f
                    for (yy in 0 until iscaleY) for (xx in 0 until iscaleX) {
                        acc += s[(dy * iscaleY + yy) * sw + dx * iscaleX + xx]
                    }
                    out[dy * dw + dx] = acc * sc
                }
                return FImg(dw, dh, out)
            }
            val xt = areaTable(sw, dw, scaleX)
            val yt = areaTable(sh, dh, scaleY)
            val out = FloatArray(dw * dh)
            val buf = FloatArray(dw)
            val sum = FloatArray(dw)
            for (dy in 0 until dh) {
                var first = true
                for (j in yt.start[dy] until yt.start[dy + 1]) {
                    val sy = yt.si[j]
                    val beta = yt.alpha[j]
                    java.util.Arrays.fill(buf, 0f)
                    for (dx in 0 until dw) {
                        for (k in xt.start[dx] until xt.start[dx + 1]) buf[dx] += s[sy * sw + xt.si[k]] * xt.alpha[k]
                    }
                    if (first) {
                        for (i in 0 until dw) sum[i] = beta * buf[i]
                        first = false
                    } else {
                        for (i in 0 until dw) sum[i] += beta * buf[i]
                    }
                }
                System.arraycopy(sum, 0, out, dy * dw, dw)
            }
            return FImg(dw, dh, out)
        }
        val xs = IntArray(dw)
        val xf = FloatArray(dw)
        for (dx in 0 until dw) {
            var sx = floor(dx * scaleX).toInt()
            var fx = ((dx + 1) - (sx + 1) * invX).toFloat()
            fx = if (fx <= 0f) 0f else fx - floor(fx.toDouble()).toFloat()
            if (sx < 0) { sx = 0; fx = 0f }
            if (sx >= sw - 1) { sx = sw - 1; fx = 0f }
            xs[dx] = sx
            xf[dx] = fx
        }
        val ys = IntArray(dh)
        val yf = FloatArray(dh)
        for (dy in 0 until dh) {
            var sy = floor(dy * scaleY).toInt()
            var fy = ((dy + 1) - (sy + 1) * invY).toFloat()
            fy = if (fy <= 0f) 0f else fy - floor(fy.toDouble()).toFloat()
            if (sy < 0) { sy = 0; fy = 0f }
            if (sy >= sh - 1) { sy = sh - 1; fy = 0f }
            ys[dy] = sy
            yf[dy] = fy
        }
        val hrows = FloatArray(sh * dw)
        for (y in 0 until sh) {
            val ro = y * sw
            for (dx in 0 until dw) {
                val sx = xs[dx]
                val fx = xf[dx]
                val a0 = 1f - fx
                hrows[y * dw + dx] = if (sx + 1 < sw) s[ro + sx] * a0 + s[ro + sx + 1] * fx else s[ro + sx] * a0
            }
        }
        val out = FloatArray(dw * dh)
        for (dy in 0 until dh) {
            val sy = ys[dy]
            val fy = yf[dy]
            val b0 = 1f - fy
            val r0 = sy * dw
            val r1 = min(sy + 1, sh - 1) * dw
            for (dx in 0 until dw) out[dy * dw + dx] = hrows[r0 + dx] * b0 + hrows[r1 + dx] * fy
        }
        return FImg(dw, dh, out)
    }


    private const val EPS = 2.220446049250313e-16

    private const val TERMS = 3

    private class ThreeTerms(val si: IntArray, val alpha: FloatArray)

    private class AreaTab(val start: IntArray, val si: IntArray, val alpha: FloatArray) {
        val threeTerms: ThreeTerms? by lazy {
            val outputs = start.size - 1
            if ((0 until outputs).any { start[it + 1] - start[it] > TERMS }) return@lazy null
            val sources = IntArray(outputs * TERMS)
            val weights = FloatArray(outputs * TERMS)
            for (output in 0 until outputs) for (term in 0 until TERMS) {
                val k = start[output] + term
                val isUsed = k < start[output + 1]
                sources[output * TERMS + term] = si[if (isUsed) k else start[output + 1] - 1]
                if (isUsed) weights[output * TERMS + term] = alpha[k]
            }
            ThreeTerms(sources, weights)
        }
    }

    private val tabCache = java.util.concurrent.ConcurrentHashMap<Long, AreaTab>()
    private const val TAB_CACHE_MAX = 64

    private fun areaTable(n: Int, dn: Int, scale: Double): AreaTab {
        val key = (n.toLong() shl 32) or dn.toLong()
        tabCache[key]?.let { return it }
        if (tabCache.size >= TAB_CACHE_MAX) tabCache.clear()
        return buildAreaTable(n, dn, scale).also { tabCache[key] = it }
    }

    private fun buildAreaTable(n: Int, dn: Int, scale: Double): AreaTab {
        val start = IntArray(dn + 1)
        val cap = dn * (floor(scale).toInt() + 3)
        val si = IntArray(cap)
        val al = FloatArray(cap)
        var k = 0
        for (d in 0 until dn) {
            start[d] = k
            val f1 = d * scale
            val f2 = f1 + scale
            val cell = min(scale, n - f1)
            var s2 = floor(f2).toInt()
            s2 = min(s2, n - 1)
            var s1 = ceil(f1).toInt()
            s1 = min(s1, s2)
            if (s1 - f1 > 1e-3) {
                si[k] = s1 - 1; al[k] = ((s1 - f1) / cell).toFloat(); k++
            }
            for (s in s1 until s2) {
                si[k] = s; al[k] = (1.0 / cell).toFloat(); k++
            }
            if (f2 - s2 > 1e-3) {
                si[k] = s2; al[k] = (min(min(f2 - s2, 1.0), cell) / cell).toFloat(); k++
            }
        }
        start[dn] = k
        return AreaTab(start, si.copyOf(k), al.copyOf(k))
    }

    private fun boxU8(src: Img, x0: Int, y0: Int, dw: Int, dh: Int, fx: Int, fy: Int): Img {
        val cn = src.channels
        val sw = src.width
        val s = src.data
        val out = ByteArray(dw * dh * cn)
        if (fx == 2 && fy == 2 && cn == 3) {
            val rowStride = sw * 3
            for (dy in 0 until dh) {
                var r0 = ((y0 + (dy shl 1)) * sw + x0) * 3
                var r1 = r0 + rowStride
                var o = dy * dw * 3
                for (dx in 0 until dw) {
                    out[o] = (((s[r0].toInt() and 0xFF) + (s[r0 + 3].toInt() and 0xFF) +
                        (s[r1].toInt() and 0xFF) + (s[r1 + 3].toInt() and 0xFF) + 2) shr 2).toByte()
                    out[o + 1] = (((s[r0 + 1].toInt() and 0xFF) + (s[r0 + 4].toInt() and 0xFF) +
                        (s[r1 + 1].toInt() and 0xFF) + (s[r1 + 4].toInt() and 0xFF) + 2) shr 2).toByte()
                    out[o + 2] = (((s[r0 + 2].toInt() and 0xFF) + (s[r0 + 5].toInt() and 0xFF) +
                        (s[r1 + 2].toInt() and 0xFF) + (s[r1 + 5].toInt() and 0xFF) + 2) shr 2).toByte()
                    r0 += 6
                    r1 += 6
                    o += 3
                }
            }
            return Img(dw, dh, cn, out)
        }
        val area = fx * fy
        val sc = 1f / area
        for (dy in 0 until dh) for (dx in 0 until dw) for (c in 0 until cn) {
            var acc = 0
            for (yy in 0 until fy) {
                val ro = ((y0 + dy * fy + yy) * sw + x0 + dx * fx) * cn + c
                for (xx in 0 until fx) acc += s[ro + xx * cn].toInt() and 0xFF
            }
            out[(dy * dw + dx) * cn + c] = if (area == 4) ((acc + 2) shr 2).toByte() else satU8(acc * sc)
        }
        return Img(dw, dh, cn, out)
    }

    private fun satU8(v: Float): Byte {
        val r = Math.rint(v.toDouble()).toInt()
        return (if (r < 0) 0 else if (r > 255) 255 else r).toByte()
    }
}
