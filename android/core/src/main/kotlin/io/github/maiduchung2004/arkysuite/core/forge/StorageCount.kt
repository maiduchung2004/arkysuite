package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.exp
import kotlin.math.sqrt

object StorageCount {
    const val CHARS = "0123456789/"
    const val W = 11
    const val ROW0 = 3
    const val ROW1 = 23
    const val H = ROW1 - ROW0
    const val INK = 115.0
    const val MAX_W = 12
    const val MIN = 0.85
    const val MARGIN = 0.08
    const val SIGMA = 0.8

    val KERNEL: FloatArray = run {
        val w = DoubleArray(3) { exp(-((it - 1) * (it - 1)) / (2 * SIGMA * SIGMA)) }
        val s = w.sum()
        FloatArray(3) { (w[it] / s).toFloat() }
    }

    class Prepared(val v: DoubleArray, val ss: Double) {
        val unit: DoubleArray = DoubleArray(v.size).also { u ->
            if (ss > 0.0) {
                val inv = 1.0 / sqrt(ss)
                for (i in v.indices) u[i] = v[i] * inv
            }
        }
    }

    class Samples(val byChar: Map<Char, List<Prepared>>)

    fun ink(img: Img, region: Rect): Triple<Int, Int, FloatArray> {
        val x0 = region.x0.coerceIn(0, img.width)
        val x1 = region.x1.coerceIn(x0, img.width)
        val y0 = region.y0.coerceIn(0, img.height)
        val y1 = region.y1.coerceIn(y0, img.height)
        val w = x1 - x0
        val h = y1 - y0
        val out = FloatArray(w * h)
        val ch = img.channels
        val g = if (ch >= 3) 1 else 0
        for (y in 0 until h) for (x in 0 until w) {
            out[y * w + x] = 255f - (img.data[((y0 + y) * img.width + x0 + x) * ch + g].toInt() and 0xFF)
        }
        return Triple(w, h, out)
    }

    fun spans(w: Int, h: Int, ink: FloatArray): List<Pair<Int, Int>> {
        val cols = BooleanArray(w) { x -> (0 until h).any { y -> ink[y * w + x] > INK } }
        val out = ArrayList<Pair<Int, Int>>()
        var x = 0
        while (x < w) {
            if (cols[x]) {
                val a = x
                while (x < w && cols[x]) x++
                out.add(Pair(a, x))
            } else x++
        }
        return out
    }

    fun window(w: Int, h: Int, ink: FloatArray, a: Int, b: Int, dx: Int, dy: Int): FloatArray? {
        val x = Math.floorDiv(a + b, 2) + dx - W / 2
        val y0 = ROW0 + dy
        val y1 = ROW1 + dy
        if (x < 0 || x + W > w || y0 < 0 || y1 > h) return null
        return FloatArray(W * H) { i -> ink[(y0 + i / W) * w + x + i % W] }
    }

    private fun reflect101(i: Int, n: Int): Int = when {
        n == 1 -> 0
        i < 0 -> -i
        i >= n -> 2 * n - 2 - i
        else -> i
    }

    fun blur(src: FloatArray, w: Int, h: Int, tmp: FloatArray = FloatArray(w * h), out: FloatArray = FloatArray(w * h)): FloatArray {
        val k = KERNEL
        for (y in 0 until h) for (x in 0 until w) {
            var s = 0f
            for (j in -1..1) s += k[j + 1] * src[y * w + reflect101(x + j, w)]
            tmp[y * w + x] = s
        }
        for (y in 0 until h) for (x in 0 until w) {
            var s = 0f
            for (j in -1..1) s += k[j + 1] * tmp[reflect101(y + j, h) * w + x]
            out[y * w + x] = s
        }
        return out
    }

    fun prepare(blurred: FloatArray): Prepared {
        var m = 0.0
        for (v in blurred) m += v
        m /= blurred.size
        val v = DoubleArray(blurred.size) { blurred[it] - m }
        var ss = 0.0
        for (d in v) ss += d * d
        return Prepared(v, ss)
    }

    fun ncc(a: Prepared, b: Prepared): Double {
        if (a.ss <= 0.0 || b.ss <= 0.0) return 0.0
        val av = a.unit
        val bv = b.unit
        var s = 0.0
        for (i in av.indices) s += av[i] * bv[i]
        return s
    }

    fun samples(sheet: Img): Samples {
        val g = if (sheet.channels >= 3) 1 else 0
        val out = LinkedHashMap<Char, MutableList<Prepared>>()
        for ((i, ch) in CHARS.withIndex()) {
            for (j in 0 until sheet.width / W) {
                val cell = FloatArray(W * H) { p ->
                    val y = i * H + p / W
                    val x = j * W + p % W
                    if (y < sheet.height) (sheet.data[(y * sheet.width + x) * sheet.channels + g].toInt() and 0xFF).toFloat() else 0f
                }
                if (cell.any { it > 0f }) out.getOrPut(ch) { ArrayList() }.add(prepare(blur(cell, W, H)))
            }
        }
        return Samples(out)
    }

    fun read(img: Img, region: Rect, samples: Samples): Pair<Int, Int>? {
        val (w, h, ink) = ink(img, region)
        val text = StringBuilder()
        val tmpBuf = FloatArray(W * H)
        val outBuf = FloatArray(W * H)
        for ((a, b) in spans(w, h, ink)) {
            if (b - a > MAX_W) return null
            val wins = ArrayList<Prepared>(9)
            for (dx in -1..1) for (dy in -1..1) {
                val win = window(w, h, ink, a, b, dx, dy) ?: continue
                wins.add(prepare(blur(win, W, H, tmpBuf, outBuf)))
            }
            if (wins.isEmpty()) return null
            var best = Double.NEGATIVE_INFINITY
            var second = Double.NEGATIVE_INFINITY
            var bestCh = '?'
            for ((ch, ss) in samples.byChar) {
                var m = Double.NEGATIVE_INFINITY
                for (win in wins) for (s in ss) {
                    val v = ncc(win, s)
                    if (v > m) m = v
                }
                if (m > best) {
                    second = best; best = m; bestCh = ch
                } else if (m > second) second = m
            }
            if (best < MIN || best - second < MARGIN) return null
            text.append(bestCh)
        }
        val t = text.toString()
        if (t.count { it == '/' } != 1) return null
        val (n, cap) = t.split('/')
        if (n.isEmpty() || cap.isEmpty()) return null
        val ni = n.toIntOrNull() ?: return null
        val ci = cap.toIntOrNull() ?: return null
        if (ni > ci) return null
        return Pair(ni, ci)
    }
}
