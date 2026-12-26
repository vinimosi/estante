@file:Suppress("unused", "UNUSED_PARAMETER", "MemberVisibilityCanBePrivate", "DEPRECATION")
package android.webkit

import android.content.Context
import android.content.pm.PackageInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.view.ViewGroup
import estante.Desenho
import estante.Linhas
import estante.Navegador
import estante.Pagina
import estante.Pagina.Companion.corpo
import estante.Pedido
import estante.Troca
import estante.sim
import estante.txt
import eu.kanade.tachiyomi.network.Biscoitos
import eu.kanade.tachiyomi.network.Confirmados
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import okhttp3.Cookie
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.io.InputStream
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit

fun interface ValueCallback<T> { fun onReceiveValue(v: T) }
@Retention(AnnotationRetention.RUNTIME) @Target(AnnotationTarget.FUNCTION) annotation class JavascriptInterface

interface WebResourceRequest {
    fun getUrl(): Uri
    fun isForMainFrame(): Boolean
    fun isRedirect(): Boolean
    fun hasGesture(): Boolean
    fun getMethod(): String
    fun getRequestHeaders(): Map<String, String>
}
abstract class WebResourceError { abstract fun getErrorCode(): Int; abstract fun getDescription(): CharSequence }
abstract class RenderProcessGoneDetail { abstract fun didCrash(): Boolean; open fun rendererPriorityAtExit() = 2 }
open class WebResourceResponse(private var tipo: String?, private var letras: String?, private var dados: InputStream?) {
    private var codigo = 200; private var frase = "OK"; private var cab: Map<String, String>? = null
    constructor(tipo: String?, letras: String?, codigo: Int, frase: String, cab: Map<String, String>?, dados: InputStream?) : this(tipo, letras, dados) { setStatusCodeAndReasonPhrase(codigo, frase); this.cab = cab }
    open fun getMimeType() = tipo
    open fun setMimeType(s: String?) { tipo = s }
    open fun getEncoding() = letras
    open fun setEncoding(s: String?) { letras = s }
    open fun getData() = dados
    open fun setData(i: InputStream?) { dados = i }
    open fun getStatusCode() = codigo
    open fun getReasonPhrase() = frase
    open fun getResponseHeaders() = cab
    open fun setResponseHeaders(m: Map<String, String>?) { cab = m }
    open fun setStatusCodeAndReasonPhrase(c: Int, f: String) {
        require(c in 100..299 || c in 400..599) { if (c in 300..399) "statusCode can't be in the [300, 399] range." else "Invalid statusCode." }
        require(f.trim().isNotEmpty()) { "reasonPhrase can't be empty." }; require(f.all { it.code <= 0x7F }) { "reasonPhrase can't contain non-ASCII characters." }
        codigo = c; frase = f
    }
}
class ConsoleMessage(private val m: String?, private val de: String?, private val linha: Int, private val nivel: MessageLevel) {
    enum class MessageLevel { TIP, LOG, WARNING, ERROR, DEBUG }
    fun message() = m
    fun sourceId() = de
    fun lineNumber() = linha
    fun messageLevel() = nivel
}
open class HttpAuthHandler : Handler(Looper.getMainLooper()) { open fun cancel() {}; open fun proceed(u: String?, s: String?) {}; open fun useHttpAuthUsernamePassword() = false }
open class SslErrorHandler : Handler(Looper.getMainLooper()) { open fun cancel() {}; open fun proceed() {} }
open class JsResult { open fun cancel() {}; open fun confirm() {} }
open class JsPromptResult : JsResult() { open fun confirm(s: String?) {} }

