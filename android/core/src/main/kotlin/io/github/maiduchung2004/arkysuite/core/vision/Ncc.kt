package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import java.util.WeakHashMap
import java.util.concurrent.Callable
import java.util.concurrent.ExecutorService
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, TM_CCOEFF_NORMED), written from the OpenCV formula (SPEC.md 1.5):
 *   num = sum_c sum T'_c * I_c,  tn2 = sum_c sum T'_c^2,  wv = sum_c (sumI2_c - sumI_c^2 / N)
 *   t = sqrt(max(wv, 0)) * sqrt(tn2);  r = num / t if |num| < t, sign(num) if |num| < 1.125 t, else 0.
 * Multi-channel images are summed over channels. A constant template gives 1 everywhere (OpenCV's guard).
 *
 * Speed: when [exact] is false, [best] and [findAll] on uint8 images run a 2x pyramid: exact NCC on 2x2-averaged
 * copies picks candidates, which are re-scored with exact full-resolution NCC in a small neighbourhood. Scores at the
 * reported positions are always the exact values. [matchMap] is always exact.
 */
object Ncc {
    /** Tests flip this to true to compare the pyramid with the exact search. */
    @Volatile
    var exact: Boolean = false

    /** Split big exact searches across threads (plain java.util.concurrent pool). */
    @Volatile
    var parallel: Boolean = true

    /** Pyramid: candidates for findAll have a coarse score >= thr - COARSE_MARGIN. */
    const val COARSE_MARGIN = 0.20
    /** Pyramid: max number of coarse local maxima re-scored for best() (highest first). */
    const val BEST_CANDIDATES = 16
    /** Pyramid (findAll): full-res neighbourhood around 2*coarse position: 2c-R .. 2c+R+1 on both axes. */
    const val REFINE_RADIUS = 2
    /** Pyramid (best): stop refining candidates whose coarse score is this far below the best exact score so far. */
    const val EARLY_STOP = 0.30
    /** Pyramid (best): max hill-climb steps from each candidate. */
    const val CLIMB_STEPS = 6

    // ------------------------------------------------------------------------------------------------ public API

    fun matchMap(img: Img, tmpl: Img, region: Rect): FloatMap {
        val reg = U8Region.of(img, region) ?: return FloatMap(0, 0, FloatArray(0))
        val t = prepared(tmpl)
        if (t.w > reg.w || t.h > reg.h) return FloatMap(0, 0, FloatArray(0))
        return fullMap(reg, t)
    }

    fun matchMap(img: FImg, tmpl: FImg, region: Rect): FloatMap {
        val sub = img.crop(region.x0, region.y0, region.x1, region.y1)
        if (tmpl.width > sub.width || tmpl.height > sub.height || tmpl.width == 0 || tmpl.height == 0) {
            return FloatMap(0, 0, FloatArray(0))
        }
        return floatMap(sub, tmpl)
    }

    /** e7bot.Vision.best: first maximum in row-major order, position + region offset. */
    fun best(img: Img, tmpl: Img, region: Rect): Match {
        val x0 = region.x0.coerceIn(0, img.width)
        val x1 = region.x1.coerceIn(x0, img.width)
        val y0 = region.y0.coerceIn(0, img.height)
        val y1 = region.y1.coerceIn(y0, img.height)
        val rw = x1 - x0
        val rh = y1 - y0
        if (rw <= 0 || rh <= 0) return Match(0.0, x0, y0)
        val t = prepared(tmpl)
        if (t.w > rw || t.h > rh) return Match(0.0, x0, y0)
        if (!exact && pyramidWorthIt(rw, rh, t)) {
            return pyramidBestRaw(img, x0, y0, rw, rh, t)
        }
        val reg = U8Region.of(img, region) ?: return Match(0.0, x0, y0)
        val m = fullMap(reg, t)
        val (s, x, y) = argmax(m)
        return Match(s.toDouble(), x + x0, y + y0)
    }

    /**
     * max over [tmpls] of best(img, it, region).score, building the region's integral images once instead of once
     * per template. Same values as calling [best] for each; throws on an empty list like maxOf.
     */
    fun bestScore(img: Img, tmpls: List<Img>, region: Rect): Double {
        if (tmpls.isEmpty()) throw NoSuchElementException("no templates")
        val reg = U8Region.of(img, region) ?: return 0.0
        return tmpls.maxOf { bestIn(reg, prepared(it), 0, 0).score }
    }

    private fun bestIn(reg: U8Region, t: PT, ox: Int, oy: Int): Match {
        if (t.w > reg.w || t.h > reg.h) return Match(0.0, ox, oy)
        if (exact || !pyramidWorthIt(reg.w, reg.h, t)) {
            val m = fullMap(reg, t)
            val (s, x, y) = argmax(m)
            return Match(s.toDouble(), x + ox, y + oy)
        }
        return pyramidBest(reg, t, ox, oy)
    }

    fun best(img: FImg, tmpl: FImg, region: Rect): Match {
        val ox = region.x0.coerceIn(0, img.width)
        val oy = region.y0.coerceIn(0, img.height)
        val m = matchMap(img, tmpl, region)
        if (m.data.isEmpty()) return Match(0.0, ox, oy)
        val (s, x, y) = argmax(m)
        return Match(s.toDouble(), x + ox, y + oy)
    }

    /** e7bot.Vision.find_all: repeated max + suppression of +-template/2 around each hit. */
    fun findAll(img: Img, tmpl: Img, region: Rect, thr: Double, limit: Int = 6): List<Match> {
        val x0 = region.x0.coerceIn(0, img.width)
        val x1 = region.x1.coerceIn(x0, img.width)
        val y0 = region.y0.coerceIn(0, img.height)
        val y1 = region.y1.coerceIn(y0, img.height)
        val rw = x1 - x0
        val rh = y1 - y0
        if (rw <= 0 || rh <= 0) return emptyList()
        val t = prepared(tmpl)
        if (t.w > rw || t.h > rh) return emptyList()
        val map = if (!exact && pyramidWorthIt(rw, rh, t)) {
            pyramidMapRaw(img, x0, y0, rw, rh, t, thr)
        } else {
            val reg = U8Region.of(img, region) ?: return emptyList()
            fullMap(reg, t)
        }
        return suppressLoop(map, t.w, t.h, thr, limit, x0, y0)
    }

    // ------------------------------------------------------------------------------------------------ uint8 core

    /** A template ready for the integer kernel. */
    internal class PT(val w: Int, val h: Int, val cn: Int, val v: IntArray) {
        val n = w * h
        val mean = DoubleArray(cn)
        val norm: Double            // sqrt(tn2)
        val flat: Boolean
        init {
            val s = LongArray(cn)
            val s2 = LongArray(cn)
            for (i in v.indices) {
                val c = i % cn
                val x = v[i].toLong()
                s[c] += x
                s2[c] += x * x
            }
            var tn2 = 0.0
            for (c in 0 until cn) {
                mean[c] = s[c].toDouble() / n
                tn2 += s2[c].toDouble() - s[c].toDouble() * s[c].toDouble() / n
            }
            norm = sqrt(max(tn2, 0.0))
            flat = norm < 2.220446049250313e-16
        }
        val coarse: PT? by lazy {
            val cw = w / 2
            val ch = h / 2
            if (cw < 3 || ch < 3) null else PT(cw, ch, cn, down2(v, w, h, cn))
        }
    }

    /** An image region as ints with per-channel integral images of the values and their squares. */
    internal class U8Region(val w: Int, val h: Int, val cn: Int, val v: IntArray) {
        val sum = LongArray((w + 1) * (h + 1) * cn)
        val sq = LongArray((w + 1) * (h + 1) * cn)
        init {
            val stride = (w + 1) * cn
            val rowS = LongArray(cn)
            val rowQ = LongArray(cn)
            for (y in 0 until h) {
                java.util.Arrays.fill(rowS, 0L)
                java.util.Arrays.fill(rowQ, 0L)
                for (x in 0 until w) {
                    for (c in 0 until cn) {
                        val p = v[(y * w + x) * cn + c].toLong()
                        rowS[c] += p
                        rowQ[c] += p * p
                        val o = (y + 1) * stride + (x + 1) * cn + c
                        sum[o] = sum[o - stride] + rowS[c]
                        sq[o] = sq[o - stride] + rowQ[c]
                    }
                }
            }
        }
        val coarse: U8Region by lazy { U8Region(w / 2, h / 2, cn, down2(v, w, h, cn)) }

        /** One IntArray per channel (unit stride along x, so the map kernel's inner loop vectorizes). */
        val planes: Array<IntArray> by lazy {
            Array(cn) { c -> IntArray(w * h) { p -> v[p * cn + c] } }
        }

        companion object {
            fun of(img: Img, r: Rect): U8Region? {
                val x0 = r.x0.coerceIn(0, img.width)
                val x1 = r.x1.coerceIn(x0, img.width)
                val y0 = r.y0.coerceIn(0, img.height)
                val y1 = r.y1.coerceIn(y0, img.height)
                val w = x1 - x0
                val h = y1 - y0
                if (w <= 0 || h <= 0) return null
                val cn = img.channels
                val v = IntArray(w * h * cn)
                val d = img.data
                var o = 0
                for (y in y0 until y1) {
                    var i = (y * img.width + x0) * cn
                    for (k in 0 until w * cn) {
                        v[o++] = d[i++].toInt() and 0xFF
                    }
                }
                return U8Region(w, h, cn, v)
            }
        }
    }

    private val templateCache = WeakHashMap<Img, PT>()

    internal fun prepared(tmpl: Img): PT = synchronized(templateCache) {
        templateCache.getOrPut(tmpl) {
            val v = IntArray(tmpl.data.size)
            for (i in v.indices) v[i] = tmpl.data[i].toInt() and 0xFF
            PT(tmpl.width, tmpl.height, tmpl.channels, v)
        }
    }

    /** Exact score at result position (x, y) of region [r]. */
    internal fun scoreAt(r: U8Region, t: PT, x: Int, y: Int): Float {
        require(r.cn == t.cn) { "channel mismatch ${r.cn} vs ${t.cn}" }
        val cn = r.cn
        val rowLen = t.w * cn
        val rv = r.v
        val tv = t.v
        var dot = 0L
        for (ty in 0 until t.h) {
            var io = ((y + ty) * r.w + x) * cn
            var to = ty * rowLen
            var s = 0
            for (k in 0 until rowLen) {
                s += rv[io] * tv[to]
                io++
                to++
            }
            dot += s
        }
        return finish(r, t, x, y, dot)
    }

    private fun finish(r: U8Region, t: PT, x: Int, y: Int, dot: Long): Float {
        if (t.flat) return 1f
        val cn = r.cn
        val stride = (r.w + 1) * cn
        val a = y * stride + x * cn
        val b = y * stride + (x + t.w) * cn
        val c = (y + t.h) * stride + x * cn
        val d = (y + t.h) * stride + (x + t.w) * cn
        var num = dot.toDouble()
        var wv = 0.0
        val n = t.n.toDouble()
        for (k in 0 until cn) {
            val si = (r.sum[d + k] - r.sum[b + k] - r.sum[c + k] + r.sum[a + k]).toDouble()
            val si2 = (r.sq[d + k] - r.sq[b + k] - r.sq[c + k] + r.sq[a + k]).toDouble()
            num -= t.mean[k] * si
            wv += si2 - si * si / n
        }
        return coeff(num, wv, t.norm)
    }

    private fun coeff(num: Double, wv: Double, tnorm: Double): Float {
        val tt = sqrt(max(wv, 0.0)) * tnorm
        val an = abs(num)
        return when {
            an < tt -> (num / tt).toFloat()
            an < tt * 1.125 -> if (num > 0) 1f else -1f
            else -> 0f
        }
    }

    private fun fullMap(r: U8Region, t: PT): FloatMap {
        val ow = r.w - t.w + 1
        val oh = r.h - t.h + 1
        val out = FloatArray(ow * oh)
        val work = ow.toLong() * oh * t.n * t.cn
        val threads = if (parallel && work > 4_000_000L && oh > 1) min(nThreads, oh) else 1
        if (threads <= 1) {
            rows(r, t, out, ow, 0, oh)
        } else {
            val step = (oh + threads - 1) / threads
            val tasks = (0 until threads).map { i ->
                Callable { rows(r, t, out, ow, i * step, min(oh, (i + 1) * step)) }
            }
            pool.invokeAll(tasks).forEach { it.get() }
        }
        return FloatMap(ow, oh, out)
    }

    /**
     * Result rows y0 until y1. Inner loop = acc[x] += t * plane[base + x] over a whole result row (unit stride, no
     * reduction), which the JIT vectorizes. Int is exact here: sum T*I <= 255^2 * N * cn < 2^31 for every template
     * we ship (popup_buy: 1.38e9); bigger templates take the per-position Long path.
     */
    private fun rows(r: U8Region, t: PT, out: FloatArray, ow: Int, y0: Int, y1: Int) {
        if (255L * 255L * t.n * t.cn >= Int.MAX_VALUE) {
            for (y in y0 until y1) for (x in 0 until ow) out[y * ow + x] = scoreAt(r, t, x, y)
            return
        }
        val planes = r.planes
        val acc = IntArray(ow)
        val rw = r.w
        val cn = t.cn
        val tw = t.w
        val tv = t.v
        for (y in y0 until y1) {
            java.util.Arrays.fill(acc, 0)
            for (c in 0 until cn) {
                val plane = planes[c]
                for (ty in 0 until t.h) {
                    val rowBase = (y + ty) * rw
                    val tBase = ty * tw * cn + c
                    for (tx in 0 until tw) {
                        val tval = tv[tBase + tx * cn]
                        if (tval == 0) continue
                        val base = rowBase + tx
                        for (x in 0 until ow) acc[x] += tval * plane[base + x]
                    }
                }
            }
            for (x in 0 until ow) out[y * ow + x] = finish(r, t, x, y, acc[x].toLong())
        }
    }

    /** Exact score directly from raw [Img.data] without allocating a full-res [U8Region]. */
    private fun scoreAtRaw(img: Img, ox: Int, oy: Int, t: PT, x: Int, y: Int): Float {
        val cn = img.channels
        require(cn == t.cn) { "channel mismatch $cn vs ${t.cn}" }
        if (t.flat) return 1f
        val d = img.data
        val iw = img.width
        val tw = t.w
        val th = t.h
        val tv = t.v
        val ax = ox + x
        val ay = oy + y
        var dot = 0L
        var wv = 0.0
        var num = 0.0
        val n = t.n.toDouble()
        if (cn == 3) {
            var s0 = 0L; var s1 = 0L; var s2 = 0L
            var q0 = 0L; var q1 = 0L; var q2 = 0L
            for (ty in 0 until th) {
                var io = ((ay + ty) * iw + ax) * 3
                var to = ty * tw * 3
                for (tx in 0 until tw) {
                    val p0 = d[io].toInt() and 0xFF
                    val p1 = d[io + 1].toInt() and 0xFF
                    val p2 = d[io + 2].toInt() and 0xFF
                    dot += (p0 * tv[to] + p1 * tv[to + 1] + p2 * tv[to + 2]).toLong()
                    s0 += p0; s1 += p1; s2 += p2
                    q0 += p0 * p0; q1 += p1 * p1; q2 += p2 * p2
                    io += 3
                    to += 3
                }
            }
            num = dot.toDouble() - t.mean[0] * s0 - t.mean[1] * s1 - t.mean[2] * s2
            wv = (q0 - s0.toDouble() * s0 / n) + (q1 - s1.toDouble() * s1 / n) + (q2 - s2.toDouble() * s2 / n)
        } else if (cn == 1) {
            var s0 = 0L
            var q0 = 0L
            for (ty in 0 until th) {
                var io = (ay + ty) * iw + ax
                var to = ty * tw
                for (tx in 0 until tw) {
                    val p = d[io++].toInt() and 0xFF
                    dot += (p * tv[to++]).toLong()
                    s0 += p
                    q0 += p * p
                }
            }
            num = dot.toDouble() - t.mean[0] * s0
            wv = q0 - s0.toDouble() * s0 / n
        } else {
            val s = LongArray(cn)
            val q = LongArray(cn)
            val rowLen = tw * cn
            for (ty in 0 until th) {
                var io = ((ay + ty) * iw + ax) * cn
                var to = ty * rowLen
                for (k in 0 until rowLen) {
                    val c = k % cn
                    val p = d[io++].toInt() and 0xFF
                    dot += (p * tv[to++]).toLong()
                    s[c] += p.toLong()
                    q[c] += (p * p).toLong()
                }
            }
            num = dot.toDouble()
            for (c in 0 until cn) {
                val si = s[c].toDouble()
                val si2 = q[c].toDouble()
                num -= t.mean[c] * si
                wv += si2 - si * si / n
            }
        }
        return coeff(num, wv, t.norm)
    }

    /** 2x2 average directly from [Img.data] into a coarse [U8Region] (half width/height). */
    private fun down2Raw(img: Img, ox: Int, oy: Int, rw: Int, rh: Int): U8Region {
        val cn = img.channels
        val iw = img.width
        val d = img.data
        val cw = rw / 2
        val ch = rh / 2
        val out = IntArray(cw * ch * cn)
        if (cn == 3) {
            var o = 0
            for (y in 0 until ch) {
                var ia = ((oy + 2 * y) * iw + ox) * 3
                var ib = ((oy + 2 * y + 1) * iw + ox) * 3
                for (x in 0 until cw) {
                    out[o++] = ((d[ia].toInt() and 0xFF) + (d[ia + 3].toInt() and 0xFF) +
                        (d[ib].toInt() and 0xFF) + (d[ib + 3].toInt() and 0xFF) + 2) shr 2
                    out[o++] = ((d[ia + 1].toInt() and 0xFF) + (d[ia + 4].toInt() and 0xFF) +
                        (d[ib + 1].toInt() and 0xFF) + (d[ib + 4].toInt() and 0xFF) + 2) shr 2
                    out[o++] = ((d[ia + 2].toInt() and 0xFF) + (d[ia + 5].toInt() and 0xFF) +
                        (d[ib + 2].toInt() and 0xFF) + (d[ib + 5].toInt() and 0xFF) + 2) shr 2
                    ia += 6
                    ib += 6
                }
            }
        } else {
            for (y in 0 until ch) for (x in 0 until cw) for (c in 0 until cn) {
                val a = ((oy + 2 * y) * iw + ox + 2 * x) * cn + c
                val b = ((oy + 2 * y + 1) * iw + ox + 2 * x) * cn + c
                out[(y * cw + x) * cn + c] = ((d[a].toInt() and 0xFF) + (d[a + cn].toInt() and 0xFF) +
                    (d[b].toInt() and 0xFF) + (d[b + cn].toInt() and 0xFF) + 2) shr 2
            }
        }
        return U8Region(cw, ch, cn, out)
    }

    private fun pyramidWorthIt(rw: Int, rh: Int, t: PT): Boolean {
        val c = t.coarse ?: return false
        if (rw / 2 < c.w || rh / 2 < c.h) return false
        val positions = (rw - t.w + 1).toLong() * (rh - t.h + 1)
        return positions * t.n * t.cn > 400_000L
    }

    private fun interface ScoreFn {
        fun score(x: Int, y: Int): Float
    }

    private fun pyramidBest(r: U8Region, t: PT, ox: Int, oy: Int): Match =
        pyramidBestFromCoarse(r.coarse, r.w - t.w + 1, r.h - t.h + 1, t, ox, oy, ScoreFn { x, y -> scoreAt(r, t, x, y) })

    private fun pyramidBestRaw(img: Img, ox: Int, oy: Int, rw: Int, rh: Int, t: PT): Match =
        pyramidBestFromCoarse(down2Raw(img, ox, oy, rw, rh), rw - t.w + 1, rh - t.h + 1, t, ox, oy, ScoreFn { x, y ->
            scoreAtRaw(img, ox, oy, t, x, y)
        })

    private fun pyramidBestFromCoarse(
        coarse: U8Region, ow: Int, oh: Int, t: PT, ox: Int, oy: Int, scoreFn: ScoreFn
    ): Match {
        val cm = fullMap(coarse, t.coarse!!)
        val cands = ArrayList<Int>()
        for (y in 0 until cm.height) for (x in 0 until cm.width) {
            val v = cm.data[y * cm.width + x]
            var isMax = true
            loop@ for (yy in max(0, y - 1)..min(cm.height - 1, y + 1)) for (xx in max(0, x - 1)..min(cm.width - 1, x + 1)) {
                if (cm.data[yy * cm.width + xx] > v) { isMax = false; break@loop }
            }
            if (isMax) cands.add(y * cm.width + x)
        }
        cands.sortWith(compareByDescending<Int> { cm.data[it] }.thenBy { it })
        // Small open-addressing cache (~16 KB) instead of full ow*oh FloatArray+BooleanArray (saves 500-750 KB/call)
        val cap = 2048
        val mask = cap - 1
        val keys = IntArray(cap) { -1 }
        val vals = FloatArray(cap)
        var cached = 0
        fun at(x: Int, y: Int): Float {
            val key = y * ow + x
            var slot = (key * -1640531527) and mask
            while (true) {
                val k = keys[slot]
                if (k == key) return vals[slot]
                if (k == -1) {
                    val s = scoreFn.score(x, y)
                    if (cached < 1536) {
                        keys[slot] = key
                        vals[slot] = s
                        cached++
                    }
                    return s
                }
                slot = (slot + 1) and mask
            }
        }
        var bs = Float.NEGATIVE_INFINITY
        var bi = Int.MAX_VALUE
        fun offer(x: Int, y: Int) {
            val s = at(x, y)
            val i = y * ow + x
            if (s > bs || (s == bs && i < bi)) { bs = s; bi = i }
        }
        var used = 0
        for (ci in cands) {
            if (used >= BEST_CANDIDATES) break
            val cs = cm.data[ci]
            if (bi != Int.MAX_VALUE && cs < bs - EARLY_STOP) break
            used++
            val cx = ci % cm.width
            val cy = ci / cm.width
            // the 2x2 block under the coarse position, then hill-climb over the 8 neighbours to a local maximum
            var hx = -1
            var hy = -1
            var hs = Float.NEGATIVE_INFINITY
            for (y in min(oh - 1, 2 * cy)..min(oh - 1, 2 * cy + 1)) for (x in min(ow - 1, 2 * cx)..min(ow - 1, 2 * cx + 1)) {
                offer(x, y)
                val s = at(x, y)
                if (s > hs) { hs = s; hx = x; hy = y }
            }
            if (hx < 0) continue
            var steps = 0
            while (steps++ < CLIMB_STEPS) {
                var nx = hx
                var ny = hy
                for (y in max(0, hy - 1)..min(oh - 1, hy + 1)) for (x in max(0, hx - 1)..min(ow - 1, hx + 1)) {
                    offer(x, y)
                    val s = at(x, y)
                    if (s > hs) { hs = s; nx = x; ny = y }
                }
                if (nx == hx && ny == hy) break
                hx = nx
                hy = ny
            }
        }
        if (bi == Int.MAX_VALUE) return Match(0.0, ox, oy)
        return Match(bs.toDouble(), bi % ow + ox, bi / ow + oy)
    }

    private fun pyramidMapRaw(img: Img, ox: Int, oy: Int, rw: Int, rh: Int, t: PT, thr: Double): FloatMap {
        val cm = fullMap(down2Raw(img, ox, oy, rw, rh), t.coarse!!)
        val ow = rw - t.w + 1
        val oh = rh - t.h + 1
        val out = FloatArray(ow * oh) { -1f }
        val seen = BooleanArray(ow * oh)
        val lim = thr - COARSE_MARGIN
        for (cy in 0 until cm.height) for (cx in 0 until cm.width) {
            if (cm.data[cy * cm.width + cx] < lim) continue
            for (y in max(0, 2 * cy - REFINE_RADIUS)..min(oh - 1, 2 * cy + REFINE_RADIUS + 1)) {
                for (x in max(0, 2 * cx - REFINE_RADIUS)..min(ow - 1, 2 * cx + REFINE_RADIUS + 1)) {
                    val i = y * ow + x
                    if (seen[i]) continue
                    seen[i] = true
                    out[i] = scoreAtRaw(img, ox, oy, t, x, y)
                }
            }
        }
        return FloatMap(ow, oh, out)
    }

    // ------------------------------------------------------------------------------------------------ float core

    /** A float image with its integral images, reusable across templates (the glyph reader runs 46 on one strip). */
    class FloatPrep(val img: FImg) {
        internal val w = img.width
        internal val h = img.height
        internal val stride = w + 1
        internal val s = DoubleArray(stride * (h + 1))
        internal val q = DoubleArray(stride * (h + 1))
        internal val dv = DoubleArray(img.data.size) { img.data[it].toDouble() }
        init {
            for (y in 0 until h) {
                var rs = 0.0
                var rq = 0.0
                for (x in 0 until w) {
                    val p = dv[y * w + x]
                    rs += p
                    rq += p * p
                    s[(y + 1) * stride + x + 1] = s[y * stride + x + 1] + rs
                    q[(y + 1) * stride + x + 1] = q[y * stride + x + 1] + rq
                }
            }
        }
    }

    /** cv2.matchTemplate(img, tmpl, TM_CCOEFF_NORMED) on a whole prepared float image. */
    fun matchMap(p: FloatPrep, tmpl: FImg): FloatMap {
        if (tmpl.width > p.w || tmpl.height > p.h || tmpl.width == 0 || tmpl.height == 0) return FloatMap(0, 0, FloatArray(0))
        return floatMap(p, tmpl)
    }

    private fun floatMap(img: FImg, tmpl: FImg): FloatMap = floatMap(FloatPrep(img), tmpl)

    private class PFT(val tw: Int, val th: Int, val tc: DoubleArray, val tnorm: Double, val flat: Boolean)

    private val floatTemplateCache = WeakHashMap<FImg, PFT>()

    private fun preparedFloat(tmpl: FImg): PFT = synchronized(floatTemplateCache) {
        floatTemplateCache.getOrPut(tmpl) {
            val n = tmpl.width * tmpl.height
            val tv = tmpl.data
            var ts = 0.0
            for (v in tv) ts += v
            val tmean = ts / n
            val tc = DoubleArray(n) { tv[it] - tmean }
            var tn2 = 0.0
            for (v in tc) tn2 += v * v
            val tnorm = sqrt(tn2)
            PFT(tmpl.width, tmpl.height, tc, tnorm, tnorm < 2.220446049250313e-16)
        }
    }

    private fun floatMap(p: FloatPrep, tmpl: FImg): FloatMap {
        val w = p.w
        val pt = preparedFloat(tmpl)
        val tw = pt.tw
        val th = pt.th
        val n = tw * th
        val ow = w - tw + 1
        val oh = p.h - th + 1
        val out = FloatArray(ow * oh)
        if (pt.flat) {
            out.fill(1f)
            return FloatMap(ow, oh, out)
        }
        val tc = pt.tc
        val tnorm = pt.tnorm
        val stride = p.stride
        val s = p.s
        val q = p.q
        val dv = p.dv
        val acc = DoubleArray(ow)
        for (y in 0 until oh) {
            java.util.Arrays.fill(acc, 0.0)
            for (ty in 0 until th) {
                val rowBase = (y + ty) * w
                for (tx in 0 until tw) {
                    val tval = tc[ty * tw + tx]
                    val base = rowBase + tx
                    for (x in 0 until ow) acc[x] += tval * dv[base + x]
                }
            }
            for (x in 0 until ow) {
                val a = y * stride + x
                val b = y * stride + x + tw
                val c = (y + th) * stride + x
                val d = (y + th) * stride + x + tw
                val si = s[d] - s[b] - s[c] + s[a]
                val si2 = q[d] - q[b] - q[c] + q[a]
                out[y * ow + x] = coeff(acc[x], si2 - si * si / n, tnorm)
            }
        }
        return FloatMap(ow, oh, out)
    }

    // ------------------------------------------------------------------------------------------------ helpers

    /** First maximum in row-major order (cv2.minMaxLoc). */
    internal fun argmax(m: FloatMap): Triple<Float, Int, Int> {
        var bs = Float.NEGATIVE_INFINITY
        var bi = 0
        val d = m.data
        for (i in d.indices) if (d[i] > bs) { bs = d[i]; bi = i }
        return Triple(bs, bi % m.width, bi / m.width)
    }

    private fun suppressLoop(map: FloatMap, tw: Int, th: Int, thr: Double, limit: Int, ox: Int, oy: Int): List<Match> {
        val d = map.data
        val w = map.width
        val h = map.height
        val hits = ArrayList<Match>()
        while (hits.size < limit) {
            var bs = Float.NEGATIVE_INFINITY
            var bi = 0
            for (i in d.indices) if (d[i] > bs) { bs = d[i]; bi = i }
            if (bs.toDouble() < thr) break
            val lx = bi % w
            val ly = bi / w
            hits.add(Match(bs.toDouble(), lx + ox, ly + oy))
            for (y in max(0, ly - th / 2)..min(h - 1, ly + th / 2)) {
                for (x in max(0, lx - tw / 2)..min(w - 1, lx + tw / 2)) d[y * w + x] = -1f
            }
        }
        return hits
    }

    /** 2x2 average with round-half-up; odd last row / column dropped. */
    private fun down2(v: IntArray, w: Int, h: Int, cn: Int): IntArray {
        val cw = w / 2
        val ch = h / 2
        val out = IntArray(cw * ch * cn)
        for (y in 0 until ch) for (x in 0 until cw) for (c in 0 until cn) {
            val a = ((2 * y) * w + 2 * x) * cn + c
            val b = ((2 * y + 1) * w + 2 * x) * cn + c
            out[(y * cw + x) * cn + c] = (v[a] + v[a + cn] + v[b] + v[b + cn] + 2) shr 2
        }
        return out
    }

    private val nThreads = min(4, max(1, Runtime.getRuntime().availableProcessors()))

    private val pool: ExecutorService by lazy {
        ThreadPoolExecutor(nThreads, nThreads, 30L, TimeUnit.SECONDS, LinkedBlockingQueue()) { r ->
            Thread(r, "arkysuite-ncc").apply { isDaemon = true }
        }.apply { allowCoreThreadTimeOut(true) }
    }
}
