plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "app.csnext.diagnostic"
    compileSdk = 34

    defaultConfig {
        applicationId = providers.gradleProperty("diagnosticApplicationId")
            .getOrElse("app.csnext.diagnostic")
        manifestPlaceholders["diagnosticLabel"] = providers.gradleProperty("diagnosticAppLabel")
            .getOrElse("CS-next Runtime Probe")
        minSdk = 24
        // Private sideload diagnostic only: needed for app-private executable
        // files on Android 10+. This is not a Play Store distribution setting.
        targetSdk = 28
        versionCode = 1
        versionName = "0.1.0-diagnostic"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    buildFeatures { compose = true }

    sourceSets["main"].assets.srcDirs(
        "../../spikes/android-runtime",
        "../../spikes/cybara",
        layout.buildDirectory.dir("generated/csengine-assets")
    )
    packaging {
        jniLibs { useLegacyPackaging = true }
        resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" }
    }
}

val packageCsEngine by tasks.registering(Zip::class) {
    archiveFileName.set("csengine.zip")
    destinationDirectory.set(layout.buildDirectory.dir("generated/csengine-assets"))
    from("../../engine") {
        into("engine")
        include("*.py")
    }
    isPreserveFileTimestamps = false
    isReproducibleFileOrder = true
}

tasks.named("preBuild") {
    dependsOn(packageCsEngine)
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.10.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.9.3")
    debugImplementation("androidx.compose.ui:ui-tooling")
}

// The diagnostic uses Android framework APIs only; no runtime libraries are required.
// Product shell adds Compose for the Workspace/Project screens.
