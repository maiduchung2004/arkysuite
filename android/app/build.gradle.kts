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
        versionCode = 1
        versionName = "0.1.0"
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        release {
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
