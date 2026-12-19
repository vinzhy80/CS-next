plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "app.csnext.diagnostic"
    compileSdk = 34

    defaultConfig {
        applicationId = "app.csnext.diagnostic"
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

    sourceSets["main"].assets.srcDir("../../spikes/android-runtime")
    packaging {
        jniLibs { useLegacyPackaging = true }
        resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
