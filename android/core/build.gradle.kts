import java.nio.ByteBuffer
import java.nio.ByteOrder
import javax.imageio.ImageIO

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

val labyrinthTemplates by tasks.registering {
    val images = fileTree("../../auto-labyrinth/assets") { include("*.png") }
    val output = layout.buildDirectory.dir("generated/labyrinthTemplates")
    inputs.files(images).withPathSensitivity(PathSensitivity.RELATIVE)
    outputs.dir(output)
    doLast {
        val folder = output.get().dir("labyrinth").asFile
        folder.mkdirs()
        val names = images.files.map { it.nameWithoutExtension }.toSet()
        require(names.isNotEmpty()) { "Missing Auto Labyrinth templates" }
        folder.listFiles()?.filter { it.extension == "img" && it.nameWithoutExtension !in names }?.forEach { it.delete() }
        for (file in images) {
            val image = ImageIO.read(file)
            val channels = if (image.raster.numBands == 1) 1 else 3
            val data = ByteBuffer.allocate(12 + image.width * image.height * channels).order(ByteOrder.LITTLE_ENDIAN)
            data.put("E7IM".toByteArray()).put(1).put(channels.toByte())
            data.putShort(image.width.toShort()).putShort(image.height.toShort()).putShort(0)
            for (y in 0 until image.height) for (x in 0 until image.width) {
                if (channels == 1) {
                    data.put(image.raster.getSample(x, y, 0).toByte())
                } else {
                    val rgb = image.getRGB(x, y)
                    data.put(rgb.toByte()).put((rgb shr 8).toByte()).put((rgb shr 16).toByte())
                }
            }
            folder.resolve(file.nameWithoutExtension + ".img").writeBytes(data.array())
        }
    }
}

tasks.processResources {
    from(battleTemplates)
    from(labyrinthTemplates)
    from("../draft-data") {
        exclude("tests", "tests/**")
        into("draft")
    }
}

tasks.processTestResources {
    exclude("fixtures", "fixtures/**")
    includeEmptyDirs = false
}

tasks.test {
    useJUnit()
    if (!providers.gradleProperty("bench").isPresent) {
        filter {
            excludeTestsMatching("*ShopReadTimingTest")
            excludeTestsMatching("*DraftReadTimingTest")
        }
    }
    maxHeapSize = "2g"
    maxParallelForks = 3
    if (providers.gradleProperty("quick").isPresent) {
        filter {
            excludeTestsMatching("*ParityTest")
            excludeTestsMatching("*NativeBsFramesTest")
            excludeTestsMatching("*CalibPlacesTest")
        }
    }
    val diskInputs = mapOf(
        "testFixtures" to fileTree("src/test/resources/fixtures"),
        "calibIdleForge" to fileTree("../../idle-forge/calib") { exclude("_incoming_*/**") },
        "calibIdleForgeSets" to fileTree("../../idle-forge/tests") { include("calib_sets.json") },
        "calibSecretShop" to fileTree("../../secret-shop/calib"),
        "calibRepeatBattle" to fileTree("../../auto-repeat-battle/calib"),
        "calibDraftHelper" to fileTree("../../draft-helper/calib"),
        "calibAutoLabyrinth" to fileTree("../../auto-labyrinth/calib") {
            include("epic_seven_1.0.1057/**", "video_20261129/morale/**")
        },
        "calibGameCommon" to fileTree("../../calib/game_common"),
        "draftData" to fileTree("../draft-data"),
        "draftHelperFixtures" to fileTree("../../draft-helper/tests/fixtures"),
        "appKotlinSources" to fileTree("../app/src") { include("**/*.kt") },
        "appColors" to fileTree("../app/src/main/res") { include("values*/colors.xml") },
        "appBuildRules" to fileTree("../app") { include("proguard-rules.pro", "build.gradle.kts") },
        "appStrings" to fileTree("../app/src/main/res") { include("values*/strings.xml", "raw/keep.xml", "raw/*draft*") },
        "appManifest" to fileTree("../app/src/main") { include("AndroidManifest.xml") },
        "appResources" to fileTree("../app/src/main/res") { include("xml/**", "raw/attention.wav", "drawable*/ic_tool_*") },
        "draftHelperSounds" to fileTree("../../draft-helper/assets") { include("*.wav") },
        "pcAttentionSound" to fileTree("../../assets") { include("attention.wav") },
        "pcSendingQuestion" to fileTree("../../shared") { include("opt_in.py") },
        "pcRepeatBattleTexts" to fileTree("../../auto-repeat-battle") { include("i18n.py") },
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
