package eu.kanade.tachiyomi.network

import android.content.Context
import estante.Conversa
import estante.Linhas
import estante.Navegador
import estante.PrecisaDaPessoa
import estante.Soquetes
import eu.kanade.tachiyomi.network.interceptor.UncaughtExceptionInterceptor
import eu.kanade.tachiyomi.network.interceptor.UserAgentInterceptor
import kotlinx.serialization.json.*
import okhttp3.Cache
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.Dispatcher
import okhttp3.HttpUrl
import estante.Pedido
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import java.io.File
import kotlin.time.Duration.Companion.minutes
import kotlin.time.Duration.Companion.seconds

/** A rede que as extensões recebem. O nome da classe faz parte do contrato delas. */
class NetworkHelper(context: Context) {
    val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .cookieJar(Biscoitos)
            .dispatcher(Dispatcher(Linhas.rede)) // as linhas que levam junto o pedido da Estante
            .socketFactory(Soquetes)
            .connectTimeout(30.seconds).readTimeout(30.seconds).callTimeout(2.minutes)
            .cache(Cache(File(context.getCacheDir(), "rede"), 5L * 1024 * 1024))
            .addInterceptor(UncaughtExceptionInterceptor())
            .addInterceptor { c -> Pedido.atual().let { p -> if (p == null) c.proceed(c.request()) else p.chama(c.call()) { c.proceed(c.request()) } } }
            .addInterceptor(::titulo)
            .addInterceptor(UserAgentInterceptor(::defaultUserAgentProvider))
            .addInterceptor(CloudflareInterceptor())
            .addNetworkInterceptor(::origem)
            .addNetworkInterceptor(::anotar)
            .build()
    }
    /** Um envio diz de que site veio, como em todo navegador: sem isso, muitos sites o tomam por um envio de outro lugar e recusam. */
    private fun origem(c: Interceptor.Chain): Response {
        val q = c.request(); val de = q.header("Referer")?.let { SITE.find(it)?.value }
        return c.proceed(if (q.method in ENVIOS && de != null && q.header("Origin") == null) q.newBuilder().header("Origin", de).build() else q)
    }
    /** Cada resposta de um site, com os redirecionamentos: só o que ajuda a entender uma falha, nunca cookies nem o que vai depois do "?". */
    private fun anotar(c: Interceptor.Chain): Response {
        val q = c.request(); val p = Pedido.atual()
        fun onde(b: JsonObjectBuilder) { b.put("metodo", q.method); b.put("site", q.url.host); b.put("caminho", q.url.encodedPath.take(200)) }
        val r = try { c.proceed(q) } catch (e: java.io.IOException) { p?.andou { onde(this); put("erro", e.javaClass.simpleName) }; throw e }
        p?.andou {
            onde(this); put("codigo", r.code); r.header("Content-Type")?.let { put("tipo", it.substringBefore(';').take(60)) }; r.header("Server")?.let { put("servidor", it.take(40)) }
            (r.header("cf-mitigated") ?: r.header("x-amzn-waf-action"))?.let { put("barreira", it.take(40)) }; r.header("Location")?.let { l -> put("para", q.url.resolve(l)?.run { host + encodedPath }?.take(200)) }
        }
        return r
    }
    /** O título da última página que veio: ajuda a entender falhas no diagnóstico. */
    private fun titulo(c: Interceptor.Chain): Response {
        val r = c.proceed(c.request()); val p = Pedido.atual()
        if (p != null && r.header("Content-Type")?.startsWith("text/html") == true) runCatching {
            TITULO.find(r.peekBody(32L shl 10).string())?.let { t -> p.andou { put("site", r.request.url.host); put("titulo", t.groupValues[1].replace(Regex("\\s+"), " ").trim().take(100)) } }
        }
        return r
    }
    @Deprecated("igual ao client") @Suppress("unused")
    val cloudflareClient: OkHttpClient get() = client
    /** As extensões são escritas para o site de celular, que é o que o Mihon pede. O nome pede o mesmo e continua dizendo quem é: Estante. */
    fun defaultUserAgentProvider() = "Mozilla/5.0 (Linux; Android 10; K) Mobile Estante/3"
}

