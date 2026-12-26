@file:Suppress("unused", "UNUSED_PARAMETER")
package android.content.pm

open class PackageItemInfo { @JvmField var packageName: String? = null; @JvmField var name: String? = null; @JvmField var metaData: android.os.Bundle? = null }
class ApplicationInfo : PackageItemInfo() { @JvmField var flags = 0; @JvmField var targetSdkVersion = 34; @JvmField var sourceDir: String? = null; @JvmField var nativeLibraryDir: String? = null }
class PackageInfo { @JvmField var packageName: String? = null; @JvmField var versionName: String? = null; @JvmField var versionCode = 0; @JvmField var applicationInfo: ApplicationInfo? = null; fun getLongVersionCode() = versionCode.toLong() }
open class PackageManager internal constructor() {
    class NameNotFoundException(m: String? = null) : Exception(m)
    fun getPackageInfo(n: String, f: Int): PackageInfo = if (n == "estante") PackageInfo().apply { packageName = n; versionName = estante.VERSAO } else throw NameNotFoundException(n)
    fun getApplicationInfo(n: String, f: Int): ApplicationInfo = throw NameNotFoundException(n)
    fun hasSystemFeature(n: String) = false
    companion object { const val GET_META_DATA = 128; internal val EU = PackageManager() }
}
