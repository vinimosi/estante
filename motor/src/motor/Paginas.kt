package estante

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

/** O navegador que a Estante usa para as páginas: o nome com que ele se apresenta e a versão. Vazio quando não há nenhum. */
object Navegador {
    @Volatile var nome = ""; @Volatile var versao = ""
    /** A Estante mandou esta mensagem, e por isso conhece páginas, cookies e imagens. Uma de antes (3.0.x) cai com o que não conhece: sem isto, nada disso é dito a ela. */
    @Volatile var conhecida = false
}

fun JsonObject.txt(k: String): String? = this[k]?.jsonPrimitive?.contentOrNull
fun JsonObject.sim(k: String): Boolean = this[k]?.jsonPrimitive?.booleanOrNull == true

/** Uma página do navegador da Estante, pelo número. Quem a usa é o WebView (e o QuickJs, que só quer executar um script). */
class Pagina(private val ouve: (String, JsonObject) -> Unit) {
    val n = numeros.incrementAndGet()
    val pedido = Pedido.atual()
    private val conta = AtomicInteger(); private val valores = ConcurrentHashMap<Int, (Boolean, JsonObject) -> Unit>()
    @Volatile var fechada = false; private set

    fun mandar(faz: String, b: JsonObjectBuilder.() -> Unit = {}) { if (!fechada) Conversa.mandar { put("pagina", n); put("faz", faz); b() } }
    fun abrir(b: JsonObjectBuilder.() -> Unit) {
        if (Navegador.conhecida) { todas[n] = this; return mandar("abrir", b) }
        fechada = true; pedido?.parar("incompativel", "precisa do navegador embutido do Android"); Linhas.ja { ouve("caiu", buildJsonObject { put("porque", "sem navegador") }) }
    }
    /** veio(certo, resposta) roda na linha que lê a Estante: não pode demorar. */
    fun perguntar(faz: String, b: JsonObjectBuilder.() -> Unit, veio: (Boolean, JsonObject) -> Unit) { val k = conta.incrementAndGet(); valores[k] = veio; mandar(faz) { put("n", k); b() }; if (fechada) valores.remove(k)?.invoke(false, VAZIO) }
    fun fechar() { if (fechada) return; mandar("fechar"); sair() }
    private fun sair() { fechada = true; todas.remove(n); valores.keys.toList().forEach { valores.remove(it)?.invoke(false, VAZIO) } }

    private fun chegou(m: JsonObject) {
        val q = m.txt("chegou")!!
        if (q in FATOS) pedido?.andou { put("pagina", q); (m.txt("url") ?: m.txt("porque"))?.let { put("site", it.toHttpUrlOrNull()?.host ?: it.take(100)) }; m["codigo"]?.let { put("codigo", it) }; m.txt("frase")?.let { put("erro", it.take(100)) }; m.txt("titulo")?.takeIf { it.isNotEmpty() }?.let { put("titulo", it.take(100)) } }
        when (q) {
            "valor" -> valores.remove(m["n"]!!.jsonPrimitive.int)?.let { f -> try { f(m.sim("certo"), m) } catch (e: Exception) { System.err.println("[pagina] resposta estragada: ${e.javaClass.simpleName}"); f(false, VAZIO) } }
            "verificacao" -> { val u = m.txt("url").orEmpty(); if (m.sim("principal")) pedido?.parar("verificacao", u) else pedido?.barrou(u) }
            "caiu" -> { sair(); pedido?.nota = (if (m.txt("porque") == "sem navegador") "sem_navegador" else "pagina") to m.txt("porque").orEmpty(); ouve(q, m) }
            else -> ouve(q, m)
        }
    }
    companion object {
        private val FATOS = setOf("terminou", "erro", "http", "verificacao", "caiu")
        private val numeros = AtomicInteger(); private val todas = ConcurrentHashMap<Int, Pagina>(); val VAZIO = JsonObject(emptyMap())
        fun chegou(m: JsonObject) { val n = m["pagina"]!!.jsonPrimitive.int; todas[n]?.chegou(m) ?: m.txt("arquivo")?.let { runCatching { Troca.pegar(it) } } }
        /** O texto de uma resposta, que vem pela pasta de troca quando é grande. */
        fun texto(m: JsonObject, k: String): String? = m.txt("arquivo")?.let { String(Troca.pegar(it)) } ?: m.txt(k)
        const val GRANDE = 256 shl 10
        fun JsonObjectBuilder.corpo(b: ByteArray) { if (b.size > GRANDE) put("arquivo", Troca.por(b).name) else put("b", java.util.Base64.getEncoder().encodeToString(b)) }
    }
}

/** Executa um script numa página vazia e devolve o JSON do resultado. Espera na linha de quem chamou. */
class Executor : AutoCloseable {
    private val caiu = CompletableFuture<Nothing>()
    private val p = Pagina { q, m -> if (q == "caiu") caiu.completeExceptionally(java.io.IOException("a página do script parou: ${m.txt("porque")}")) }.apply { abrir { put("js", true); put("imagens", false) } }
    fun executar(js: String): String {
        val f = CompletableFuture<String>()
        p.perguntar("executar", { put("js", js); put("certo", true) }) { certo, m -> val t = Pagina.texto(m, "json"); if (certo) f.complete(t ?: "null") else f.completeExceptionally(IllegalStateException("o script deu erro")) }
        try { return CompletableFuture.anyOf(f, caiu).get(60, java.util.concurrent.TimeUnit.SECONDS) as String } catch (e: java.util.concurrent.ExecutionException) { throw e.cause ?: e }
    }
    override fun close() = p.fechar()
}
