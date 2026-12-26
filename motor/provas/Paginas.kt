@file:Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
package prova.paginas

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.pdf.PdfRenderer
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import app.cash.quickjs.QuickJs
import eu.kanade.tachiyomi.network.GET
import eu.kanade.tachiyomi.source.model.*
import eu.kanade.tachiyomi.source.online.HttpSource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import rx.Observable
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.get
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Uma extensão só para a prova: cada "capítulo" usa uma parte do Android, do jeito que as extensões de verdade usam. */
class Prova : HttpSource() {
    override val name = "Prova das páginas"; override val lang = "pt"; override val supportsLatest = false
    override val baseUrl = "http://127.0.0.1:PORTA"
    private val app get() = Injekt.get<Application>()
    override val client: OkHttpClient = network.client.newBuilder().addInterceptor { c ->
        val r = c.proceed(c.request()); val b = when (c.request().url.fragment) {
            "recorta" -> try { monta(r.body.bytes(), true) } catch (_: Throwable) { ByteArray(200) { -1 } } // esconde o erro, como algumas fazem
            "borda" -> monta(r.body.bytes(), false)
            "decifra" -> r.body.bytes().map { (it.toInt() xor 0x5a).toByte() }.toByteArray()
            else -> null }
        if (b == null) r else r.newBuilder().body(b.toResponseBody("image/png".toMediaType())).build()
    }.build()
    private fun monta(b: ByteArray, pedacos: Boolean): ByteArray {
        val o = BitmapFactory.decodeByteArray(b, 0, b.size)!!; val w = o.width; val h = o.height
        val n = if (pedacos) Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888) else Bitmap.createBitmap(w - 20, h - 20, Bitmap.Config.ARGB_8888); val c = Canvas(n)
        if (pedacos) { c.drawBitmap(o, Rect(0, 0, w / 2, h), Rect(w / 2, 0, w, h), null); c.drawBitmap(o, Rect(w / 2, 0, w, h), Rect(0, 0, w / 2, h), null) }
        else c.drawBitmap(o, Rect(10, 10, w - 10, h - 10), Rect(0, 0, w - 20, h - 20), null)
        return ByteArrayOutputStream().also { n.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    }
    private class Ponte(val chega: (String) -> Unit) { @JavascriptInterface fun manda(s: String) = chega(s) }

    /** Abre uma página como as extensões fazem: na linha principal, com a extensão esperando fora dela. */
    private fun pagina(cam: String, js: String?, ponte: Boolean = false, intercepta: Boolean = false, espera: Long = 12): String {
        val t = CountDownLatch(1); var r = "nada"; var v: WebView? = null
        Handler(Looper.getMainLooper()).post {
            v = WebView(app).apply {
                settings.javaScriptEnabled = true; settings.domStorageEnabled = true; settings.userAgentString = "Prova/1.0"
                if (ponte) addJavascriptInterface(Ponte { r = it; t.countDown() }, "Ponte")
                webViewClient = object : WebViewClient() {
                    override fun onPageFinished(view: WebView?, url: String?) { if (js != null) view!!.evaluateJavascript(js) { r = it; t.countDown() } }
                    override fun shouldInterceptRequest(view: WebView?, q: WebResourceRequest?): WebResourceResponse? =
                        if (intercepta && q!!.url.path == "/a.js") WebResourceResponse("text/javascript", "utf-8", "window.veio='da extensao'".byteInputStream()) else null
                }
                loadUrl(baseUrl + cam, mapOf("Referer" to "http://de.exemplo/caminho"))
            }
        }
        t.await(espera, TimeUnit.SECONDS)
        Handler(Looper.getMainLooper()).post { v?.stopLoading(); v?.destroy() }
        return r
    }
    private fun ler(cam: String) = client.newCall(GET(baseUrl + cam, headers)).execute().use { it.body.string() }
    private fun cor(b: Bitmap, x: Int, y: Int) = "#%08x".format(b.getPixel(x, y))