open class WebViewClient {
    open fun shouldOverrideUrlLoading(v: WebView?, u: String?): Boolean = false
    open fun shouldOverrideUrlLoading(v: WebView?, r: WebResourceRequest?): Boolean = shouldOverrideUrlLoading(v, r?.getUrl().toString())
    open fun shouldInterceptRequest(v: WebView?, u: String?): WebResourceResponse? = null
    open fun shouldInterceptRequest(v: WebView?, r: WebResourceRequest?): WebResourceResponse? = shouldInterceptRequest(v, r?.getUrl().toString())
    open fun onPageStarted(v: WebView?, u: String?, i: Bitmap?) {}
    open fun onPageFinished(v: WebView?, u: String?) {}
    open fun onPageCommitVisible(v: WebView?, u: String?) {}
    open fun onLoadResource(v: WebView?, u: String?) {}
    open fun onReceivedError(v: WebView?, codigo: Int, d: String?, u: String?) {}
    open fun onReceivedError(v: WebView?, r: WebResourceRequest?, e: WebResourceError?) { if (r?.isForMainFrame() == true) onReceivedError(v, e!!.getErrorCode(), e.getDescription().toString(), r.getUrl().toString()) }
    open fun onReceivedHttpError(v: WebView?, r: WebResourceRequest?, e: WebResourceResponse?) {}
    open fun onReceivedSslError(v: WebView?, h: SslErrorHandler?, e: android.net.http.SslError?) { h?.cancel() }
    open fun onReceivedHttpAuthRequest(v: WebView?, h: HttpAuthHandler?, host: String?, lugar: String?) { h?.cancel() }
    open fun doUpdateVisitedHistory(v: WebView?, u: String?, denovo: Boolean) {}
    open fun onFormResubmission(v: WebView?, nao: Message?, sim: Message?) {}
    open fun onScaleChanged(v: WebView?, a: Float, b: Float) {}
    open fun onRenderProcessGone(v: WebView?, d: RenderProcessGoneDetail?): Boolean = false
    companion object {
        const val ERROR_UNKNOWN = -1; const val ERROR_HOST_LOOKUP = -2; const val ERROR_CONNECT = -6; const val ERROR_IO = -7; const val ERROR_TIMEOUT = -8; const val ERROR_REDIRECT_LOOP = -9
        const val ERROR_UNSUPPORTED_SCHEME = -10; const val ERROR_FAILED_SSL_HANDSHAKE = -11; const val ERROR_BAD_URL = -12; const val ERROR_FILE_NOT_FOUND = -14
    }
}
open class WebChromeClient {
    open fun onProgressChanged(v: WebView?, p: Int) {}
    open fun onReceivedTitle(v: WebView?, t: String?) {}
    open fun onReceivedIcon(v: WebView?, i: Bitmap?) {}
    open fun onConsoleMessage(m: ConsoleMessage): Boolean { onConsoleMessage(m.message(), m.lineNumber(), m.sourceId()); return false }
    open fun onConsoleMessage(m: String?, l: Int, d: String?) {}
    open fun onJsAlert(v: WebView?, u: String?, m: String?, r: JsResult?) = false
    open fun onJsConfirm(v: WebView?, u: String?, m: String?, r: JsResult?) = false
    open fun onJsPrompt(v: WebView?, u: String?, m: String?, d: String?, r: JsPromptResult?) = false
    open fun onJsBeforeUnload(v: WebView?, u: String?, m: String?, r: JsResult?) = false
    open fun onCreateWindow(v: WebView?, dialogo: Boolean, gesto: Boolean, m: Message?) = false
    open fun onCloseWindow(v: WebView?) {}
    open fun onRequestFocus(v: WebView?) {}
}

