plugins {
    id("com.android.application") version "8.1.4"
    id("org.jetbrains.kotlin.android") version "1.9.24"
}

android {
    namespace = "ai.scitex.shell"
    compileSdk = 34

    defaultConfig {
        applicationId = "{{APP_ID}}"
        minSdk = 30
        targetSdk = 34
        // Version shown in the store, and the number that every upload must raise.
        versionName = "1.0"
        versionCode = 1
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
