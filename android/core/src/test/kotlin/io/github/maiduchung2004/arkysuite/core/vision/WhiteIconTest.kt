package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.battle.BattleAssets
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthAssets
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.ints
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Test
import kotlin.math.max
import kotlin.math.min

class WhiteIconTest {
    private val doc = MiniJson.parse(
        WhiteIconTest::class.java.getResourceAsStream("/parity/white_icon.json")!!.readBytes().toString(Charsets.UTF_8),
    ).obj()
    private val width = doc["w"].int()
    private val height = doc["h"].int()
    private val templates = mapOf(
        "auto-repeat-battle" to BattleAssets.shared["battle_auto_off"],
        "auto-labyrinth" to LabyrinthAssets.shared["battle_auto_off"],
    )

    private fun level(scenery: String, x: Int, y: Int): Int = when (scenery) {
        "dark" -> 20
        "grey" -> 110
        "bright" -> 180
        "white" -> 235
        "steps" -> 40 + (x + y) / 16 * 20
        "stripes" -> if ((x + 2 * y) / 9 % 2 == 0) 60 else 200
        "noise" -> speckle(x, y) % 160
        "bright_noise" -> speckle(x, y) % 90 + 120
        else -> error(scenery)
    }

    private fun speckle(x: Int, y: Int) = x * 7919 + y * 104729 + x * y % 251 * 31

    private fun compose(template: Img, case: Map<String, Any?>): Img {
        val left = case["x"].int()
        val top = case["y"].int()
        val percent = case["percent"].int()
        val data = ByteArray(width * height * 3)
        for (y in 0 until height) for (x in 0 until width) for (c in 0 until 3) {
            val behind = min(255, level(case["scenery"] as String, x, y) + 10 * c)
            val onIcon = x - left in 0 until template.width && y - top in 0 until template.height
            val icon = if (onIcon) halfStep(template, x - left, y - top, c, case) * percent / 100 else 0
            data[(y * width + x) * 3 + c] = max(behind, icon).toByte()
        }
        return Img(width, height, 3, data)
    }

    private fun halfStep(template: Img, x: Int, y: Int, c: Int, case: Map<String, Any?>): Int {
        val columns = (x..x + case["right"].int()).map { min(it, template.width - 1) }
        val rows = (y..y + case["down"].int()).map { min(it, template.height - 1) }
        val count = columns.size * rows.size
        return (rows.sumOf { row -> columns.sumOf { template.get(it, row, c) } } + count / 2) / count
    }

    @Test
    fun strokesScoreLikeOnThePc() {
        assertEquals(templates.keys, doc["tools"].obj().keys)
        for ((tool, cases) in doc["tools"].obj()) {
            val template = templates.getValue(tool)
            val icon = WhiteIcon(template)
            for (case in cases.arr().map { it.obj() }) {
                val name = "$tool ${case - "md5" - "answer"}"
                val img = compose(template, case)
                assertEquals("$name painted otherwise", case["md5"], img.md5())
                val (x0, y0, x1, y1) = case["region"].ints().toList()
                val look = icon.find(img, Rect(x0, y0, x1, y1))
                val want = case["answer"]?.arr()?.map { it.num() }
                assertEquals("$name score", want?.get(0) ?: 0.0, look.score, 1e-5)
                assertEquals("$name white", want?.get(1) ?: 0.0, look.white, 1e-6)
                if (want != null) assertEquals("$name place", Pair(want[2].toInt(), want[3].toInt()), look.center)
            }
        }
    }
}