/** Os ajustes de uma página. O que muda o que ela faz vai para o navegador; o resto só é lembrado. */
open class WebSettings internal constructor(private val dona: WebView) {
    enum class LayoutAlgorithm { NORMAL, SINGLE_COLUMN, NARROW_COLUMNS, TEXT_AUTOSIZING }
    enum class RenderPriority { NORMAL, HIGH, LOW }
    enum class PluginState { ON, ON_DEMAND, OFF }
    private var js = false; private var semImagem = false; private var carrega = true; private var ua: String? = null; private var cache = LOAD_DEFAULT; private var semRede = false
    internal val nome: String? get() = ua
    internal val imagens: Boolean get() = carrega && !semImagem
    var domStorageEnabled = false; var databaseEnabled = false; var useWideViewPort = false; var loadWithOverviewMode = false; var mixedContentMode = MIXED_CONTENT_NEVER_ALLOW
    var allowFileAccess = false; var allowContentAccess = true; var javaScriptCanOpenWindowsAutomatically = false; var mediaPlaybackRequiresUserGesture = true
    var builtInZoomControls = false; var displayZoomControls = true; var textZoom = 100; var defaultTextEncodingName: String = "UTF-8"; var offscreenPreRaster = false; var safeBrowsingEnabled = true
    var allowFileAccessFromFileURLs = false; var allowUniversalAccessFromFileURLs = false; var minimumFontSize = 8; var defaultFontSize = 16; var layoutAlgorithm: LayoutAlgorithm? = LayoutAlgorithm.NARROW_COLUMNS
    var blockNetworkLoads: Boolean get() = semRede; set(b) { semRede = b }
    var javaScriptEnabled: Boolean get() = js; set(b) { js = b; dona.ajustar { put("js", b) } }
    var blockNetworkImage: Boolean get() = semImagem; set(b) { semImagem = b; dona.ajustar { put("imagens", imagens) } }
    var loadsImagesAutomatically: Boolean get() = carrega; set(b) { carrega = b; dona.ajustar { put("imagens", imagens) } }
    var cacheMode: Int get() = cache; set(m) { cache = m; dona.ajustar { put("cache", m) } }
    var userAgentString: String
        get() = ua ?: getDefaultUserAgent(null)
        set(s) { @Suppress("UNNECESSARY_SAFE_CALL") ua = s?.ifEmpty { null }; dona.ajustar { put("nome", ua) } }
    fun setSupportZoom(b: Boolean) {}
    fun supportZoom() = true
    fun setSupportMultipleWindows(b: Boolean) {}
    fun supportMultipleWindows() = false
    fun setGeolocationEnabled(b: Boolean) {}
    fun setNeedInitialFocus(b: Boolean) {}
    fun setRenderPriority(p: RenderPriority?) {}
    fun setPluginState(p: PluginState?) {}
    fun setSaveFormData(b: Boolean) {}
    fun setAppCacheEnabled(b: Boolean) {}
    companion object {
        const val LOAD_DEFAULT = -1; const val LOAD_NORMAL = 0; const val LOAD_CACHE_ELSE_NETWORK = 1; const val LOAD_NO_CACHE = 2; const val LOAD_CACHE_ONLY = 3
        const val MIXED_CONTENT_ALWAYS_ALLOW = 0; const val MIXED_CONTENT_NEVER_ALLOW = 1; const val MIXED_CONTENT_COMPATIBILITY_MODE = 2
        @JvmStatic fun getDefaultUserAgent(c: Context?): String = Navegador.nome.ifEmpty { "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Estante/3" }
    }
}

/**
 * O WebView do Android, em cima do navegador que a Estante usa. Até o primeiro endereço ele só existe aqui, e nenhum navegador abre.
 * Os avisos chegam na linha principal; shouldInterceptRequest, fora dela, como no Android.
 */
open class WebView(c: Context?) : ViewGroup(c) {
    constructor(c: Context?, a: android.util.AttributeSet?) : this(c)
    constructor(c: Context?, a: android.util.AttributeSet?, e: Int) : this(c)
    private val meu = WebSettings(this)
    private val pag = Pagina(::chegou)
    private val linha = Handler(Looper.getMainLooper())
    private var cliente = WebViewClient(); private var chrome: WebChromeClient? = null
    private var aberta = false; private var morta = false
    private var url: String? = null; private var pedida: String? = null; private var titulo: String? = null; private var anda = 100; private var semLugar: String? = null
    private val scripts = LinkedHashMap<String, JsonObjectBuilder.() -> Unit>(); private val pontes = LinkedHashMap<String, Ponte>(); private var cabecalhos: List<CabDeOrigem> = emptyList()
    private var contaScript = 0

