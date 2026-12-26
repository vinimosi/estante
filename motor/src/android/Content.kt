@file:Suppress("unused", "UNUSED_PARAMETER")
package android.content

import java.io.File
import java.util.concurrent.ConcurrentHashMap

class ActivityNotFoundException(m: String? = null) : RuntimeException(m)

class Intent(private var acao: String?, private var dados: android.net.Uri?) {
    constructor() : this(null, null)
    constructor(a: String?) : this(a, null)
    private val extras = HashMap<String, String?>()
    fun getAction() = acao
    fun setAction(a: String?) = apply { acao = a }
    fun getData() = dados
    fun setData(u: android.net.Uri?) = apply { dados = u }
    fun putExtra(k: String?, v: String?) = apply { extras[k!!] = v }
    fun getStringExtra(k: String?): String? = extras[k]
    fun addFlags(n: Int) = this
    fun setFlags(n: Int) = this
    fun setPackage(s: String?) = this
    fun addCategory(s: String?) = this
    companion object { const val ACTION_VIEW = "android.intent.action.VIEW"; const val ACTION_SEARCH = "android.intent.action.SEARCH"; const val FLAG_ACTIVITY_NEW_TASK = 0x10000000 }
}

interface DialogInterface {
    fun interface OnClickListener { fun onClick(d: DialogInterface?, n: Int) }
    fun interface OnMultiChoiceClickListener { fun onClick(d: DialogInterface?, n: Int, b: Boolean) }
    fun interface OnCancelListener { fun onCancel(d: DialogInterface?) }
    fun interface OnDismissListener { fun onDismiss(d: DialogInterface?) }
    fun interface OnShowListener { fun onShow(d: DialogInterface?) }
    fun cancel()
    fun dismiss()
    companion object { const val BUTTON_POSITIVE = -1; const val BUTTON_NEGATIVE = -2; const val BUTTON_NEUTRAL = -3 }
}
class ClipData private constructor(val texto: CharSequence?) { companion object { @JvmStatic fun newPlainText(r: CharSequence?, t: CharSequence?) = ClipData(t) } }
/** A área de transferência é da pessoa: extensão nenhuma lê nem escreve nela. */
class ClipboardManager internal constructor() { fun setPrimaryClip(c: ClipData) {}; fun getPrimaryClip(): ClipData? = null; fun hasPrimaryClip() = false }

interface SharedPreferences {
    interface Editor {
        fun putString(k: String, v: String?): Editor
        fun putStringSet(k: String, v: Set<String>?): Editor
        fun putInt(k: String, v: Int): Editor
        fun putLong(k: String, v: Long): Editor
        fun putFloat(k: String, v: Float): Editor
        fun putBoolean(k: String, v: Boolean): Editor
        fun remove(k: String): Editor
        fun clear(): Editor
        fun commit(): Boolean
        fun apply()
    }
    fun interface OnSharedPreferenceChangeListener { fun onSharedPreferenceChanged(p: SharedPreferences, k: String?) }
    fun getAll(): Map<String, *>
    fun getString(k: String, d: String?): String?
    fun getStringSet(k: String, d: Set<String>?): Set<String>?
    fun getInt(k: String, d: Int): Int
    fun getLong(k: String, d: Long): Long
    fun getFloat(k: String, d: Float): Float
    fun getBoolean(k: String, d: Boolean): Boolean
    fun contains(k: String): Boolean
    fun edit(): Editor
    fun registerOnSharedPreferenceChangeListener(l: OnSharedPreferenceChangeListener)
    fun unregisterOnSharedPreferenceChangeListener(l: OnSharedPreferenceChangeListener)
}

