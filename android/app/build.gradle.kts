plugins { id("com.android.application") }
if (file("google-services.json").exists()) apply(plugin = "com.google.gms.google-services")
android {
    namespace = "io.github.logisticsmonitor"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.github.logisticsmonitor"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    buildTypes { release { isMinifyEnabled = false } }
}
dependencies { implementation("com.google.firebase:firebase-messaging:24.1.2") }