    /** Um objeto pelo qual a página manda recados. */
    internal class Ponte(val nome: String, val origens: List<String>, val mundo: String, val recebe: (texto: String, origem: String, principal: Boolean, quadro: String) -> Unit)
    internal class CabDeOrigem(val nome: String, val valor: String, val origens: List<String>)

    // ---- abrir
    private fun JsonObjectBuilder.origens(l: List<String>) = putJsonArray("origens") { l.forEach { add(it) } }
    private fun JsonObjectBuilder.quem() {
        fun muda(vararg n: String) = cliente.javaClass.methods.any { it.name in n && it.declaringClass != WebViewClient::class.java }
        put("intercepta", muda("shouldInterceptRequest")); put("navega", muda("shouldOverrideUrlLoading"))
    }
    private fun nomePara(u: String?) = u?.toHttpUrlOrNull()?.let { Confirmados.nome(it.host) } ?: meu.nome
    private fun garantir(para: String? = null) {
        check(!morta) { "WebView.destroy() has been called" }
        if (aberta) return
        aberta = true
        pag.abrir {
            put("nome", nomePara(para)); put("js", meu.javaScriptEnabled); put("imagens", meu.imagens); put("cache", meu.cacheMode); if (width > 0 && height > 0) { put("largura", width); put("altura", height) }; quem()
            putJsonArray("origem_cab") { cabecalhos.forEach { c -> addJsonObject { put("nome", c.nome); put("valor", c.valor); origens(c.origens) } } }
            putJsonArray("pontes") { pontes.values.forEach { p -> addJsonObject { ponte(p) } } }
            putJsonArray("scripts") { scripts.forEach { (n, b) -> addJsonObject { put("n", n); b() } } }
        }
    }
    private fun JsonObjectBuilder.ponte(p: Ponte) { put("nome", p.nome); origens(p.origens); if (p.mundo.isNotEmpty()) put("mundo", p.mundo) }
    internal fun ajustar(b: JsonObjectBuilder.() -> Unit) { if (aberta) pag.mandar("ajustar", b) }
    internal fun cabecalho(nome: String, valor: String?, origens: List<String>) {
        cabecalhos = cabecalhos.filterNot { it.nome.equals(nome, true) } + listOfNotNull(valor?.let { CabDeOrigem(nome, it, origens) })
        ajustar { putJsonArray("origem_cab") { cabecalhos.forEach { c -> addJsonObject { put("nome", c.nome); put("valor", c.valor); origens(c.origens) } } } }
    }
    internal fun script(js: String, origens: List<String>, mundo: String, fim: Boolean): () -> Unit {
        val n = "s${++contaScript}"; val b: JsonObjectBuilder.() -> Unit = { put("js", js); origens(origens); if (mundo.isNotEmpty()) put("mundo", mundo); put("fim", fim) }
        scripts[n] = b; if (aberta) pag.mandar("script") { put("n", n); b() }
        return { if (scripts.remove(n) != null && aberta) pag.mandar("tirar") { put("n", n) } }
    }
    internal fun ponte(p: Ponte) { require(p.nome !in pontes) { "jsObjectName ${p.nome} was already added." }; pontes[p.nome] = p; if (aberta) pag.mandar("ponte") { ponte(p) } }
    internal fun tirarPonte(n: String) { pontes.remove(n); if (aberta) pag.mandar("tirar") { put("n", "ponte:$n") } }
    internal fun recado(nome: String, quadro: String, dados: String) = pag.mandar("recado") { put("nome", nome); put("quadro", quadro); put("dados", dados) }
    internal fun executar(js: String, quadro: String?, veio: ((Boolean, String) -> Unit)?) {
        garantir()
        pag.perguntar("executar", { put("js", js); if (quadro != null) { put("quadro", quadro); put("certo", true) } }) { certo, m ->
            val t = Pagina.texto(m, "json") ?: "null"; if (veio != null) linha.post { veio(certo, t) } }
    }

