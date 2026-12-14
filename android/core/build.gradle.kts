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
    providers.gradleProperty("bench").orNull?.let { systemProperty("arkysuite.bench", it) }
    maxHeapSize = "2g"
    testLogging {
        events("failed", "skipped")
        showStandardStreams = true
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
