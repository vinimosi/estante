@file:Suppress("DEPRECATION")
package estante

import android.app.Application
import android.content.Context
import android.content.Preferencias
import android.widget.EditText
import androidx.preference.EditTextPreference
import androidx.preference.ListPreference
import androidx.preference.MultiSelectListPreference
import androidx.preference.Preference
import androidx.preference.PreferenceScreen
import androidx.preference.TwoStatePreference
import eu.kanade.tachiyomi.network.Biscoitos
import eu.kanade.tachiyomi.network.Confirmados
import eu.kanade.tachiyomi.network.HttpException
import eu.kanade.tachiyomi.network.NetworkHelper
import eu.kanade.tachiyomi.source.ConfigurableSource
import eu.kanade.tachiyomi.source.Source
import eu.kanade.tachiyomi.source.SourceFactory
import eu.kanade.tachiyomi.source.model.MangasPage
import eu.kanade.tachiyomi.source.model.Page
import eu.kanade.tachiyomi.source.model.SChapter
import eu.kanade.tachiyomi.source.model.SManga
import eu.kanade.tachiyomi.source.online.HttpSource
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.withContext
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.*
import kotlinx.serialization.protobuf.ProtoBuf
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.addSingleton
import okhttp3.Cookie
import java.io.File
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap
import kotlin.system.exitProcess

class PrecisaDaPessoa(val site: String) : IOException("o site pediu uma verificação")
class NaoConheco(m: String) : Exception(m)

private class Carregada(val p: Pacote, val classes: Carregador, val fontes: List<Source>)
private val pacotes = ConcurrentHashMap<String, Carregada>()
private val fontes = ConcurrentHashMap<String, Source>()
private val andando = ConcurrentHashMap<Long, Job>()
private val libs = listOf("1.6")
private lateinit var troca: File
private const val IMAGEM_MAXIMA = 100L shl 20

private fun JsonObject.t(k: String) = (this[k] as? JsonPrimitive)?.contentOrNull
private fun JsonObject.n(k: String) = (this[k] as? JsonPrimitive)?.intOrNull
private fun fonte(d: JsonObject) = fontes[d.t("fonte")] ?: throw NaoConheco("fonte desligada")
/** Um campo que a extensão deixou de preencher vira ausência, e não erro. */
private fun <T> ou(f: () -> T): T? = try { f() } catch (_: UninitializedPropertyAccessException) { null }

fun main(a: Array<String>) {
    Conversa.preparar()
    troca = File(a[0]).canonicalFile; Troca.pasta = troca
    Context.cache = File(troca, "cache").apply { mkdirs() }
    val app = Application()
    Injekt.addSingleton<Application>(app); Injekt.addSingleton<Context>(app); Injekt.addSingleton(NetworkHelper(app)); Injekt.addSingleton<Json>(jsonDasExtensoes); Injekt.addSingleton<ProtoBuf>(ProtoBuf)
    Preferencias.avisar = { nome, m -> Conversa.mandar { put("preferencias", nome); put("valores", mapa(m)) } }
    Conversa.mandar { putJsonObject("ola") { put("protocolo", PROTOCOLO); put("motor", VERSAO); put("paginas", true); putJsonArray("libs") { libs.forEach { add(it) } } } }
    while (true) {
        val m = try { Conversa.ler() } catch (e: Throwable) { System.err.println("mensagem ilegível: $e"); exitProcess(3) } ?: exitProcess(0)
        when {
            "tunel" in m -> Tuneis.chegou(m)
            "pagina" in m -> aguentar { Pagina.chegou(m) }
            "biscoitos" in m -> aguentar { Biscoitos.chegou(m["biscoitos"]!!.jsonObject) }
            "agentes" in m -> aguentar { Confirmados.agentes(m["agentes"]!!.jsonObject) }
            "imagem" in m -> aguentar { Desenho.chegou(m) }
            "navegador" in m -> m["navegador"]!!.jsonObject.let { Navegador.nome = it.t("nome").orEmpty(); Navegador.versao = it.t("versao").orEmpty(); Navegador.conhecida = true }
            "cancela" in m -> andando[m["cancela"]!!.jsonPrimitive.long]?.cancel()
            else -> {
                val id = m["id"]!!.jsonPrimitive.long
                val j = todos.launch(start = CoroutineStart.LAZY) { responder(id, m) }
                andando[id] = j; j.invokeOnCompletion { andando.remove(id) }; j.start()
            }
        }
    }
}