    private fun carregar(u: String, b: JsonObjectBuilder.() -> Unit) {
        val novo = !aberta; garantir(u); if (!novo) nomePara(u).let { n -> if (n != meu.nome) ajustar { put("nome", n) } }
        pedida = u; anda = 10; semLugar = null; pag.mandar("carregar") { put("url", u); b() }
    }
    fun loadUrl(u: String) = loadUrl(u, emptyMap())
    fun loadUrl(u: String, cab: Map<String, String>) {
        if (u.startsWith("javascript:", true)) return executar(Uri.decode(u.substring(11)), null, null)
        carregar(u.trim()) { if (cab.isNotEmpty()) putJsonObject("cabecalhos") { cab.forEach { (k, v) -> put(k, v) } } }
    }
    fun postUrl(u: String, d: ByteArray) = carregar(u) { put("metodo", "POST"); put("envia", java.util.Base64.getEncoder().encodeToString(d)) }
    fun loadData(d: String, tipo: String?, letras: String?) = html(null, if (letras == "base64") java.util.Base64.getMimeDecoder().decode(d) else Uri.decode(d).toByteArray(), tipo)
    fun loadDataWithBaseURL(base: String?, d: String, tipo: String?, letras: String?, historico: String?) = html(base, d.toByteArray(), tipo)
    private fun html(base: String?, d: ByteArray, tipo: String?) {
        carregar(base?.ifEmpty { null } ?: "about:blank") { put("tipo", tipo?.ifEmpty { null } ?: "text/html"); corpo(d) }
        if (base?.toHttpUrlOrNull() == null) semLugar = base?.ifEmpty { null } ?: "about:blank"
    }
    fun evaluateJavascript(js: String, volta: ValueCallback<String>?) = executar(js, null, volta?.let { v -> { _, t -> v.onReceiveValue(t) } })
    fun stopLoading() { if (aberta && !morta) pag.mandar("parar") }
    fun reload() { if (aberta) pag.mandar("recarregar") }
    fun goBack() = goBackOrForward(-1)
    fun goForward() = goBackOrForward(1)
    fun goBackOrForward(n: Int) { if (aberta) pag.mandar("ir") { put("passos", n) } }
    private var historico = 0
    fun canGoBack() = historico > 1
    fun canGoForward() = false
    fun clearCache(b: Boolean) { if (aberta) pag.mandar("limpar_cache") }
    fun clearHistory() { historico = minOf(historico, 1) }
    fun clearFormData() {}
    fun clearSslPreferences() {}
    fun clearMatches() {}
    fun getUrl(): String? = url
    fun getOriginalUrl(): String? = pedida
    fun getTitle(): String? = titulo
    fun getProgress() = anda
    fun getContentHeight() = height
    fun getSettings(): WebSettings = meu
    fun getWebViewClient() = cliente
    fun setWebViewClient(c: WebViewClient) { cliente = c; ajustar { quem() } }
    fun getWebChromeClient() = chrome
    fun setWebChromeClient(c: WebChromeClient?) { chrome = c }
    fun setDownloadListener(l: DownloadListener?) {}
    fun setInitialScale(n: Int) {}
    fun setNetworkAvailable(b: Boolean) {}
    fun onPause() {}
    fun onResume() {}
    fun pauseTimers() {}
    fun resumeTimers() {}
    fun destroy() { morta = true; pag.fechar() }
    override fun layout(a: Int, b: Int, c: Int, d: Int) { val w = width; val h = height; super.layout(a, b, c, d); if ((w != width || h != height) && width > 0 && height > 0) ajustar { put("largura", width); put("altura", height) } }

    /** A foto do que a página mostra agora. */
    override fun draw(c: Canvas) {
        if (!aberta || morta) return
        val f = CompletableFuture<ByteArray>(); pag.perguntar("foto", {}) { certo, m -> val a = m.txt("arquivo"); f.complete(if (certo && a != null) Troca.pegar(a) else ByteArray(0)) }
        val b = Desenho.abrir(try { f.get(15, TimeUnit.SECONDS) } catch (_: java.util.concurrent.TimeoutException) { ByteArray(0) }, null) ?: return
        c.drawBitmap(b, 0f, 0f, null)
    }

