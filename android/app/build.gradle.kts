plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val releaseStoreFile = providers.environmentVariable("CSNEXT_RELEASE_STORE_FILE").orNull
val productBuild = providers.gradleProperty("productBuild").getOrElse("false").toBoolean()
val productVersionCode = providers.gradleProperty("productVersionCode").getOrElse("2").toInt()
val productDebugSigning = providers.gradleProperty("productDebugSigning").getOrElse("false").toBoolean()
val productDebugStoreFile = providers.environmentVariable("CSNEXT_DEBUG_KEYSTORE_PATH").orNull
val productDebugStorePassword = providers.environmentVariable("CSNEXT_DEBUG_KEYSTORE_PASSWORD").orNull
val productDebugKeyAlias = providers.environmentVariable("CSNEXT_DEBUG_KEY_ALIAS").orNull
val productDebugKeyPassword = providers.environmentVariable("CSNEXT_DEBUG_KEY_PASSWORD").orNull

android {
    namespace = "app.csnext.diagnostic"
    compileSdk = 34

    defaultConfig {
        applicationId = if (productBuild) {
            providers.gradleProperty("productApplicationId").getOrElse("app.csnext")
        } else {
            providers.gradleProperty("diagnosticApplicationId").getOrElse("app.csnext.diagnostic")
        }
        manifestPlaceholders["diagnosticLabel"] = if (productBuild) {
            providers.gradleProperty("productAppLabel").getOrElse("CS-next")
        } else {
            providers.gradleProperty("diagnosticAppLabel").getOrElse("CS-next Runtime Probe")
        }
        manifestPlaceholders["diagnosticLauncherEnabled"] = if (productBuild) "false" else "true"
        manifestPlaceholders["productLauncherEnabled"] = if (productBuild) "true" else "false"
        buildConfigField("boolean", "PRODUCT_BUILD", productBuild.toString())
        minSdk = 24
        // Private sideload diagnostic only: needed for app-private executable
        // files on Android 10+. This is not a Play Store distribution setting.
        targetSdk = 28
        // Increment product versionCode for every sideloaded update.
        versionCode = if (productBuild) productVersionCode else 1
        versionName = if (productBuild) "0.3.1" else "0.1.0-diagnostic"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    if (productDebugSigning) {
        require(!productDebugStoreFile.isNullOrBlank()) { "CSNEXT_DEBUG_KEYSTORE_PATH is required for a stable product update signature." }
        require(!productDebugStorePassword.isNullOrBlank()) { "CSNEXT_DEBUG_KEYSTORE_PASSWORD is required." }
        require(!productDebugKeyAlias.isNullOrBlank()) { "CSNEXT_DEBUG_KEY_ALIAS is required." }
        require(!productDebugKeyPassword.isNullOrBlank()) { "CSNEXT_DEBUG_KEY_PASSWORD is required." }
        signingConfigs.create("productDebug") {
            storeFile = file(productDebugStoreFile!!)
            storePassword = productDebugStorePassword
            keyAlias = productDebugKeyAlias
            keyPassword = productDebugKeyPassword
        }
    }
    if (releaseStoreFile != null) {
        signingConfigs.create("release") {
            storeFile = file(releaseStoreFile)
            storePassword = providers.environmentVariable("CSNEXT_RELEASE_STORE_PASSWORD").orNull
            keyAlias = providers.environmentVariable("CSNEXT_RELEASE_KEY_ALIAS").orNull
            keyPassword = providers.environmentVariable("CSNEXT_RELEASE_KEY_PASSWORD").orNull
        }
    }
    buildTypes {
        getByName("debug") {
            if (productBuild && productDebugSigning) {
                signingConfig = signingConfigs.getByName("productDebug")
            }
        }
        getByName("release") {
            isMinifyEnabled = false
            // Never silently sign a release variant with the public debug key.
            // Private testing uses the explicit debug build variant instead.
            signingConfig = signingConfigs.findByName("release")
        }
    }

    sourceSets["main"].assets.srcDirs(
        "../../spikes/android-runtime",
        "../../spikes/cybara",
        layout.buildDirectory.dir("generated/csengine-assets")
    )
    packaging {
        jniLibs { useLegacyPackaging = true }
        resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" }
    }
    testOptions {
        unitTests {
            isIncludeAndroidResources = true
            isReturnDefaultValues = true
        }
    }
    lint {
        // targetSdk 28 is intentional for app-private runtime execution in
        // private sideload builds. Release lint still runs on demand.
        checkReleaseBuilds = false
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

val verifyReleaseSigning by tasks.registering {
    doLast {
        if (releaseStoreFile == null) {
            throw GradleException(
                "Release APK signing is not configured. Supply the owner-controlled " +
                    "CSNEXT_RELEASE_STORE_FILE, CSNEXT_RELEASE_STORE_PASSWORD, " +
                    "CSNEXT_RELEASE_KEY_ALIAS, and CSNEXT_RELEASE_KEY_PASSWORD. " +
                    "Use assembleDebug for private testing."
            )
        }
        val required = listOf(
            "CSNEXT_RELEASE_STORE_PASSWORD",
            "CSNEXT_RELEASE_KEY_ALIAS",
            "CSNEXT_RELEASE_KEY_PASSWORD"
        )
        val missing = required.filter { providers.environmentVariable(it).orNull.isNullOrBlank() }
        if (missing.isNotEmpty()) {
            throw GradleException("Release signing configuration is incomplete: ${missing.joinToString()}")
        }
        if (!file(releaseStoreFile).isFile) {
            throw GradleException("Configured release keystore file does not exist.")
        }
    }
}

tasks.matching { it.name.startsWith("package") && it.name.endsWith("Release") }.configureEach {
    dependsOn(verifyReleaseSigning)
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.10.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.9.3")
    debugImplementation("androidx.compose.ui:ui-tooling")

    // JVM UI tests (Robolectric + Compose test) run the Compose screens without a device.
    testImplementation(composeBom)
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.13")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("androidx.test.ext:junit:1.2.1")
    testImplementation("androidx.test:core:1.6.1")
}

// The diagnostic uses Android framework APIs only; no runtime libraries are required.
// Product shell adds Compose for the Workspace/Project screens.