/** Uma resposta estragada é problema de quem a esperava, e não do motor inteiro. Só o tipo do erro vai para o registro: o texto poderia trazer um cookie. */
private fun aguentar(f: () -> Unit) { try { f() } catch (e: Exception) { System.err.println("resposta estragada da Estante: ${e.javaClass.simpleName}") } }
private val todos = CoroutineScope(SupervisorJob() + Dispatchers.IO)
/** Quanto uma extensão tem para parar depois de largada. Uma que ficou presa num laço gastaria o processador para sempre. */
private const val TEIMOSA = 25_000L

private suspend fun responder(id: Long, m: JsonObject) {
    val p = Pedido(id); p.job = currentCoroutineContext()[Job]; Pedido.ativos[id] = p
    // corre à parte: uma extensão que não larga a linha quando o prazo vence não segura a resposta, nem derruba as outras que dividem o motor
    val faz = todos.async(p.elemento()) { fazer(m.t("faz")!!, m["dados"] as? JsonObject ?: JsonObject(emptyMap())) }
    try {
        val r = withTimeout(m["prazo_ms"]?.jsonPrimitive?.longOrNull ?: 30_000) { faz.await() }
        // veio, mas vazio: quase sempre o site mudou de lugar ou de cara, e a prova diz qual dos dois
        val vazio = (r as? JsonArray ?: (r as? JsonObject)?.get("obras") as? JsonArray)?.isEmpty() == true
        Conversa.mandar { put("id", id); put("fim", r); if (vazio) put("prova", prova(null, p)) }
    } catch (e: Throwable) {
        var (c, d) = motivo(e)
        // a página não pôde fazer a parte dela, e por isso a extensão falhou
        p.fim?.let { c = it.first; d = it.second } ?: p.nota?.let { if (c in listOf("extensao", "prazo", "cancelado", "incompativel")) { c = it.first; d = it.second } }
        if (c == "extensao" || c == "incompativel") { System.err.println("[pedido $id] "); e.printStackTrace() }
        Conversa.mandar { put("id", id); putJsonObject("falha") { put("codigo", c); put("detalhe", d.take(if (c == "verificacao") 2000 else 400)); put("prova", prova(e, p, onde(m))) } }
        if (e is OutOfMemoryError) exitProcess(4)
    } finally {
        Pedido.ativos.remove(id)
        if (!faz.isCompleted) {
            p.largar(); faz.cancel()
            todos.launch { delay(TEIMOSA); if (!faz.isCompleted) { System.err.println("[pedido $id] a extensão não parou"); exitProcess(5) } }
        }
    }
}

/** O erro de verdade, a parte da extensão em que ele nasceu e o que os sites responderam antes dele. */
private fun prova(e: Throwable?, p: Pedido, endereco: String? = null) = buildJsonObject {
    putJsonArray("passos") { p.andados().forEach { add(it) } }
    endereco?.let { put("endereco", it.take(2000)) }
    val l = generateSequence(e ?: return@buildJsonObject) { it.cause.takeIf { c -> c !== it } }.take(12).toList(); val raiz = l.last()
    put("erro", raiz.javaClass.name.substringAfterLast('.')); raiz.message?.let { put("disse", it.take(300)) }
    l.asReversed().firstNotNullOfOrNull { x -> x.stackTrace.firstOrNull { it.classLoaderName?.startsWith("eu.kanade.") == true } }?.let { put("onde", it.className.substringAfterLast('.') + "." + it.methodName) }
}

