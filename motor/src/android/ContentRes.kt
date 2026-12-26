@file:Suppress("unused", "UNUSED_PARAMETER")
package android.content.res

class Configuration { @JvmField var uiMode = 0x20; @JvmField var orientation = 2; @JvmField var fontScale = 1f; fun getLocales() = android.os.LocaleList.getDefault(); companion object { const val UI_MODE_NIGHT_MASK = 0x30; const val UI_MODE_NIGHT_NO = 0x10; const val UI_MODE_NIGHT_YES = 0x20 } }
class AssetManager internal constructor() { fun open(n: String): java.io.InputStream = throw java.io.FileNotFoundException(n) }
class TypedArray internal constructor() { fun getColor(i: Int, d: Int) = d; fun getDimensionPixelSize(i: Int, d: Int) = d; fun getResourceId(i: Int, d: Int) = d; fun getDrawable(i: Int): android.graphics.drawable.Drawable? = null; fun recycle() {} }
class Resources {
    class NotFoundException(m: String?) : RuntimeException(m)
    class Theme internal constructor() { fun resolveAttribute(n: Int, v: android.util.TypedValue?, b: Boolean) = false; fun obtainStyledAttributes(l: IntArray) = TypedArray() }
    fun getConfiguration() = Configuration()
    fun getDisplayMetrics() = android.util.DisplayMetrics()
    fun getAssets() = AssetManager()
    fun getIdentifier(n: String?, t: String?, p: String?) = 0
    fun getString(n: Int): String = throw NotFoundException("String resource ID #0x" + n.toString(16))
    companion object { private val s = Resources(); @JvmStatic fun getSystem() = s }
}
