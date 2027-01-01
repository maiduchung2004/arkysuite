package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

object DonateCore {
    const val LEADERBOARD_URL = "${FeedbackCore.LIVE_BASE}/leaderboard"
    const val KOFI_URL = "https://ko-fi.com/arkysuite"
    const val SPONSOR_URL = "https://github.com/sponsors/maiduchung2004"
    private const val MIN_AMOUNT = 1_000
    private const val MAX_AMOUNT = 500_000_000
    val CODE_RE = Regex("^[0-9A-HJKMNP-TV-Z]{6}$")

    data class QrMatrix(val version: Int, val size: Int, val modules: BooleanArray)

    data class DonateBank(val bin: String, val name: String, val account: String, val holder: String)

    data class DonateIntent(
        val code: String,
        val transferNote: String,
        val qrPayload: String?,
        val bank: DonateBank?,
        val amountVnd: Int,
        val kofiUrl: String,
        val sponsorUrl: String,
    )

    data class IntentStatus(val status: String, val amountVnd: Int, val nickname: String)

    fun validAmount(amount: Int): Boolean = amount in MIN_AMOUNT..MAX_AMOUNT

    fun parseIntent(body: String): DonateIntent? {
        val obj = runCatching { MiniJson.parse(body) }.getOrNull() as? Map<*, *> ?: return null
        val code = obj["code"] as? String ?: return null
        if (!CODE_RE.matches(code)) return null
        val transferNote = obj["transfer_note"] as? String ?: "ARKY $code"
        val qrPayload = obj["qr_payload"] as? String
        val bankObj = obj["bank"] as? Map<*, *>
        val bank = if (bankObj != null) {
            DonateBank(
                bin = bankObj["bin"] as? String ?: "",
                name = bankObj["name"] as? String ?: "",
                account = bankObj["account"] as? String ?: "",
                holder = bankObj["holder"] as? String ?: "",
            )
        } else null
        val amt = (obj["amount_vnd"] as? Number)?.toInt() ?: 0
        return DonateIntent(
            code = code,
            transferNote = transferNote,
            qrPayload = qrPayload?.takeIf { it.isNotBlank() },
            bank = bank,
            amountVnd = amt,
            kofiUrl = obj["kofi_url"] as? String ?: "",
            sponsorUrl = obj["sponsor_url"] as? String ?: "",
        )
    }

    fun parseStatus(body: String): IntentStatus? {
        val obj = runCatching { MiniJson.parse(body) }.getOrNull() as? Map<*, *> ?: return null
        val status = obj["status"] as? String ?: return null
        val amt = (obj["amount_vnd"] as? Number)?.toInt() ?: 0
        val nick = obj["nickname"] as? String ?: ""
        return IntentStatus(status, amt, nick)
    }

    private fun esc(s: String): String = buildString {
        for (ch in s) when {
            ch == '"' -> append("\\\"")
            ch == '\\' -> append("\\\\")
            ch == '\n' -> append("\\n")
            ch == '\r' -> append("\\r")
            ch == '\t' -> append("\\t")
            ch < ' ' -> append(" ")
            else -> append(ch)
        }
    }

    fun intentBody(nickname: String, amountVnd: Int, platform: String = "android"): String =
        "{\"nickname\":\"${esc(FeedbackCore.cleanNickname(nickname))}\",\"amount_vnd\":$amountVnd,\"platform\":\"$platform\"}"

    // --- Pure Kotlin ISO 18004 QR encoder (Byte mode, ECC Level H, Versions 1..14) ---
    private class VerSpec(
        val totalData: Int,
        val ecPerBlock: Int,
        val g1b: Int,
        val g1d: Int,
        val g2b: Int,
        val g2d: Int,
        val align: IntArray,
    )

