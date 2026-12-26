package estante

import android.os.Looper
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.InternalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainCoroutineDispatcher
import kotlinx.coroutines.Runnable
import kotlinx.coroutines.asContextElement
import kotlinx.coroutines.internal.MainDispatcherFactory
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import kotlin.coroutines.CoroutineContext

/** O pedido da Estante que está sendo atendido. Vai junto quando a extensão troca de linha, para uma página saber de quem ela é. */
class Pedido(val id: Long) {
    /** O que uma página dele não pôde fazer: (código, detalhe). Só vale se o pedido falhar. */
    @Volatile var nota: Pair<String, String>? = null
    @Volatile var job: Job? = null
    @Volatile var fim: Pair<String, String>? = null
    /** O que aconteceu até a falha: as últimas respostas dos sites e das páginas. Vai junto com a falha, para se saber onde ela foi. */
    private val passos = ArrayDeque<JsonObject>()
    fun andou(b: JsonObjectBuilder.() -> Unit) { val j = kotlinx.serialization.json.buildJsonObject(b); synchronized(passos) { if (passos.size >= 12) passos.removeFirst(); passos += j } }
    fun andados(): List<JsonObject> = synchronized(passos) { passos.toList() }
    fun barrou(url: String) { nota = "verificacao" to url }
    /** A própria página é uma verificação: não adianta esperar a extensão desistir. */
    fun parar(codigo: String, detalhe: String) { fim = codigo to detalhe; job?.cancel(CancellationException("parado pela Estante")) }
    fun elemento() = local.asContextElement(this)
    /** Ninguém mais espera por ele (venceu o prazo ou a pessoa desistiu): os pedidos ao site param, e não começa nenhum outro. */
    @Volatile private var largado = false
    private val chamadas = ConcurrentHashMap.newKeySet<okhttp3.Call>()
    fun largar() { largado = true; chamadas.forEach { it.cancel() } }
    fun <T> chama(c: okhttp3.Call, f: () -> T): T {
        chamadas += c
        try { if (largado) throw java.io.IOException("Canceled"); return f() } finally { chamadas -= c }
    }

    companion object {
        private val local = ThreadLocal<Pedido?>()
        val ativos: MutableMap<Long, Pedido> = ConcurrentHashMap()
        fun atual(): Pedido? = local.get() ?: ativos.values.singleOrNull()
        fun <T> com(p: Pedido?, f: () -> T): T { val a = local.get(); local.set(p); try { return f() } finally { local.set(a) } }
        /** O mesmo bloco, com o pedido de quem o mandou. */
        fun levar(r: java.lang.Runnable): java.lang.Runnable { val p = local.get(); return java.lang.Runnable { com(p) { r.run() } } }
    }
}

/** Linhas de trabalho para o que uma página pede enquanto espera (no Android também é fora da linha principal). */
object Linhas {
    private val f = Executors.newCachedThreadPool { Thread(it, "pagina").apply { isDaemon = true } }
    val rede = object : java.util.concurrent.AbstractExecutorService() {
        override fun execute(c: java.lang.Runnable) = f.execute(Pedido.levar(c))
        override fun shutdown() {}
        override fun shutdownNow() = emptyList<java.lang.Runnable>()
        override fun isShutdown() = false
        override fun isTerminated() = false
        override fun awaitTermination(t: Long, u: java.util.concurrent.TimeUnit) = false
    }
    fun ja(r: () -> Unit) = rede.execute { try { r() } catch (e: Throwable) { e.printStackTrace() } }
}

/** Dispatchers.Main: a mesma linha do Looper principal. */
private class Principal(private val ja: Boolean) : MainCoroutineDispatcher() {
    override val immediate: MainCoroutineDispatcher get() = if (ja) this else SO
    override fun isDispatchNeeded(context: CoroutineContext) = !ja || !Looper.getMainLooper().daqui
    override fun dispatch(context: CoroutineContext, block: Runnable) { Looper.getMainLooper().por(block, 0) }
    override fun toString() = if (ja) "Dispatchers.Main.immediate" else "Dispatchers.Main"
    companion object { val SO = Principal(true) }
}
@OptIn(InternalCoroutinesApi::class)
class FabricaPrincipal : MainDispatcherFactory {
    override val loadPriority get() = 1
    override fun createDispatcher(allFactories: List<MainDispatcherFactory>): MainCoroutineDispatcher = Principal(false)
}