/** A página do site em que a pessoa resolveria isto: a da obra ou a do capítulo. */
private fun onde(m: JsonObject): String? = runCatching {
    val d = m["dados"]!!.jsonObject; val f = fonte(d) as HttpSource
    when (m.t("faz")) { "obra" -> f.getMangaUrl(obra(d["obra"]!!.jsonObject)); "paginas" -> f.getChapterUrl(capitulo(d["capitulo"]!!.jsonObject)); else -> null }
}.getOrNull()

private fun motivo(e: Throwable): Pair<String, String> {
    val l = generateSequence(e) { it.cause.takeIf { c -> c !== it } }.take(12).toList()
    l.firstNotNullOfOrNull { it as? PrecisaDaPessoa }?.let { return "verificacao" to it.site }
    if (e is TimeoutCancellationException) return "prazo" to "demorou demais"
    if (e is kotlinx.coroutines.CancellationException) return "cancelado" to ""
    l.firstNotNullOfOrNull { it as? HttpException }?.let { return (if (it.code == 429) "limite" else "http") to it.code.toString() }
    // a extensão quis abrir uma tela do Android, e aqui não há
    if (l.any { it is android.view.WindowManager.BadTokenException }) return "incompativel" to "precisa mostrar uma tela do Android"
    l.firstOrNull { it is LinkageError || it is ClassNotFoundException }?.let { return "incompativel" to it.toString() }
    l.firstNotNullOfOrNull { it as? Recusado }?.let { return "recusado" to it.message!! }
    l.firstNotNullOfOrNull { it as? NaoConheco }?.let { return "desligada" to it.message!! }
    l.firstOrNull { it is java.net.SocketException || it is java.net.UnknownHostException || it is java.net.SocketTimeoutException || it is java.io.InterruptedIOException || it is javax.net.ssl.SSLException }
        ?.let { return "rede" to it.toString() }
    return "extensao" to (e.message ?: e.javaClass.simpleName)
}

private suspend fun fazer(o: String, d: JsonObject): JsonElement = when (o) {
    "verificar" -> runInterruptible { Pacote(File(d.t("arquivo")!!)).json() }
    "carregar" -> runInterruptible { carregar(d) }
    "descarregar" -> { pacotes.remove(d.t("pacote"))?.let { c -> c.fontes.forEach { fontes.remove(it.id.toString()) }; c.classes.close() }; JsonPrimitive(true) }
    "populares" -> fonte(d).getPopularManga(d.n("pagina") ?: 1).json()
    "recentes" -> fonte(d).getLatestUpdates(d.n("pagina") ?: 1).json()
    "buscar" -> fonte(d).let { it.getSearchManga(d.n("pagina") ?: 1, d.t("texto").orEmpty(), it.getFilterList()).json() }
    "obra" -> {
        val f = fonte(d); val base = obra(d["obra"]!!.jsonObject)
        val u = f.getMangaUpdate(base, (d["capitulos"] as? JsonArray)?.map { capitulo(it.jsonObject) }.orEmpty(), true, true)
        val g = u.manga.invoke(); val cs = u.chapters.invoke()
        if (ou { g.url } == null) g.url = base.url
        if (ou { g.title } == null) g.title = ou { base.title }.orEmpty()
        buildJsonObject {
            put("obra", g.json()); put("endereco", (f as? HttpSource)?.let { runCatching { it.getMangaUrl(g) }.getOrNull() })
            putJsonArray("capitulos") { cs.forEach { c -> add(JsonObject(c.json() + ("endereco" to JsonPrimitive((f as? HttpSource)?.let { runCatching { it.getChapterUrl(c) }.getOrNull() })))) } }
        }
    }
    "paginas" -> buildJsonArray { fonte(d).getPageList(capitulo(d["capitulo"]!!.jsonObject)).forEach { p -> addJsonObject { put("url", p.url); put("imagem", p.imageUrl) } } }
    "imagem" -> imagem(d)
    "campos" -> campos(d)
    // o site da fonte: algumas deixam a pessoa trocar o endereço nos ajustes
    "endereco" -> JsonPrimitive((fonte(d) as? HttpSource)?.let { runInterruptible { it.baseUrl } })
    "confirmado" -> confirmado(d)
    "preencher" -> preencher(d)
    "medir" -> { System.gc(); Runtime.getRuntime().let { r -> buildJsonObject { put("usada", r.totalMemory() - r.freeMemory()); put("reservada", r.totalMemory()); put("pacotes", pacotes.size); put("fontes", fontes.size) } } }
    else -> throw NaoConheco("pedido desconhecido: $o")
}