    private val QR_VERSIONS_H = arrayOf(
        null,
        VerSpec(9, 17, 1, 9, 0, 0, intArrayOf()),
        VerSpec(16, 28, 1, 16, 0, 0, intArrayOf(6, 18)),
        VerSpec(26, 22, 2, 13, 0, 0, intArrayOf(6, 22)),
        VerSpec(36, 16, 4, 9, 0, 0, intArrayOf(6, 26)),
        VerSpec(46, 22, 2, 11, 2, 12, intArrayOf(6, 30)),
        VerSpec(60, 28, 4, 15, 0, 0, intArrayOf(6, 34)),
        VerSpec(66, 26, 4, 13, 1, 14, intArrayOf(6, 22, 38)),
        VerSpec(86, 26, 4, 14, 2, 15, intArrayOf(6, 24, 42)),
        VerSpec(100, 24, 4, 12, 4, 13, intArrayOf(6, 26, 46)),
        VerSpec(122, 28, 6, 15, 2, 16, intArrayOf(6, 28, 50)),
        VerSpec(140, 24, 3, 12, 8, 13, intArrayOf(6, 30, 54)),
        VerSpec(158, 28, 7, 14, 4, 15, intArrayOf(6, 32, 58)),
        VerSpec(180, 22, 12, 11, 4, 12, intArrayOf(6, 34, 62)),
        VerSpec(197, 24, 11, 12, 5, 13, intArrayOf(6, 26, 46, 66)),
    )

    private val GF_EXP = IntArray(512)
    private val GF_LOG = IntArray(256)

    init {
        var x = 1
        for (i in 0 until 255) {
            GF_EXP[i] = x
            GF_LOG[x] = i
            x = x shl 1
            if ((x and 0x100) != 0) x = x xor 0x11d
        }
        for (i in 255 until 512) GF_EXP[i] = GF_EXP[i - 255]
    }

    private fun gfMul(a: Int, b: Int): Int = if (a != 0 && b != 0) GF_EXP[GF_LOG[a] + GF_LOG[b]] else 0

    private fun rsRem(data: ByteArray, ecLen: Int): IntArray {
        var poly = intArrayOf(1)
        for (i in 0 until ecLen) {
            val next = IntArray(poly.size + 1)
            val f = GF_EXP[i]
            for (j in poly.indices) {
                next[j] = next[j] xor poly[j]
                next[j + 1] = next[j + 1] xor gfMul(poly[j], f)
            }
            poly = next
        }
        val rem = IntArray(ecLen)
        for (b in data) {
            val f = (b.toInt() and 0xff) xor rem[0]
            System.arraycopy(rem, 1, rem, 0, ecLen - 1)
            rem[ecLen - 1] = 0
            for (j in 0 until ecLen) rem[j] = rem[j] xor gfMul(poly[j + 1], f)
        }
        return rem
    }

    private fun bch(value: Int, bits: Int, poly: Int): Int {
        var d = value shl bits
        for (i in bits + 5 downTo bits) {
            if ((d and (1 shl i)) != 0) d = d xor (poly shl (i - bits))
        }
        return (value shl bits) or d
    }