    override suspend fun getPageList(chapter: SChapter): List<Page> {
        val r = when (chapter.url) {
            "js" -> pagina("/pagina", "document.title + ' ' + navigator.userAgent + ' ' + [1,2,3].map(x => x * 2)")
            "ponte" -> pagina("/ponte", null, ponte = true)
            "intercepta" -> pagina("/tudo", "window.veio", intercepta = true)
            "referer" -> pagina("/referer", "document.body.innerText")
            "biscoitos" -> { ler("/entrar"); val a = pagina("/quem", "document.cookie = 'dapagina=2; path=/'; document.body.innerText"); a + " | " + ler("/quem") + " | " + CookieManager.getInstance().getCookie(baseUrl) }
            "quem" -> ler("/quem")
            "entra" -> { ler("/entrar"); ler("/quem") }
            "barrado" -> { ler("/barrado"); error("a página não tem o que eu procurava") }
            "registro" -> { android.util.Log.e("KeiyoushiWebView", "SEGREDO-DA-PAGINA"); android.util.Log.d("x", "SEGREDO-DA-PAGINA"); android.util.Log.e("prova", "ERRO-DA-EXTENSAO"); "ok" }
            "teimosa" -> { repeat(40) { runCatching { ler("/devagar$it") } }; "acabou" } // uma lista longa de pedidos, que não olha se ainda a esperam
            "laco" -> { val ate = System.nanoTime() + 200_000_000_000L; while (System.nanoTime() < ate) {}; "acabou" }
            "guarda" -> pagina("/pagina", "localStorage.setItem('chave', 'valor'); localStorage.getItem('chave')")
            "guardado" -> pagina("/pagina", "localStorage.getItem('chave')")
            "desafio" -> pagina("/desafio", null, espera = 25)
            "widget" -> { pagina("/widget", null, espera = 4); throw Exception("não consegui") }
            "principal" -> withContext(Dispatchers.Main) { "" + (Looper.myLooper() == Looper.getMainLooper()) } + (Looper.myLooper() == Looper.getMainLooper())
            "desenho" -> {
                val b = Bitmap.createBitmap(200, 100, Bitmap.Config.ARGB_8888); val c = Canvas(b); c.drawColor(Color.RED)
                c.drawRect(0f, 0f, 50f, 50f, Paint().apply { color = Color.BLUE })
                val p = TextPaint().apply { color = Color.BLACK; textSize = 20f }; val l = StaticLayout("um texto comprido que quebra em linhas", p, 120, Layout.Alignment.ALIGN_NORMAL, 1f, 0f, false)
                c.translate(60f, 0f); l.draw(c); val px = IntArray(200 * 100); b.getPixels(px, 0, 200, 0, 0, 200, 100)
                cor(b, 5, 5) + " " + cor(b, 5, 90) + " linhas=${l.lineCount} letras=${px.count { it == Color.BLACK } > 50}"
            }
            "webp", "avif", "png" -> client.newCall(GET("$baseUrl/i.${chapter.url}")).execute().use { val b = it.body.bytes()
                val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }; BitmapFactory.decodeByteArray(b, 0, b.size, o); val m = BitmapFactory.decodeByteArray(b, 0, b.size)!!; "${o.outWidth}x${o.outHeight} ${m.width}x${m.height} ${cor(m, 30, 30)}" }
            "pdf" -> { val f = File.createTempFile("prova", ".pdf"); f.writeBytes(client.newCall(GET("$baseUrl/a.pdf")).execute().use { it.body.bytes() })
                PdfRenderer(ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY)).use { d -> d.openPage(0).use { p -> val b = Bitmap.createBitmap(p.width, p.height, Bitmap.Config.ARGB_8888); p.render(b, null, null, 1); "${d.pageCount} ${p.width}x${p.height} ${cor(b, 5, 5)}" } }.also { f.delete() } }
            "quickjs" -> QuickJs.create().use { q -> q.evaluate("var soma = function(a, b) { return a + b }"); "${q.evaluate("soma(2, 3)")} ${q.evaluate("'a' + typeof window.veio")}" + runCatching { q.evaluate("naoexiste()") }.exceptionOrNull()?.javaClass?.simpleName }
            "setpixels" -> { val b = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888); try { b.setPixels(IntArray(16), 0, 4, 0, 0, 4, 4) } catch (_: Throwable) {}; "passou" }
            "tela" -> { withContext(Dispatchers.Main) { android.app.AlertDialog.Builder(app).setTitle("oi").show() }; "abriu" }
            else -> throw Exception("Open in WebView")
        }
        return listOf(Page(0, r))
    }
    override fun getFilterList() = FilterList()
    override fun popularMangaRequest(page: Int) = GET(baseUrl); override fun popularMangaParse(response: Response) = MangasPage(emptyList(), false)
    override fun searchMangaRequest(page: Int, query: String, filters: FilterList) = GET(baseUrl); override fun searchMangaParse(response: Response) = MangasPage(emptyList(), false)
    override fun latestUpdatesRequest(page: Int) = GET(baseUrl); override fun latestUpdatesParse(response: Response) = MangasPage(emptyList(), false)
    override fun mangaDetailsParse(response: Response) = SManga.create(); override fun chapterListParse(response: Response) = emptyList<SChapter>()
    override fun pageListParse(response: Response) = emptyList<Page>(); override fun imageUrlParse(response: Response) = ""
}
