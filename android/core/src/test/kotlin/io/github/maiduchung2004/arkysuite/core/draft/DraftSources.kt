package io.github.maiduchung2004.arkysuite.core.draft

import java.io.File

object DraftSources {
    val core: List<File> = files("src/main/kotlin/io/github/maiduchung2004/arkysuite/core/draft") { true }
    val app: List<File> = files("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite") { it.name.startsWith("Draft") }

    private fun files(folder: String, wanted: (File) -> Boolean): List<File> {
        val sources = File(folder)
        check(sources.isDirectory) { "no folder ${sources.absolutePath}" }
        return sources.walkTopDown().filter { it.extension == "kt" && wanted(it) }.toList()
    }

    fun naming(files: List<File>, words: List<String>): List<String> {
        val whole = Regex(words.joinToString("|", "\\b(", ")\\b"))
        return files.flatMap { file ->
            file.readLines().withIndex().mapNotNull { (at, line) -> whole.find(line)?.let { "${file.name}:${at + 1}: ${it.value}" } }
        }
    }
}