    fun encodeQrMatrix(text: String): QrMatrix {
        val raw = text.toByteArray(Charsets.UTF_8)
        var ver = 0
        for (v in 1 until QR_VERSIONS_H.size) {
            val spec = QR_VERSIONS_H[v]!!
            if (raw.size + (if (v >= 10) 3 else 2) <= spec.totalData) {
                ver = v
                break
            }
        }
        require(ver > 0) { "QR payload too long" }
        val spec = QR_VERSIONS_H[ver]!!
        val bits = ArrayList<Int>(spec.totalData * 8)
        fun push(value: Int, len: Int) {
            for (i in len - 1 downTo 0) bits.add((value shr i) and 1)
        }
        push(4, 4)
        push(raw.size, if (ver >= 10) 16 else 8)
        for (b in raw) push(b.toInt() and 0xff, 8)
        push(0, minOf(4, spec.totalData * 8 - bits.size))
        while ((bits.size and 7) != 0) bits.add(0)
        val data = ByteArray(spec.totalData)
        var idx = 0
        for (i in bits.indices step 8) {
            var v = 0
            for (b in 0 until 8) v = (v shl 1) or bits[i + b]
            data[idx++] = v.toByte()
        }
        var pad = 0xec
        while (idx < spec.totalData) {
            data[idx++] = pad.toByte()
            pad = if (pad == 0xec) 0x11 else 0xec
        }
        val blocks = ArrayList<Pair<ByteArray, IntArray>>()
        var off = 0
        repeat(spec.g1b) {
            val sl = data.copyOfRange(off, off + spec.g1d)
            blocks.add(sl to rsRem(sl, spec.ecPerBlock))
            off += spec.g1d
        }
        repeat(spec.g2b) {
            val sl = data.copyOfRange(off, off + spec.g2d)
            blocks.add(sl to rsRem(sl, spec.ecPerBlock))
            off += spec.g2d
        }
        val cw = ArrayList<Int>()
        val maxD = maxOf(spec.g1d, spec.g2d)
        for (i in 0 until maxD) for ((d, _) in blocks) if (i < d.size) cw.add(d[i].toInt() and 0xff)
        for (i in 0 until spec.ecPerBlock) for ((_, e) in blocks) cw.add(e[i])

        val size = ver * 4 + 17
        val base = IntArray(size * size) { -1 }
        fun put(r: Int, c: Int, v: Boolean) {
            if (r in 0 until size && c in 0 until size) base[r * size + c] = if (v) 1 else 0
        }
        for ((tr, tc) in arrayOf(0 to 0, 0 to (size - 7), (size - 7) to 0)) {
            for (r in -1..7) for (c in -1..7) {
                val inside = r in 0..6 && c in 0..6
                val dark = inside && (r == 0 || r == 6 || c == 0 || c == 6 || (r in 2..4 && c in 2..4))
                put(tr + r, tc + c, dark)
            }
        }
        val lastAlign = spec.align.lastOrNull()
        for (ar in spec.align) for (ac in spec.align) {
            if ((ar == 6 && ac == 6) || (ar == 6 && ac == lastAlign) || (ar == lastAlign && ac == 6)) continue
            for (r in -2..2) for (c in -2..2) put(ar + r, ac + c, maxOf(kotlin.math.abs(r), kotlin.math.abs(c)) != 1)
        }
        for (i in 8 until size - 8) {
            put(6, i, (i and 1) == 0)
            put(i, 6, (i and 1) == 0)
        }
        put(size - 8, 8, true)
        for (i in 0..8) {
            if (base[8 * size + i] == -1) base[8 * size + i] = 0
            if (base[i * size + 8] == -1) base[i * size + 8] = 0
        }
        for (i in 0..7) {
            base[8 * size + (size - 1 - i)] = 0
            if (i < 7) base[(size - 1 - i) * size + 8] = 0
        }
        if (ver >= 7) {
            val vi = bch(ver, 12, 0x1f25)
            for (i in 0 until 18) {
                val bit = ((vi shr i) and 1) == 1
                val a = size - 11 + (i % 3)
                val b = i / 3
                put(b, a, bit)
                put(a, b, bit)
            }
        }
        val dataBits = ArrayList<Int>(cw.size * 8)
        for (x in cw) for (b in 7 downTo 0) dataBits.add((x shr b) and 1)
        val pos = ArrayList<Pair<Int, Int>>()
        var up = true
        var col = size - 1
        while (col > 0) {
            if (col == 6) col--
            for (st in 0 until size) {
                val r = if (up) size - 1 - st else st
                for (dx in 0..1) {
                    val c = col - dx
                    if (base[r * size + c] == -1) pos.add(r to c)
                }
            }
            up = !up
            col -= 2
        }

        fun maskHit(m: Int, r: Int, c: Int): Boolean = when (m) {
            0 -> ((r + c) and 1) == 0
            1 -> (r and 1) == 0
            2 -> c % 3 == 0
            3 -> (r + c) % 3 == 0
            4 -> (((r shr 1) + c / 3) and 1) == 0
            5 -> ((r * c) % 2 + (r * c) % 3) == 0
            6 -> (((r * c) % 2 + (r * c) % 3) and 1) == 0
            else -> (((r + c) % 2 + (r * c) % 3) and 1) == 0
        }

        var bestScore = Int.MAX_VALUE
        var bestGrid = IntArray(0)
        for (m in 0..7) {
            val g = IntArray(size * size) { if (base[it] == 1) 1 else 0 }
            for (i in pos.indices) {
                val (r, c) = pos[i]
                val bit = if (i < dataBits.size) dataBits[i] else 0
                g[r * size + c] = if (maskHit(m, r, c)) bit xor 1 else bit
            }
            val fmt = bch(16 or (m and 7), 10, 0x537) xor 0x5412
            for (i in 0 until 15) {
                val bit = (fmt shr i) and 1
                val vr = if (i < 6) i else if (i < 8) i + 1 else size - 15 + i
                val hc = if (i < 8) size - 1 - i else if (i < 9) 15 - i else 14 - i
                g[vr * size + 8] = bit
                g[8 * size + hc] = bit
            }
            g[(size - 8) * size + 8] = 1
            var sc = 0
            for (r in 0 until size) {
                var run = 1
                for (c in 1 until size) {
                    if (g[r * size + c] == g[r * size + c - 1]) {
                        run++
                        sc += if (run == 5) 3 else if (run > 5) 1 else 0
                    } else run = 1
                }
            }
            for (c in 0 until size) {
                var run = 1
                for (r in 1 until size) {
                    if (g[r * size + c] == g[(r - 1) * size + c]) {
                        run++
                        sc += if (run == 5) 3 else if (run > 5) 1 else 0
                    } else run = 1
                }
            }
            for (r in 0 until size - 1) for (c in 0 until size - 1) {
                val v = g[r * size + c]
                if (v == g[r * size + c + 1] && v == g[(r + 1) * size + c] && v == g[(r + 1) * size + c + 1]) sc += 3
            }
            val dk = g.sum()
            sc += (kotlin.math.abs(dk * 100.0 / g.size - 50.0) / 5.0).toInt() * 10
            if (sc < bestScore) {
                bestScore = sc
                bestGrid = g
            }
        }
        return QrMatrix(ver, size, BooleanArray(bestGrid.size) { bestGrid[it] == 1 })
    }
}

