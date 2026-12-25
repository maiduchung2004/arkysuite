import java.util.Properties

plugins {
    id("com.android.application")
}

android {
    namespace = "io.github.maiduchung2004.arkysuite"
    compileSdk = 36
    buildToolsVersion = "36.1.0"

    defaultConfig {
        applicationId = "io.github.maiduchung2004.arkysuite"
        minSdk = 26
        targetSdk = 36
        versionCode = 6
        versionName = "1.10.0"
    }

    val signingPropsFile = (System.getenv("ARKYSUITE_SIGNING_PROPS")?.let { file(it) }
        ?: file("${System.getProperty("user.home")}/Android/arkysuite-signing.properties"))
    val releaseSigning = if (signingPropsFile.isFile) {
        val p = Properties().apply { signingPropsFile.inputStream().use(::load) }
        signingConfigs.create("release") {
            storeFile = file(p.getProperty("storeFile"))
            storePassword = p.getProperty("storePassword")
            keyAlias = p.getProperty("keyAlias")
            keyPassword = p.getProperty("keyPassword")
        }
    } else null

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".dev"
        }
        release {
            if (releaseSigning != null) signingConfig = releaseSigning
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    androidResources {
        localeFilters += listOf("en", "vi")
    }

    packaging {
        resources {
            excludes += listOf("META-INF/*.kotlin_module", "META-INF/versions/**", "DebugProbesKt.bin")
        }
    }

    lint {
        abortOnError = false
    }
}

val unreleasedToolData = listOf("/labyrinth/**", "/draft/**")

androidComponents {
    onVariants(selector().withBuildType("release")) { variant ->
        variant.packaging.resources.excludes.addAll(unreleasedToolData)
    }
}

dependencies {
    implementation(project(":core"))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.material)
}