    /** Os métodos marcados viram funções da página. Elas não devolvem valor: a página não pode ficar parada esperando a extensão. */
    fun addJavascriptInterface(o: Any, nome: String) {
        removeJavascriptInterface(nome)
        val ms = o.javaClass.methods.filter { it.isAnnotationPresent(JavascriptInterface::class.java) }.onEach { it.isAccessible = true }.groupBy { it.name }
        ms.values.flatten().firstOrNull { it.returnType != Void.TYPE }?.let { System.err.println("[pagina] $nome.${it.name} devolve um valor, e a página vai receber undefined") }
        val cabo = "estante_" + java.util.UUID.randomUUID().toString().take(8)
        ponte(Ponte(cabo, listOf("*"), "") { t, _, _, _ ->
            val x = estante.json.parseToJsonElement(t).jsonArray; val a = x.drop(1); val m = ms[x[0].jsonPrimitive.content]?.firstOrNull { it.parameterCount == a.size } ?: return@Ponte
            val v = m.parameterTypes.mapIndexed<Class<*>, Any?> { i, c -> val p = a[i] as? JsonPrimitive; when (c) {
                String::class.java -> if (p == null) a[i].toString() else p.contentOrNull; Integer.TYPE -> p?.doubleOrNull?.toInt() ?: 0; java.lang.Long.TYPE -> p?.doubleOrNull?.toLong() ?: 0L; java.lang.Double.TYPE -> p?.doubleOrNull ?: 0.0
                java.lang.Float.TYPE -> p?.doubleOrNull?.toFloat() ?: 0f; java.lang.Boolean.TYPE -> p?.booleanOrNull ?: false; else -> null } }
            Linhas.ja { m.invoke(o, *v.toTypedArray()) }
        })
        interfaces[nome] = cabo to script("(()=>{const p=globalThis.$cabo,o={};if(!p)return;delete globalThis.$cabo;" + ms.keys.joinToString("") { "o[${JsonPrimitive(it)}]=(...a)=>{p.postMessage(JSON.stringify([${JsonPrimitive(it)},...a.map(x=>x===undefined?null:x)]))};" } + "globalThis[${JsonPrimitive(nome)}]=o})()", listOf("*"), "", false)
    }
    private val interfaces = HashMap<String, Pair<String, () -> Unit>>()
    fun removeJavascriptInterface(nome: String) { interfaces.remove(nome)?.let { (cabo, tira) -> tira(); tirarPonte(cabo) } }

    // ---- o que a página conta
    private class Pediu(private val u: String, private val principal: Boolean, private val m: String, private val cab: Map<String, String>, private val foi: Boolean = false) : WebResourceRequest {
        override fun getUrl() = Uri.parse(u); override fun isForMainFrame() = principal; override fun isRedirect() = foi; override fun hasGesture() = false; override fun getMethod() = m; override fun getRequestHeaders() = cab
    }
    private class Erro(private val c: Int, private val d: String) : WebResourceError() { override fun getErrorCode() = c; override fun getDescription() = d }
    private fun cab(m: JsonObject) = (m["cabecalhos"] as? JsonObject)?.mapValues { it.value.jsonPrimitive.content }.orEmpty()