class DonateClient(
    private val base: String,
    private val userAgent: String,
    private val timeoutMs: Int = 15_000,
) {
    private fun open(path: String, method: String): HttpURLConnection {
        val c = URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.instanceFollowRedirects = false
        c.useCaches = false
        c.connectTimeout = timeoutMs
        c.readTimeout = timeoutMs
        c.setRequestProperty("User-Agent", userAgent)
        return c
    }

    private fun readText(c: HttpURLConnection): String = c.inputStream.use { input ->
        val buf = ByteArray(4096)
        val out = java.io.ByteArrayOutputStream()
        while (out.size() < 32_768) {
            val n = input.read(buf)
            if (n < 0) break
            out.write(buf, 0, n)
        }
        out.toString(Charsets.UTF_8.name())
    }

    fun createIntent(nickname: String, amountVnd: Int): DonateCore.DonateIntent? {
        val c = open("/v1/donate/intent", "POST")
        c.doOutput = true
        return try {
            val bytes = DonateCore.intentBody(nickname, amountVnd).toByteArray(Charsets.UTF_8)
            c.setRequestProperty("Content-Type", "application/json")
            c.setFixedLengthStreamingMode(bytes.size)
            c.outputStream.use { it.write(bytes) }
            if (c.responseCode != 201) null else DonateCore.parseIntent(readText(c))
        } catch (_: IOException) {
            null
        } finally {
            c.disconnect()
        }
    }

    fun pollIntent(code: String): DonateCore.IntentStatus? {
        if (!DonateCore.CODE_RE.matches(code)) return null
        val c = open("/v1/donate/intent/$code", "GET")
        return try {
            if (c.responseCode != 200) null else DonateCore.parseStatus(readText(c))
        } catch (_: IOException) {
            null
        } finally {
            c.disconnect()
        }
    }
}
