import java.util.Properties

// Arkysuite for Android: the app module (SPEC.md 1.1).
// AGP 9 builds Kotlin itself, so only com.android.application is applied here (no kotlin-android plugin).
plugins {
    id("com.android.application")
}

android {
    namespace = "io.github.maiduchung2004.arkysuite"
    compileSdk = 36
    buildToolsVersion = "36.1.0"      // the one the Setup agent installed

    defaultConfig {
        applicationId = "io.github.maiduchung2004.arkysuite"
        minSdk = 26
        targetSdk = 36
        versionCode = 4
        versionName = "1.8.0"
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
        // Debug installs beside the release build (own package, label "Arkysuite dev"), so a test device keeps both.
        // Not ".debug": that name is DebugShopActivity's pseudo game package (Prefs.DEBUG_GAME_PACKAGE).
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

    // English first, Vietnamese second; drop every other language that libraries bring in.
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

dependencies {
    implementation(project(":core"))
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.activity:activity-ktx:1.11.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("com.google.android.material:material:1.13.0")
}
