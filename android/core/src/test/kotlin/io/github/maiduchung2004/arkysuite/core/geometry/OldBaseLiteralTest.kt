package io.github.maiduchung2004.arkysuite.core.geometry

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class OldBaseLiteralTest {

    private val old = "966x543".split('x').toSet()

    private val allowed = emptyMap<String, String>()

    private val skipDirs = setOf("build", ".gradle", "fixtures", ".idea", ".cxx")

    internal fun codeOnly(text: String): String {
        val out = StringBuilder(text.length)
        var i = 0
        fun blankTo(end: Int) {
            while (i < end && i < text.length) { out.append(if (text[i] == '\n') '\n' else ' '); i++ }
        }
        while (i < text.length) {
            val rest = text.startsWith("\"\"\"", i)
            when {
                text.startsWith("//", i) -> blankTo(text.indexOf('\n', i).let { if (it < 0) text.length else it })
                text.startsWith("/*", i) -> blankTo(text.indexOf("*/", i + 2).let { if (it < 0) text.length else it + 2 })
                rest -> blankTo(text.indexOf("\"\"\"", i + 3).let { if (it < 0) text.length else it + 3 })
                text[i] == '"' || text[i] == '\'' -> {
                    val q = text[i]
                    var j = i + 1
                    while (j < text.length && text[j] != q && text[j] != '\n') j += if (text[j] == '\\') 2 else 1
                    blankTo(j + 1)
                }
                else -> { out.append(text[i]); i++ }
            }
        }
        return out.toString()
    }

    internal fun hits(text: String): List<Pair<Int, String>> {
        val num = Regex("(?<![\\w.])(\\d+)(?:\\.0+)?[fFdDL]?(?![\\w.])")
        return codeOnly(text).lines().flatMapIndexed { i, line ->
            num.findAll(line).filter { it.groupValues[1] in old }.map { (i + 1) to it.groupValues[1] }.toList()
        }
    }

    @Test
    fun scanner() {
        assertEquals(listOf(1 to "966", 2 to "543"), hits("val W = 966\nval H = 543f // 966\nval s = \"966x543\"\n"))
        assertEquals(emptyList<Pair<Int, String>>(), hits("val x = 9660 + 1543 + 0x966\n/* 966\n 543 */\n"))
    }

    @Test
    fun noOldBaseFrameNumbers() {
        val android = listOf(File(".."), File("."), File("android")).first { File(it, "core").isDirectory && File(it, "app").isDirectory }
        val files = android.walkTopDown().onEnter { it.name !in skipDirs }.filter { it.isFile && it.extension == "kt" }.toList()
        assertTrue("only ${files.size} Kotlin files found under ${android.canonicalPath}", files.size > 30)
        val found = files.flatMap { f ->
            val rel = f.relativeTo(android).invariantSeparatorsPath
            hits(f.readText()).filter { "$rel:${it.first}" !in allowed }.map { "$rel:${it.first}: ${it.second}" }
        }
        assertTrue("old base frame 966 x 543 numbers in code (use the layout constants, or list the line in allowed " +
            "with the reason):\n" + found.joinToString("\n"), found.isEmpty())
    }
}
