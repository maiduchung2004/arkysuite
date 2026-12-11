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