private fun carregar(d: JsonObject): JsonElement {
    val p = Pacote(File(d.t("arquivo")!!))
    // a chave é conferida de novo aqui, no mesmo arquivo que vai rodar
    if (d.t("chave") !in p.chaves) throw Recusado("a assinatura não é a do repositório")
    if (p.lib !in libs) throw Recusado("feita para a versão ${p.lib} do contrato; a Estante usa ${libs.joinToString()}")
    if (p.classes.isEmpty()) throw Recusado("pacote sem fontes")
    if (pacotes.containsKey(p.pacote)) throw Recusado("já está carregada")
    (d["preferencias"] as? JsonObject)?.forEach { (nome, v) -> Preferencias.de(nome).encher(desfazer(v.jsonObject)) }
    val cl = Carregador(p.pacote, p.arq, Conversa::class.java.classLoader)
    try {
        val fs = p.classes.flatMap { c -> when (val x = Class.forName(c, true, cl).getDeclaredConstructor().newInstance()) { is Source -> listOf(x); is SourceFactory -> x.createSources(); else -> throw Recusado("classe que não é uma fonte") } }
        if (fs.any { fontes.containsKey(it.id.toString()) }) throw Recusado("outra extensão já tem esta fonte")
        val r = buildJsonArray { fs.forEach { f -> addJsonObject {
            put("id", f.id.toString()); put("nome", f.name); put("idioma", f.lang); put("recentes", f.supportsLatest); put("campos", f is ConfigurableSource)
            put("endereco", (f as? HttpSource)?.let { runCatching { it.baseUrl }.getOrNull() })
        } } }
        fs.forEach { fontes[it.id.toString()] = it }
        pacotes[p.pacote] = Carregada(p, cl, fs)
        return r
    } catch (e: Throwable) { cl.close(); throw (if (e is java.lang.reflect.InvocationTargetException) e.targetException else e) }
}

private fun confirmado(d: JsonObject): JsonElement {
    val passes = (d["passes"] as? JsonArray).orEmpty().map { it.jsonObject }.mapNotNull { p -> runCatching {
        val dom = p.t("dominio")!!
        Cookie.Builder().name(p.t("nome")!!).value(p.t("valor")!!).path(p.t("caminho") ?: "/").expiresAt((p["ate"]!!.jsonPrimitive.double * 1000).toLong())
            .run { if (dom.startsWith(".")) domain(dom.drop(1)) else hostOnlyDomain(dom) }.build()
    }.getOrNull() }
    Confirmados.por(d.t("pacote")!!, d.t("nome").orEmpty(), passes, (d["hosts"] as? JsonArray).orEmpty().mapNotNull { it.jsonPrimitive.contentOrNull?.takeIf { h -> '.' in h } })
    return JsonPrimitive(true)
}