/** Só reconhece a verificação do site e avisa: quem responde a ela é a pessoa, na janela que a Estante abre. (O nome é exigido pelas extensões.) */
class CloudflareInterceptor : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val q = chain.request()
        // o site que a pessoa confirmou espera o mesmo nome que a janela usou
        val r = chain.proceed(Confirmados.nome(q.url.host)?.let { q.newBuilder().header("User-Agent", it).build() } ?: q)
        // o navegador passa sozinho pela do AWS, mas quem abre o navegador é a pessoa
        val pediu = r.header("cf-mitigated") == "challenge" || r.header("x-amzn-waf-action") != null ||
            (r.code in listOf(403, 503) && r.header("Server")?.startsWith("ddos-guard", true) == true) ||
            (r.code in listOf(403, 429, 503) && r.header("Content-Type")?.startsWith("text/html") == true && runCatching { OUTRAS.containsMatchIn(r.peekBody(48L shl 10).string()) }.getOrDefault(false))
        if (pediu) { r.close(); throw PrecisaDaPessoa(if (q.method == "GET") q.url.newBuilder().fragment(null).build().toString() else q.header("Referer")?.takeIf { it.startsWith("https://") } ?: q.url.resolve("/").toString()) }
        return r
    }
}

/**
 * Os cookies das extensões, os mesmos para os pedidos delas e para as páginas. Quem guarda no disco (protegidos pelo Windows) é a Estante:
 * ela manda os que tem quando o motor liga, e cada mudança daqui é avisada a ela.
 */
object Biscoitos : CookieJar {
    private val l = ArrayList<Cookie>()
    private fun igual(a: Cookie, b: Cookie) = a.name == b.name && a.domain == b.domain && a.path == b.path && a.hostOnly == b.hostOnly
    val tem: Boolean @Synchronized get() = l.isNotEmpty()
    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) = mudar(cookies, emptyList(), true)
    @Synchronized override fun loadForRequest(url: HttpUrl): List<Cookie> { val agora = System.currentTimeMillis(); l.removeAll { it.expiresAt <= agora }; return l.filter { it.matches(url) } }
    @Synchronized fun limpar() = mudar(emptyList(), l.toList(), true)
    @Synchronized fun limparDaVez() = mudar(emptyList(), l.filter { !it.persistent }, true)
    fun tirar(x: Collection<Cookie>) = mudar(emptyList(), x, true)
    @Synchronized private fun mudar(por: List<Cookie>, tirar: Collection<Cookie>, avisa: Boolean) {
        val novos = ArrayList<Cookie>(); val fora = ArrayList<Cookie>()
        for (c in tirar) if (l.removeAll { igual(it, c) }) fora += c
        for (c in por) {
            val velho = l.firstOrNull { igual(it, c) }
            if (velho == c) continue
            if (velho != null) l.remove(velho)
            if (c.expiresAt > System.currentTimeMillis()) { if (l.size < 2000) { l.add(c); novos += c } } else if (velho != null) fora += c
        }
        if (avisa && Navegador.conhecida && (novos.isNotEmpty() || fora.isNotEmpty())) Conversa.mandar { putJsonObject("biscoitos") {
            putJsonArray("por") { novos.forEach { c -> addJsonObject { put("nome", c.name); put("valor", c.value); put("dominio", dominio(c)); put("caminho", c.path); put("ate", if (c.persistent) JsonPrimitive(c.expiresAt / 1000.0) else JsonNull)
                put("seguro", c.secure); put("so_http", c.httpOnly); put("mesmo", listOf("Strict", "Lax", "None").firstOrNull { it.equals(c.sameSite, true) }) } } }
            putJsonArray("tirar") { fora.forEach { c -> addJsonArray { add(c.name); add(dominio(c)); add(c.path) } } }
        } }
    }
    private fun dominio(c: Cookie) = if (c.hostOnly) c.domain else "." + c.domain
    /** O que mudou nas páginas, ou o que estava guardado. Não volta para a Estante. */
    fun chegou(m: JsonObject) {
        fun um(nome: String, valor: String, d: String, caminho: String, b: Cookie.Builder.() -> Unit) = runCatching { Cookie.Builder().name(nome).value(valor).path(caminho).run { if (d.startsWith(".")) domain(d.drop(1)) else hostOnlyDomain(d) }.apply(b).build() }.getOrNull()
        fun t(e: JsonElement?) = e?.jsonPrimitive?.contentOrNull.orEmpty()
        val por = (m["por"] as? JsonArray).orEmpty().map { it.jsonObject }.mapNotNull { c -> um(t(c["nome"]), t(c["valor"]), t(c["dominio"]), t(c["caminho"]).ifEmpty { "/" }) {
            c["ate"]?.jsonPrimitive?.doubleOrNull?.let { expiresAt((it * 1000).toLong()) }; if (c["seguro"]?.jsonPrimitive?.booleanOrNull == true) secure(); if (c["so_http"]?.jsonPrimitive?.booleanOrNull == true) httpOnly(); t(c["mesmo"]).ifEmpty { null }?.let { sameSite(it) } } }
        val tirar = (m["tirar"] as? JsonArray).orEmpty().map { it.jsonArray }.mapNotNull { um(t(it[0]), "", t(it[1]), t(it[2])) {} }
        mudar(por, tirar, false)
    }
}

