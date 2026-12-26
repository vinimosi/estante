@file:Suppress("UNUSED_PARAMETER", "unused")
package android.os

import estante.Pedido
import java.io.File
import java.util.Locale
import java.util.WeakHashMap
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

open class BaseBundle internal constructor() {
    internal val m = LinkedHashMap<String, Any?>()
    fun getString(k: String?): String? = m[k] as? String
    fun getString(k: String?, d: String?): String? = m[k] as? String ?: d
    fun putString(k: String?, v: String?) { m[k!!] = v }
    fun getInt(k: String?) = getInt(k, 0)
    fun getInt(k: String?, d: Int) = m[k] as? Int ?: d
    fun putInt(k: String?, v: Int) { m[k!!] = v }
    fun getLong(k: String?) = m[k] as? Long ?: 0L
    fun putLong(k: String?, v: Long) { m[k!!] = v }
    fun getBoolean(k: String?) = getBoolean(k, false)
    fun getBoolean(k: String?, d: Boolean) = m[k] as? Boolean ?: d
    fun putBoolean(k: String?, v: Boolean) { m[k!!] = v }
    fun containsKey(k: String?) = m.containsKey(k)
    fun keySet(): Set<String> = m.keys
    fun remove(k: String?) { m.remove(k) }
    fun size() = m.size
    fun isEmpty() = m.isEmpty()
}
class Bundle : BaseBundle() {
    fun getBundle(k: String?): Bundle? = m[k] as? Bundle
    fun putBundle(k: String?, v: Bundle?) { m[k!!] = v }
    fun putAll(b: Bundle) = m.putAll(b.m)
}

/** O que a Estante é de verdade: nenhum aparelho com este nome existe, e nenhum site fica achando que é um celular. */
class Build {
    object VERSION { const val SDK_INT = 34; const val RELEASE = "14"; const val CODENAME = "REL" }
    object VERSION_CODES { const val M = 23; const val N = 24; const val O = 26; const val P = 28; const val Q = 29; const val R = 30; const val S = 31; const val S_V2 = 32; const val TIRAMISU = 33; const val UPSIDE_DOWN_CAKE = 34; const val VANILLA_ICE_CREAM = 35 }
    companion object {
        @JvmField val MODEL = "Estante"; @JvmField val MANUFACTURER = "Estante"; @JvmField val BRAND = "Estante"; @JvmField val DEVICE = "estante"; @JvmField val PRODUCT = "estante"
        @JvmField val ID = "ESTANTE3"; @JvmField val DISPLAY = "ESTANTE3"; @JvmField val FINGERPRINT = "Estante/estante/estante:14/ESTANTE3/3:user/release-keys"; @JvmField val HARDWARE = "estante"
        @JvmField val SUPPORTED_ABIS = arrayOf<String>()
    }
}

object SystemClock {
    @JvmStatic fun elapsedRealtime(): Long = System.nanoTime() / 1_000_000
    @JvmStatic fun uptimeMillis(): Long = elapsedRealtime()
    @JvmStatic fun sleep(ms: Long) = Thread.sleep(ms)
}
object Process {
    private val inicio = SystemClock.elapsedRealtime()
    @JvmStatic fun getStartElapsedRealtime() = inicio
    @JvmStatic fun myPid() = ProcessHandle.current().pid().toInt()
}

class LocaleList(private vararg val l: Locale) {
    fun get(i: Int): Locale = l[i]
    fun size() = l.size
    companion object { @JvmStatic fun getDefault() = LocaleList(Locale.getDefault()) }
}

