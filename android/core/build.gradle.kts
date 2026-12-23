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

tasks.processResources { from(battleTemplates) }

tasks.processTestResources {
    exclude("fixtures", "fixtures/**")
    includeEmptyDirs = false
}

tasks.test {
    useJUnit()
    if (!providers.gradleProperty("bench").isPresent) filter { excludeTestsMatching("*ShopReadTimingTest") }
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
        "calibGameCommon" to fileTree("../../calib/game_common"),
        "appKotlinSources" to fileTree("../app/src") { include("**/*.kt") },
        "appColors" to fileTree("../app/src/main/res") { include("values*/colors.xml") },
        "appProguardRules" to fileTree("../app") { include("proguard-rules.pro") },
        "appStrings" to fileTree("../app/src/main/res") { include("values*/strings.xml") },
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