/** O que a pessoa confirmou na janela visível do WebView (User-Agent e passes por host/extensão). A Estante guarda via DPAPI e manda; daqui nada é gravado. */
object Confirmados {
    private class Um(val nome: String, val passes: List<Cookie>, val hosts: List<String>)
    private val l = HashMap<String, Um>()
    private val agentesHost = HashMap<String, String>()
    @Synchronized fun por(pacote: String, nome: String, passes: List<Cookie>, hosts: List<String>) {
        l.remove(pacote)?.let { Biscoitos.tirar(it.passes) }
        if (passes.isNotEmpty() || hosts.isNotEmpty()) l[pacote] = Um(nome, passes, hosts)
        if (passes.isEmpty()) return
        Biscoitos.saveFromResponse(HttpUrl.Builder().scheme("https").host(passes[0].domain).build(), passes)
    }
    @Synchronized fun agentes(m: JsonObject) {
        agentesHost.clear()
        for ((k, v) in m) {
            val h = k.lowercase().removePrefix(".").removePrefix("www.")
            val ua = v.jsonPrimitive.contentOrNull.orEmpty()
            if (h.isNotEmpty() && ua.isNotEmpty()) agentesHost[h] = ua
        }
    }
    @Synchronized fun nome(host: String): String? {
        val h = host.lowercase()
        agentesHost.entries.firstOrNull { (d, _) -> h == d || h.endsWith(".$d") }?.value?.let { return it }
        return l.values.firstOrNull { u -> u.passes.any { h == it.domain || !it.hostOnly && h.endsWith("." + it.domain) } || u.hosts.any { h == it || h.endsWith(".$it") } }?.nome
    }
}
/** As páginas de verificação de outros serviços: Bunny, Sucuri, DataDome, PerimeterX, Imperva, AWS e Vercel. Só para reconhecer e oferecer o WebView visível. */
private val OUTRAS = Regex("Establishing a secure connection|/\\.bunny-shield/|sucuri_cloudproxy|captcha-delivery\\.com|px-captcha|_Incapsula_Resource|awsWafCookieDomainList|\\.awswaf\\.com/|Vercel Security Checkpoint", RegexOption.IGNORE_CASE)
private val ENVIOS = listOf("POST", "PUT", "PATCH", "DELETE")
private val SITE = Regex("^https?://[^/?#]+")
private val TITULO = Regex("<title[^>]*>([^<]{1,300})", RegexOption.IGNORE_CASE)