    private fun chegou(q: String, m: JsonObject) {
        Pedido.com(pag.pedido) {
            if (q == "pedido" && !m.sim("da_pagina")) interceptar(m)
            else linha.post { if (!morta) avisar(q, m) else if (q == "pedido") pag.mandar("responder") { put("n", m.txt("n")); put("aborta", true) } }
        }
    }
    private fun lugar(m: JsonObject): String { val u = m.txt("url").orEmpty(); return if (u.startsWith("data:")) semLugar ?: u else u }
    private fun avisar(q: String, m: JsonObject) {
        when (q) {
            "comecou" -> { url = lugar(m); titulo = url; anda = 10; historico++; chrome?.onProgressChanged(this, 10); cliente.onPageStarted(this, url, null); cliente.doUpdateVisitedHistory(this, url, false); cliente.onPageCommitVisible(this, url) }
            "terminou" -> { url = lugar(m); titulo = m.txt("titulo"); anda = 100; if (!titulo.isNullOrEmpty()) chrome?.onReceivedTitle(this, titulo); chrome?.onProgressChanged(this, 100); cliente.onPageFinished(this, url) }
            "andou" -> { url = lugar(m); historico++; cliente.doUpdateVisitedHistory(this, url, false) }
            "pedido" -> { // só chega aqui o que a página pediu para abrir no lugar dela
                val r = Pediu(m.txt("url")!!, true, m.txt("metodo") ?: "GET", cab(m), m.sim("redirecionou"))
                val levou = r.getMethod() == "GET" && try { cliente.shouldOverrideUrlLoading(this, r) } catch (e: Throwable) { e.printStackTrace(); true }
                if (levou) pag.mandar("responder") { put("n", m.txt("n")); put("aborta", true); put("levou", true) } else interceptar(m)
            }
            "erro" -> cliente.onReceivedError(this, Pediu(m.txt("url").orEmpty(), m.sim("principal"), "GET", emptyMap()), Erro(m["codigo"]?.jsonPrimitive?.int ?: -1, "net::" + m.txt("frase").orEmpty()))
            "http" -> { val f = m.txt("frase")?.filter { it.code in 32..126 }?.trim()?.ifEmpty { null } ?: "Error"; cliente.onReceivedHttpError(this, Pediu(m.txt("url").orEmpty(), m.sim("principal"), "GET", emptyMap()), WebResourceResponse(m.txt("tipo"), null, m["codigo"]!!.jsonPrimitive.int.coerceIn(400, 599), f, cab(m), null)) }
            "recado" -> pontes[m.txt("nome")]?.recebe?.invoke(Pagina.texto(m, "dados").orEmpty(), m.txt("origem") ?: "null", m.sim("principal"), m.txt("quadro").orEmpty())
            "console" -> chrome?.onConsoleMessage(ConsoleMessage(m.txt("texto"), m.txt("de"), m["linha"]?.jsonPrimitive?.int ?: 0, when (m.txt("nivel")) { "error", "assert" -> ConsoleMessage.MessageLevel.ERROR; "warning" -> ConsoleMessage.MessageLevel.WARNING; "debug" -> ConsoleMessage.MessageLevel.DEBUG; else -> ConsoleMessage.MessageLevel.LOG }))
            "caiu" -> { morta = true; cliente.onRenderProcessGone(this, object : RenderProcessGoneDetail() { override fun didCrash() = m.sim("travou") }) }
        }
    }
    private fun interceptar(m: JsonObject) = Linhas.ja {
        var foi = false
        try {
            val r = cliente.shouldInterceptRequest(this, Pediu(m.txt("url")!!, m.sim("principal"), m.txt("metodo") ?: "GET", cab(m), m.sim("redirecionou")))
            if (r == null) { foi = true; pag.mandar("responder") { put("n", m.txt("n")); put("segue", true) } }
            else {
                val d = r.getData()?.use { it.readNBytes(MAXIMO) }
                if (d != null) { foi = true; pag.mandar("responder") { put("n", m.txt("n")); put("codigo", r.getStatusCode()); put("frase", r.getReasonPhrase()); put("tipo", r.getMimeType()); put("letras", r.getEncoding()); r.getResponseHeaders()?.let { h -> putJsonObject("cabecalhos") { h.forEach { (k, v) -> put(k, v) } } }; corpo(d) } }
            }
        } finally { if (!foi) pag.mandar("responder") { put("n", m.txt("n")); put("aborta", true) } }
    }

