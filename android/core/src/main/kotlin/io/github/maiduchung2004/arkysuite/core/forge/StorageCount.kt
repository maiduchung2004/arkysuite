package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.exp
import kotlin.math.sqrt

/**
 * Port of forge.py's storage line reader (digit_ink, digit_spans, digit_window, load_digit_samples,
 * read_storage_count; idle-forge/forge.py): the "N/cap" line on the storage box, read character by character.
 *
 * ink = 255 - green over [ForgeLayout.STORAGE_COUNT_REGION] (already shifted by the centre group C); a character is a
 * run of columns with ink > [INK]; each one, 11 x 20 around its centre and moved by -1..1 px, is blurred (3 x 3 Gaussian,
 * sigma 0.8, border reflect-101 inside the window, like cv2.GaussianBlur on the cropped window) and compared (zero-mean
 * NCC, TM_CCOEFF_NORMED) with every sample of the sheet. Same thresholds as forge.py; parity: ForgeParityTest
 * (synthetic, committed) and ForgeDigitsParityTest (local calib frames).
 */
object StorageCount {
    const val CHARS = "0123456789/"
    const val W = 11                     // forge DIGIT_W
    const val ROW0 = 3                   // forge DIGIT_ROWS
    const val ROW1 = 23
    const val H = ROW1 - ROW0
    const val INK = 115.0                // forge DIGIT_INK
    const val MAX_W = 12                 // forge DIGIT_MAX_W
    const val MIN = 0.85                 // forge DIGIT_MIN
    const val MARGIN = 0.08              // forge DIGIT_MARGIN
    const val SIGMA = 0.8

    /** cv2.getGaussianKernel(3, 0.8) (float32 like the kernel cv2.GaussianBlur uses on float32 images). */
    val KERNEL: FloatArray = run {
        val w = DoubleArray(3) { exp(-((it - 1) * (it - 1)) / (2 * SIGMA * SIGMA)) }
        val s = w.sum()
        FloatArray(3) { (w[it] / s).toFloat() }
    }

    /** A blurred, zero-mean window, its sum of squares, and pre-normalized unit [DoubleArray] for fast dot-product NCC. */
    class Prepared(val v: DoubleArray, val ss: Double) {
        val unit: DoubleArray = DoubleArray(v.size).also { u ->
            if (ss > 0.0) {
                val inv = 1.0 / sqrt(ss)
                for (i in v.indices) u[i] = v[i] * inv
            }
        }
    }

    /** char -> blurred samples (forge.load_digit_samples). */
    class Samples(val byChar: Map<Char, List<Prepared>>)

    /** Ink (255 - green) of [region] of [img], row-major, [Rect.x1]-[Rect.x0] wide (clamped like numpy slicing). */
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

    /** forge.digit_spans: the column runs [a, b) with a pixel of ink > [INK], left to right. */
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

    /** forge.digit_window: the [W] x [H] window centred on [a, b), moved by (dx, dy); null outside the strip. */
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

    /** cv2.GaussianBlur(src, (3, 3), 0.8) of a [w] x [h] float image, default border (reflect-101). */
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

    /** forge._ncc: zero-mean normalised correlation, 0 when a side is flat. */
    fun ncc(a: Prepared, b: Prepared): Double {
        if (a.ss <= 0.0 || b.ss <= 0.0) return 0.0
        val av = a.unit
        val bv = b.unit
        var s = 0.0
        for (i in av.indices) s += av[i] * bv[i]
        return s
    }

    /** forge.load_digit_samples: row i of [sheet] (channel 1 when it has 3) holds the samples of CHARS[i], one per
     *  [W]-wide cell; an all-zero cell is empty. */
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

    /**
     * forge.read_storage_count: (items, capacity) from the storage line in [region] of [img], or null when not sure: a
     * character wider than [MAX_W] (joined or covered), no window inside the strip, a best match under [MIN] or not
     * [MARGIN] above the second character, not exactly one '/', a side without digits, or items > capacity.
     */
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