/** Preferências na memória. Quem guarda é a Estante: cada mudança é avisada a ela. */
class Preferencias(private val nome: String) : SharedPreferences {
    private val m = ConcurrentHashMap<String, Any>()
    private val ouvem = java.util.concurrent.CopyOnWriteArraySet<SharedPreferences.OnSharedPreferenceChangeListener>()
    fun encher(d: Map<String, Any>) { m.clear(); m.putAll(d) }
    override fun getAll(): Map<String, *> = HashMap(m)
    override fun getString(k: String, d: String?) = m[k] as String? ?: d
    @Suppress("UNCHECKED_CAST")
    override fun getStringSet(k: String, d: Set<String>?) = m[k] as Set<String>? ?: d
    override fun getInt(k: String, d: Int) = (m[k] as Number?)?.toInt() ?: d
    override fun getLong(k: String, d: Long) = (m[k] as Number?)?.toLong() ?: d
    override fun getFloat(k: String, d: Float) = (m[k] as Number?)?.toFloat() ?: d
    override fun getBoolean(k: String, d: Boolean) = m[k] as Boolean? ?: d
    override fun contains(k: String) = m.containsKey(k)
    override fun registerOnSharedPreferenceChangeListener(l: SharedPreferences.OnSharedPreferenceChangeListener) { ouvem.add(l) }
    override fun unregisterOnSharedPreferenceChangeListener(l: SharedPreferences.OnSharedPreferenceChangeListener) { ouvem.remove(l) }
    override fun edit(): SharedPreferences.Editor = Ed()
    private inner class Ed : SharedPreferences.Editor {
        private val novo = LinkedHashMap<String, Any?>()
        private var limpa = false
        private fun p(k: String, v: Any?) = apply { novo[k] = v }
        override fun putString(k: String, v: String?) = p(k, v)
        override fun putStringSet(k: String, v: Set<String>?) = p(k, v?.toSet())
        override fun putInt(k: String, v: Int) = p(k, v)
        override fun putLong(k: String, v: Long) = p(k, v)
        override fun putFloat(k: String, v: Float) = p(k, v)
        override fun putBoolean(k: String, v: Boolean) = p(k, v)
        override fun remove(k: String) = p(k, null)
        override fun clear() = apply { limpa = true }
        override fun commit(): Boolean { apply(); return true }
        override fun apply() {
            synchronized(m) {
                if (limpa) m.clear()
                for ((k, v) in novo) if (v == null) m.remove(k) else m[k] = v
                avisar?.invoke(nome, HashMap(m))
            }
            for (k in novo.keys) for (l in ouvem) l.onSharedPreferenceChanged(this@Preferencias, k)
        }
    }
    companion object {
        @Volatile var avisar: ((String, Map<String, Any>) -> Unit)? = null
        private val todas = ConcurrentHashMap<String, Preferencias>()
        fun de(nome: String) = todas.computeIfAbsent(nome) { Preferencias(it) }
    }
}

open class Context {
    open fun getCacheDir(): File = cache
    open fun getFilesDir(): File = File(cache, "files").apply { mkdirs() }
    open fun getSharedPreferences(n: String, modo: Int): SharedPreferences = Preferencias.de(n)
    open fun getPackageName() = "estante"
    open fun getApplicationContext(): Context = this
    open fun getResources(): android.content.res.Resources = android.content.res.Resources.getSystem()
    open fun getString(id: Int): String = ""
    open fun getClassLoader(): ClassLoader = Context::class.java.classLoader
    open fun getCodeCacheDir(): File = File(cache, "code").apply { mkdirs() }
    open fun getExternalCacheDir(): File? = getCacheDir()
    open fun getPackageManager() = android.content.pm.PackageManager.EU
    open fun getAssets() = android.content.res.AssetManager()
    open fun getTheme() = android.content.res.Resources.Theme()
    /** Só o que faz sentido fora de um celular; o resto não existe, como num aparelho sem aquele serviço. */
    open fun getSystemService(n: String): Any? = when (n) { ACTIVITY_SERVICE -> android.app.ActivityManager(); CLIPBOARD_SERVICE -> ClipboardManager(); else -> null }
    open fun <T> getSystemService(c: Class<T>): T? = c.cast(when (c) { android.app.ActivityManager::class.java -> android.app.ActivityManager(); ClipboardManager::class.java -> ClipboardManager(); else -> null })
    companion object { const val MODE_PRIVATE = 0; const val ACTIVITY_SERVICE = "activity"; const val CLIPBOARD_SERVICE = "clipboard"; const val INPUT_METHOD_SERVICE = "input_method"; const val WINDOW_SERVICE = "window"; const val CONNECTIVITY_SERVICE = "connectivity"; lateinit var cache: File }
}
open class ContextWrapper(private val b: Context?) : Context() { fun getBaseContext() = b }
