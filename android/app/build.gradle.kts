
plugins {
    id("com.android.application") version "8.12.1"
    id("org.jetbrains.kotlin.android") version "2.1.21"
    id("org.jetbrains.kotlin.plugin.compose") version "2.1.21"
}

android {
    namespace = "com.tilth.mobile"
    compileSdk = 36
    buildToolsVersion = "36.0.0"
    defaultConfig {
        applicationId = "com.tilth.mobile"
        minSdk = 26
        targetSdk = 36
        versionCode = 18
        versionName = "0.12.0"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    signingConfigs {
        if (providers.environmentVariable("TILTH_KEYSTORE").isPresent) {
            create("tilthRelease") {
                storeFile = file(providers.environmentVariable("TILTH_KEYSTORE").get())
                storePassword = providers.environmentVariable("TILTH_STORE_PASSWORD").get()
                keyAlias = providers.environmentVariable("TILTH_KEY_ALIAS").get()
                keyPassword = providers.environmentVariable("TILTH_KEY_PASSWORD").get()
            }
        }
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("tilthRelease")
        }
    }
}

kotlin {
    compilerOptions.jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.06.01"))
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.1")
    implementation("com.google.firebase:firebase-messaging:24.1.2")
    implementation("org.maplibre.gl:android-sdk:11.8.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}

val copyFirebaseConfig by tasks.registering(Copy::class) {
    from(layout.projectDirectory.file("google-services.json"))
    into(layout.buildDirectory.dir("generated/firebase/assets"))
}
android.sourceSets.getByName("main").assets.srcDir(copyFirebaseConfig)