    companion object {
        private const val MAXIMO = 64 shl 20
        @JvmStatic fun getCurrentWebViewPackage(): PackageInfo? = Navegador.versao.ifEmpty { null }?.let { v -> PackageInfo().apply { packageName = "estante.navegador"; versionName = v } }
        /** Onde as extensões procuram org.chromium.support_lib_glue. */
        @JvmStatic fun getWebViewClassLoader(): ClassLoader = WebView::class.java.classLoader
        @JvmStatic fun setWebContentsDebuggingEnabled(b: Boolean) {}
        @JvmStatic fun setDataDirectorySuffix(s: String) {}
        @JvmStatic fun clearClientCertPreferences(r: Runnable?) { r?.run() }
    }
}
fun interface DownloadListener { fun onDownloadStart(u: String?, ua: String?, d: String?, t: String?, n: Long) }

/** Os cookies da rede do motor, que são os mesmos das páginas. */
class CookieManager private constructor() {
    fun getCookie(url: String?): String? = url?.toHttpUrlOrNull()?.let { u -> Biscoitos.loadForRequest(u).joinToString("; ") { "${it.name}=${it.value}" } }?.ifEmpty { null }
    fun setCookie(url: String?, v: String?) { val u = lugar(url) ?: return; Cookie.parse(u, v ?: return)?.let { Biscoitos.saveFromResponse(u, listOf(it)) } }
    fun setCookie(url: String?, v: String?, c: ValueCallback<Boolean>?) { val u = lugar(url); val b = u != null && v != null && Cookie.parse(u, v) != null; setCookie(url, v); c?.let { Handler(Looper.getMainLooper()).post { it.onReceiveValue(b) } } }
    private fun lugar(u: String?) = u?.let { it.toHttpUrlOrNull() ?: "https://${it.trimStart('.')}/".toHttpUrlOrNull() }
    fun setAcceptCookie(b: Boolean) {}
    fun acceptCookie() = true
    fun setAcceptThirdPartyCookies(v: WebView?, b: Boolean) {}
    fun acceptThirdPartyCookies(v: WebView?) = true
    fun hasCookies() = Biscoitos.tem
    fun flush() {}
    fun removeAllCookies(c: ValueCallback<Boolean>?) { val b = Biscoitos.tem; Biscoitos.limpar(); c?.let { Handler(Looper.getMainLooper()).post { it.onReceiveValue(b) } } }
    fun removeAllCookie() = Biscoitos.limpar()
    fun removeSessionCookies(c: ValueCallback<Boolean>?) { Biscoitos.limparDaVez(); c?.let { Handler(Looper.getMainLooper()).post { it.onReceiveValue(true) } } }
    companion object { private val eu = CookieManager(); @JvmStatic fun getInstance() = eu }
}

object URLUtil {
    @JvmStatic fun isHttpUrl(u: String?) = u?.startsWith("http://", true) == true
    @JvmStatic fun isHttpsUrl(u: String?) = u?.startsWith("https://", true) == true
    @JvmStatic fun isNetworkUrl(u: String?) = isHttpUrl(u) || isHttpsUrl(u)
    @JvmStatic fun isAboutUrl(u: String?) = u?.startsWith("about:") == true
    @JvmStatic fun isDataUrl(u: String?) = u?.startsWith("data:") == true
    @JvmStatic fun isJavaScriptUrl(u: String?) = u?.startsWith("javascript:") == true
    @JvmStatic fun isFileUrl(u: String?) = u?.startsWith("file:") == true
    @JvmStatic fun isContentUrl(u: String?) = u?.startsWith("content:") == true
    @JvmStatic fun isValidUrl(u: String?) = !u.isNullOrEmpty() && (isNetworkUrl(u) || isAboutUrl(u) || isDataUrl(u) || isJavaScriptUrl(u) || isFileUrl(u) || isContentUrl(u))
}
object MimeTypeMap {
    @JvmStatic fun getSingleton() = this
    @JvmStatic fun getFileExtensionFromUrl(u: String?): String = u.orEmpty().substringBefore('#').substringBefore('?').substringAfterLast('/').substringAfterLast('.', "")
    fun getMimeTypeFromExtension(e: String?): String? = when (e?.lowercase()) { "webp" -> "image/webp"; "avif" -> "image/avif"; "js", "mjs" -> "text/javascript"; "css" -> "text/css"; else -> java.net.URLConnection.guessContentTypeFromName("a.$e") }
}
