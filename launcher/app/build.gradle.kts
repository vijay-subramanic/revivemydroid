plugins {
    id("com.android.application")
}

android {
    namespace = "io.github.revivemydroid.launcher"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "io.github.revivemydroid.launcher"
        // Android 7.0: the oldest release droidclean supports. No AndroidX, so nothing pulls this up.
        minSdk = 24
        targetSdk = 37
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
}