private suspend fun imagem(d: JsonObject): JsonElement {
    val f = fonte(d) as? HttpSource ?: throw NaoConheco("fonte sem imagens")
    val nome = d.t("nome")!!
    if (!Regex("[a-z0-9]{1,40}").matches(nome)) throw Recusado("nome de arquivo")
    val p = Page(0, d.t("url").orEmpty(), d.t("imagem"))
    if (p.imageUrl.isNullOrEmpty()) p.imageUrl = f.getImageUrl(p)
    val arq = File(troca, nome)
    return f.getImage(p).use { r -> runInterruptible {
        var t = 0L
        arq.outputStream().use { o -> r.body.byteStream().use { i -> val b = ByteArray(1 shl 16); while (true) { val n = i.read(b); if (n < 0) break; t += n; if (t > IMAGEM_MAXIMA) { o.close(); arq.delete(); throw Recusado("imagem grande demais") }; o.write(b, 0, n) } } }
        // a extensão pode ter trocado o corpo (juntou páginas, desenhou um texto): vale o tamanho dele, e não o que o site anunciou
        val espera = r.body.contentLength()
        if (espera >= 0 && espera != t) { arq.delete(); throw java.net.SocketException("a imagem chegou pela metade") }
        buildJsonObject { put("arquivo", nome); put("bytes", t); put("tipo", r.header("Content-Type")) }
    } }
}

private fun tela(d: JsonObject): Pair<ConfigurableSource, PreferenceScreen> {
    val f = fonte(d) as? ConfigurableSource ?: throw NaoConheco("fonte sem ajustes")
    return f to PreferenceScreen(Application()).also { f.setupPreferenceScreen(it) }
}
private fun guardadas(f: ConfigurableSource) = Preferencias.de("source_${f.id}")

private fun campos(d: JsonObject): JsonElement {
    val (f, s) = tela(d); val g = guardadas(f).getAll()
    return buildJsonArray { for (p in s.itens) { val k = p.getKey() ?: continue; if (!p.visivel) continue; addJsonObject {
        put("chave", k); put("titulo", p.getTitle()?.toString()); put("resumo", p.getSummary()?.toString()); put("ligado", p.ligada)
        val v = g[k] ?: p.padrao
        fun opcoes(e: Array<CharSequence>?, x: Array<CharSequence>?) = putJsonArray("opcoes") { x.orEmpty().forEachIndexed { i, y -> addJsonArray { add(y.toString()); add(e?.getOrNull(i)?.toString() ?: y.toString()) } } }
        when (p) {
            is EditTextPreference -> {
                val c = EditText(); runCatching { p.campo?.onBindEditText(c) }
                // senha: o valor nunca volta para a tela, só se está preenchido
                val senha = c.tipo and 0xfff in listOf(0x81, 0x91, 0xe1, 0x12) || SEGREDO.containsMatchIn(k) || SEGREDO.containsMatchIn(p.getTitle()?.toString().orEmpty())
                put("tipo", if (senha) "senha" else "texto"); put("dica", c.dica); if (senha) put("preenchido", !(v as? String).isNullOrEmpty()) else put("valor", v?.toString())
            }
            is ListPreference -> { put("tipo", "escolha"); opcoes(p.getEntries(), p.getEntryValues()); put("valor", v?.toString()) }
            is MultiSelectListPreference -> { put("tipo", "varias"); opcoes(p.getEntries(), p.getEntryValues()); putJsonArray("valor") { (v as? Set<*>)?.forEach { add(it.toString()) } } }
            is TwoStatePreference -> { put("tipo", "sim"); put("valor", v as? Boolean ?: p.isChecked()) }
            else -> put("tipo", "nota")
        }
    } } }
}
private val SEGREDO = Regex("pass(word|wd)?|senha|token|secret|api.?key|chave", RegexOption.IGNORE_CASE)

