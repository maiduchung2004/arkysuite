import java.nio.ByteBuffer
import java.nio.ByteOrder
import javax.imageio.ImageIO

// :core = pure Kotlin/JVM library (vision, OCR, geometry, bot). No Android imports, no runtime dependency except
// kotlin-stdlib (SPEC.md 1.1). Every test is JUnit 4 (junit:junit 4.13.2 + kotlin-test-junit, as SPEC.md asks) and
// runs on Gradle's plain JUnit 4 runner. The ShopReadTimingTest benchmark runs only with -Pbench.
plugins {
    alias(libs.plugins.kotlin.jvm)
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    testImplementation(libs.junit4)
    testImplementation(kotlin("test-junit"))
}

// Share the exact PC templates. Only the build JVM needs a PNG decoder.
val battleTemplates by tasks.registering {
    val images = fileTree("../../auto-repeat-battle/assets") { include("*.png") }
    val output = layout.buildDirectory.dir("generated/battleTemplates")
    inputs.files(images).withPathSensitivity(PathSensitivity.RELATIVE)
    outputs.dir(output)
    doLast {
        val folder = output.get().dir("battle").asFile
        folder.mkdirs()
        val names = images.files.map { it.nameWithoutExtension }.toSet()
        require(names.isNotEmpty()) { "Missing Auto Repeat Battle templates" }
        folder.listFiles()?.filter { it.extension == "img" && it.nameWithoutExtension !in names }?.forEach { it.delete() }
        for (file in images) {
            val image = ImageIO.read(file)
            val data = ByteBuffer.allocate(12 + image.width * image.height * 3).order(ByteOrder.LITTLE_ENDIAN)
            data.put("E7IM".toByteArray()).put(1).put(3)
            data.putShort(image.width.toShort()).putShort(image.height.toShort()).putShort(0)
            for (y in 0 until image.height) for (x in 0 until image.width) {
                val rgb = image.getRGB(x, y)
                data.put(rgb.toByte()).put((rgb shr 8).toByte()).put((rgb shr 16).toByte())
            }
            folder.resolve(file.nameWithoutExtension + ".img").writeBytes(data.array())
        }
    }
}

tasks.processResources { from(battleTemplates) }

tasks.test {
    useJUnit()
    // the ShopReadTimingTest benchmark is not a pass/fail test: left out of the normal run (so it is not counted as a
    // skipped test), run only with -Pbench
    if (!providers.gradleProperty("bench").isPresent) filter { excludeTestsMatching("*ShopReadTimingTest") }
    maxHeapSize = "2g"
    // The calib parity classes take minutes each; 3 test JVMs share them out (no test writes a shared file)
    maxParallelForks = 3
    // -Pquick: leave out the slow calib classes while editing; the full :core:test runs once before the report
    if (providers.gradleProperty("quick").isPresent) {
        filter {
            excludeTestsMatching("*ParityTest")
            excludeTestsMatching("*NativeBsFramesTest")
            excludeTestsMatching("*CalibPlacesTest")
        }
    }
    // Files the tests read from disk outside the test resources: the calib frames (LOCAL ONLY, git-ignored; paths
    // relative to android/core) and the Kotlin sources OldBaseLiteralTest scans. Declared as inputs so adding a calib
    // frame or editing an app file reruns the tests; a missing folder is an empty tree, so a clean clone still runs.
    val diskInputs = mapOf(
        "calibIdleForge" to fileTree("../../idle-forge/calib") { exclude("_incoming_*/**") },
        "calibIdleForgeSets" to fileTree("../../idle-forge/tests") { include("calib_sets.json") },
        "calibSecretShop" to fileTree("../../secret-shop/calib"),
        "calibRepeatBattle" to fileTree("../../auto-repeat-battle/calib"),
        "calibGameCommon" to fileTree("../../calib/game_common"),
        "appKotlinSources" to fileTree("../app/src") { include("**/*.kt") },
        "appColors" to fileTree("../app/src/main/res") { include("values*/colors.xml") },   // PaletteTest
        "appStrings" to fileTree("../app/src/main/res") { include("values*/strings.xml") }, // AppScreensTest
    )
    for ((name, tree) in diskInputs) {
        inputs.files(tree).withPropertyName(name).withPathSensitivity(PathSensitivity.RELATIVE).optional()
    }
    testLogging {
        events("failed", "skipped")
        showStandardStreams = true
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