/** Uma linha de execução com a sua fila. A principal faz o papel da linha da tela do Android. */
class Looper internal constructor(nome: String) {
    private var eu: Thread? = null
    private val fila = Executors.newSingleThreadScheduledExecutor { Thread(it, nome).apply { isDaemon = true; eu = this } }
    init { fila.submit { por.set(this) } }
    val daqui: Boolean get() = Thread.currentThread() === eu
    fun por(r: Runnable, ms: Long): ScheduledFuture<*>? {
        val x = Pedido.levar(r)
        return try { fila.schedule({ try { x.run() } catch (e: Throwable) { e.printStackTrace() } }, maxOf(0, ms), TimeUnit.MILLISECONDS) } catch (_: java.util.concurrent.RejectedExecutionException) { null }
    }
    fun getThread(): Thread { if (eu == null) fila.submit {}.get(); return eu!! }
    fun isCurrentThread() = daqui
    fun quit() { if (this !== principal) fila.shutdownNow() }
    fun quitSafely() { if (this !== principal) fila.shutdown() }
    companion object {
        private val por = ThreadLocal<Looper?>()
        private val principal by lazy { Looper("principal") }
        @JvmStatic fun getMainLooper() = principal
        @JvmStatic fun myLooper(): Looper? = por.get()
    }
}
open class HandlerThread(nome: String) : Thread(nome) {
    constructor(nome: String, p: Int) : this(nome)
    private val l by lazy { Looper(nome) }
    override fun start() { l }
    fun getLooper(): Looper = l
    fun quit(): Boolean { l.quit(); return true }
    fun quitSafely(): Boolean { l.quitSafely(); return true }
}

class Message { @JvmField var what = 0; @JvmField var arg1 = 0; @JvmField var arg2 = 0; @JvmField var obj: Any? = null
    companion object { @JvmStatic fun obtain() = Message() } }

open class Handler(private val l: Looper) {
    fun interface Callback { fun handleMessage(m: Message): Boolean }
    private var volta: Callback? = null
    constructor() : this(Looper.myLooper() ?: throw RuntimeException("Can't create handler inside thread ${Thread.currentThread()} that has not called Looper.prepare()"))
    constructor(l: Looper, c: Callback?) : this(l) { volta = c }
    private val postos = WeakHashMap<Runnable, MutableList<ScheduledFuture<*>>>()
    fun getLooper() = l
    fun post(r: Runnable) = postDelayed(r, 0)
    fun postDelayed(r: Runnable, ms: Long): Boolean {
        val f = l.por(r, ms) ?: return false
        synchronized(postos) { postos.getOrPut(r) { ArrayList(1) }.run { removeAll { it.isDone }; add(f) } }
        return true
    }
    fun postAtFrontOfQueue(r: Runnable) = post(r)
    fun removeCallbacks(r: Runnable) { synchronized(postos) { postos.remove(r) }?.forEach { it.cancel(false) } }
    fun removeCallbacksAndMessages(t: Any?) { synchronized(postos) { postos.values.flatten().also { postos.clear() } }.forEach { it.cancel(false) } }
    open fun handleMessage(m: Message) {}
    fun obtainMessage(w: Int, o: Any?) = Message().apply { what = w; obj = o }
    fun sendMessage(m: Message) = sendMessageDelayed(m, 0)
    fun sendEmptyMessage(w: Int) = sendMessage(Message().apply { what = w })
    fun sendMessageDelayed(m: Message, ms: Long) = postDelayed({ if (volta?.handleMessage(m) != true) handleMessage(m) }, ms)
}

class ParcelFileDescriptor private constructor(internal val arq: File) : java.io.Closeable {
    val statSize: Long get() = arq.length()
    override fun close() {}
    companion object {
        const val MODE_READ_ONLY = 0x10000000; const val MODE_WRITE_ONLY = 0x20000000; const val MODE_READ_WRITE = 0x30000000; const val MODE_CREATE = 0x08000000; const val MODE_TRUNCATE = 0x04000000
        @JvmStatic fun open(a: File, modo: Int): ParcelFileDescriptor {
            if (modo and MODE_CREATE != 0) a.createNewFile()
            if (!a.isFile) throw java.io.FileNotFoundException("open failed: ENOENT (No such file or directory)")
            return ParcelFileDescriptor(a)
        }
    }
}
object Environment { const val DIRECTORY_DOWNLOADS = "Download"; const val DIRECTORY_PICTURES = "Pictures" }
interface IBinder