private fun preencher(d: JsonObject): JsonElement {
    val (f, s) = tela(d); val k = d.t("chave"); val p = s.itens.firstOrNull { it.getKey() == k } ?: throw NaoConheco("ajuste desconhecido")
    val v: Any = when (p) { is TwoStatePreference -> d["valor"]!!.jsonPrimitive.boolean; is MultiSelectListPreference -> d["valor"]!!.jsonArray.map { it.jsonPrimitive.content }.toSet(); else -> d.t("valor").orEmpty() }
    if (p.ouve?.onPreferenceChange(p, v) == false) return JsonPrimitive(false)
    guardadas(f).edit().run { when (v) { is Boolean -> putBoolean(k!!, v); is Set<*> -> putStringSet(k!!, v.map { it.toString() }.toSet()); else -> putString(k!!, v.toString()) } }.apply()
    return JsonPrimitive(true)
}

private fun mapa(m: Map<String, Any>) = buildJsonObject { for ((k, v) in m) when (v) {
    is Set<*> -> putJsonObject(k) { putJsonArray("lista") { v.forEach { add(it.toString()) } } }
    is Boolean -> put(k, v); is Int -> putJsonObject(k) { put("int", v) }; is Long -> putJsonObject(k) { put("long", v.toString()) }; is Float -> putJsonObject(k) { put("float", v) }
    else -> put(k, v.toString())
} }
private fun desfazer(o: JsonObject): Map<String, Any> = o.entries.associate { (k, v) -> k to when {
    v is JsonObject && "lista" in v -> v["lista"]!!.jsonArray.map { it.jsonPrimitive.content }.toSet()
    v is JsonObject && "int" in v -> v["int"]!!.jsonPrimitive.int
    v is JsonObject && "long" in v -> v["long"]!!.jsonPrimitive.content.toLong()
    v is JsonObject && "float" in v -> v["float"]!!.jsonPrimitive.float
    v is JsonPrimitive && !v.isString && v.booleanOrNull != null -> v.boolean
    else -> v.jsonPrimitive.content
} }

private fun MangasPage.json() = buildJsonObject { putJsonArray("obras") { mangas.forEach { add(it.json()) } }; put("mais", hasNextPage) }
private fun SManga.json() = buildJsonObject {
    put("url", ou { url }); put("titulo", ou { title }); put("capa", thumbnail_url); put("autor", author); put("artista", artist); put("descricao", description)
    putJsonArray("generos") { genres.forEach { add(it) } }; putJsonArray("outros_nomes") { altTitles.forEach { add(it) } }
    put("situacao", listOf(null, "em andamento", "completa", "licenciada", "publicação encerrada", "cancelada", "em pausa", "largada", "anunciada").getOrNull(status))
    put("idioma", language); put("leitura", readingMode?.name); put("publico", contentRating?.name); put("memo", memo)
}
private fun SChapter.json() = buildJsonObject {
    put("url", ou { url }); put("nome", ou { name }); put("numero", chapter_number.takeIf { it >= 0 }?.let { JsonPrimitive(it.toBigDecimal().stripTrailingZeros().toPlainString()) } ?: JsonNull)
    put("volume", volume?.takeIf { it != "nan" }); putJsonArray("grupos") { scanlators.forEach { add(it) } }; put("data", date_upload.takeIf { it > 0 }); put("idioma", language)
    put("trancado", contentAccess is SChapter.ContentAccess.Locked || contentAccess is SChapter.ContentAccess.Scheduled); put("memo", memo)
}
private fun obra(o: JsonObject) = SManga.create().apply { url = o.t("url")!!; title = o.t("titulo").orEmpty(); thumbnail_url = o.t("capa"); (o["memo"] as? JsonObject)?.let { memo = it } }
private fun capitulo(o: JsonObject) = SChapter.create().apply {
    url = o.t("url")!!; name = o.t("nome").orEmpty(); o.t("numero")?.toFloatOrNull()?.let { chapter_number = it }; scanlator = (o["grupos"] as? JsonArray)?.joinToString { it.jsonPrimitive.content }
    date_upload = o["data"]?.jsonPrimitive?.longOrNull ?: 0; (o["memo"] as? JsonObject)?.let { memo = it }
}
