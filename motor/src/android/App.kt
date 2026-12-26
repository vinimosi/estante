@file:Suppress("unused", "UNUSED_PARAMETER")
package android.app

import android.content.Context
import android.content.ContextWrapper
import android.content.DialogInterface
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.WindowManager
import android.widget.Button

open class Application : ContextWrapper(null) {
    interface ActivityLifecycleCallbacks {
        fun onActivityCreated(a: Activity, b: Bundle?)
        fun onActivityStarted(a: Activity)
        fun onActivityResumed(a: Activity)
        fun onActivityPaused(a: Activity)
        fun onActivityStopped(a: Activity)
        fun onActivitySaveInstanceState(a: Activity, b: Bundle)
        fun onActivityDestroyed(a: Activity)
    }
    /** Nunca é chamado: não há tela do Android nenhuma para acompanhar. */
    fun registerActivityLifecycleCallbacks(c: ActivityLifecycleCallbacks?) {}
    fun unregisterActivityLifecycleCallbacks(c: ActivityLifecycleCallbacks?) {}
}
/** Nenhuma tela do Android existe aqui; a classe só deixa a extensão carregar. */
open class Activity : ContextWrapper(null) {
    private val janela by lazy { Window(this) }
    protected open fun onCreate(b: Bundle?) {}
    protected open fun onDestroy() {}
    protected open fun onResume() {}
    protected open fun onPause() {}
    open fun getApplication(): Application = Application()
    open fun getIntent() = Intent()
    open fun getWindow(): Window = janela
    open fun setContentView(v: View?) {}
    @Suppress("UNCHECKED_CAST") open fun <T : View?> findViewById(id: Int): T = null as T
    open fun startActivity(i: Intent?): Unit = throw android.content.ActivityNotFoundException()
    fun runOnUiThread(r: Runnable) { if (android.os.Looper.getMainLooper().isCurrentThread()) r.run() else android.os.Handler(android.os.Looper.getMainLooper()).post(r) }
    open fun finish() {}
    fun isFinishing() = true
    fun isDestroyed() = true
}

open class Dialog(private val c: Context, private val tema: Int) : DialogInterface {
    constructor(c: Context) : this(c, 0)
    private val janela = Window(c); private var cancelou: DialogInterface.OnCancelListener? = null
    protected var conteudo: View? = null
    fun getContext() = c
    fun getWindow(): Window? = janela
    fun requestWindowFeature(n: Int) = true
    open fun setContentView(v: View) { conteudo = v }
    open fun setContentView(v: View, p: ViewGroup.LayoutParams?) { conteudo = v }
    open fun setTitle(s: CharSequence?) {}
    fun setCancelable(b: Boolean) {}
    fun setCanceledOnTouchOutside(b: Boolean) {}
    fun setOnCancelListener(l: DialogInterface.OnCancelListener?) { cancelou = l }
    fun setOnDismissListener(l: DialogInterface.OnDismissListener?) {}
    fun setOnShowListener(l: DialogInterface.OnShowListener?) {}
    fun isShowing() = false
    open fun <T : View?> findViewById(id: Int): T? = null
    /** O que o Android faz quando não há uma tela na frente. */
    open fun show(): Unit = throw WindowManager.BadTokenException("Unable to add window -- token null is not valid; is your activity running?")
    open fun hide() {}
    override fun dismiss() {}
    override fun cancel() {}
}
open class AlertDialog(c: Context) : Dialog(c), DialogInterface {
    fun getButton(n: Int): Button = Button(getContext())
    fun setView(v: View?) {}
    fun setMessage(s: CharSequence?) {}
    fun setButton(n: Int, s: CharSequence?, l: DialogInterface.OnClickListener?) {}
    open class Builder(private val c: Context) {
        constructor(c: Context, tema: Int) : this(c)
        fun getContext() = c
        fun setTitle(s: CharSequence?) = this
        fun setTitle(n: Int) = this
        fun setCustomTitle(v: View?) = this
        fun setMessage(s: CharSequence?) = this
        fun setMessage(n: Int) = this
        fun setIcon(n: Int) = this
        fun setView(v: View?) = this
        fun setCancelable(b: Boolean) = this
        fun setPositiveButton(s: CharSequence?, l: DialogInterface.OnClickListener?) = this
        fun setPositiveButton(n: Int, l: DialogInterface.OnClickListener?) = this
        fun setNegativeButton(s: CharSequence?, l: DialogInterface.OnClickListener?) = this
        fun setNegativeButton(n: Int, l: DialogInterface.OnClickListener?) = this
        fun setNeutralButton(s: CharSequence?, l: DialogInterface.OnClickListener?) = this
        fun setNeutralButton(n: Int, l: DialogInterface.OnClickListener?) = this
        fun setItems(s: Array<CharSequence>?, l: DialogInterface.OnClickListener?) = this
        fun setSingleChoiceItems(s: Array<CharSequence>?, n: Int, l: DialogInterface.OnClickListener?) = this
        fun setSingleChoiceItems(a: android.widget.ListAdapter?, n: Int, l: DialogInterface.OnClickListener?) = this
        fun setMultiChoiceItems(s: Array<CharSequence>?, b: BooleanArray?, l: DialogInterface.OnMultiChoiceClickListener?) = this
        fun setOnCancelListener(l: DialogInterface.OnCancelListener?) = this
        fun setOnDismissListener(l: DialogInterface.OnDismissListener?) = this
        open fun create() = AlertDialog(c)
        open fun show(): AlertDialog = create().also { it.show() }
    }
}
class ActivityManager internal constructor() {
    class MemoryInfo { @JvmField var totalMem = 0L; @JvmField var availMem = 0L; @JvmField var threshold = 0L; @JvmField var lowMemory = false }
    /** A memória que o motor pode usar, e não a do computador. */
    fun getMemoryInfo(m: MemoryInfo) { val r = Runtime.getRuntime(); m.totalMem = r.maxMemory(); m.availMem = r.maxMemory() - (r.totalMemory() - r.freeMemory()) }
    fun getMemoryClass() = (Runtime.getRuntime().maxMemory() shr 20).toInt()
    fun isLowRamDevice() = false
}
