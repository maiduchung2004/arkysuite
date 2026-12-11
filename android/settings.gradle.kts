// Arkysuite for Android (SPEC.md 1.1). No network use in the app; Gradle itself downloads build tools.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "arkysuite-android"
include(":core", ":app")
