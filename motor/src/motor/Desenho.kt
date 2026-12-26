package estante

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import javax.imageio.IIOImage
import javax.imageio.ImageIO
import javax.imageio.ImageWriteParam
import javax.imageio.stream.MemoryCacheImageOutputStream

/** O que o desenho do Android precisa por baixo: o Java desenha; WebP, AVIF e PDF quem abre é a Estante. */
object Desenho {
    const val BYTES = 100 shl 20
    private const val PONTOS = 24_000_000L // 96 MB na memória
    init { ImageIO.setUseCache(false) }

    fun nova(w: Int, h: Int): BufferedImage {
        require(w > 0 && h > 0) { "width and height must be > 0" }
        if (w.toLong() * h > PONTOS) throw IOException("imagem grande demais: $w por $h")
        return BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB)
    }
    fun copia(i: BufferedImage, x: Int, y: Int, w: Int, h: Int): BufferedImage = nova(w, h).also { n -> n.createGraphics().run { composite = java.awt.AlphaComposite.Src; drawImage(i, -x, -y, null); dispose() } }
    fun virar(p: Int) = p and -0xff0100 or (p and 0xff shl 16) or (p shr 16 and 0xff)

    fun filtrar(i: BufferedImage, m: FloatArray): BufferedImage {
        val r = nova(i.width, i.height); val l = IntArray(i.width)
        for (y in 0 until i.height) {
            i.getRGB(0, y, i.width, 1, l, 0, i.width)
            for (k in l.indices) { val p = l[k]; val c = floatArrayOf((p shr 16 and 255).toFloat(), (p shr 8 and 255).toFloat(), (p and 255).toFloat(), (p ushr 24).toFloat())
                fun v(n: Int) = (m[n * 5] * c[0] + m[n * 5 + 1] * c[1] + m[n * 5 + 2] * c[2] + m[n * 5 + 3] * c[3] + m[n * 5 + 4]).toInt().coerceIn(0, 255)
                l[k] = v(3) shl 24 or (v(0) shl 16) or (v(1) shl 8) or v(2) }
            r.setRGB(0, y, i.width, 1, l, 0, i.width)
        }
        return r
    }

    private fun tipo(b: ByteArray): String? {
        fun t(o: Int, s: String) = b.size >= o + s.length && s.indices.all { b[o + it].toInt().toChar() == s[it] }
        return when { b.size < 12 -> null; b[0].toInt() == -1 && b[1].toInt() == -40 -> "image/jpeg"; t(1, "PNG") -> "image/png"; t(0, "GIF8") -> "image/gif"; t(0, "BM") -> "image/bmp"; t(0, "RIFF") && t(8, "WEBP") -> "image/webp"; t(4, "ftypavi") -> "image/avif"; else -> null }
    }
    /** Como no Android: o que não é uma imagem devolve nulo, sem erro. */
    fun abrir(b: ByteArray, op: BitmapFactory.Options?): Bitmap? {
        val t = tipo(b) ?: return null
        val i = try { nosso(b, t, op) ?: daEstante(b, op) } catch (e: IOException) { System.err.println("[desenho] $t: ${e.message}"); null } ?: return null
        if (op?.inJustDecodeBounds == true) { op.outMimeType = t; return null }
        val s = maxOf(1, op?.inSampleSize ?: 1)
        var r = i
        if (s > 1) { r = nova(maxOf(1, i.width / s), maxOf(1, i.height / s)); r.createGraphics().run { drawImage(i, 0, 0, r.width, r.height, null); dispose() } }
        op?.run { outWidth = r.width; outHeight = r.height; outMimeType = t }
        return Bitmap(r, op?.inPreferredConfig ?: Bitmap.Config.ARGB_8888, op?.inMutable == true)
    }
    private val vazia = BufferedImage(1, 1, BufferedImage.TYPE_INT_ARGB)
    private fun nosso(b: ByteArray, t: String, op: BitmapFactory.Options?): BufferedImage? {
        if (t == "image/webp" || t == "image/avif") return null
        ImageIO.createImageInputStream(ByteArrayInputStream(b)).use { e ->
            val l = ImageIO.getImageReaders(e).asSequence().firstOrNull() ?: return null
            try {
                l.setInput(e, true, true); val w = l.getWidth(0); val h = l.getHeight(0)
                if (op?.inJustDecodeBounds == true) { op.outWidth = w; op.outHeight = h; return vazia }
                val i = nova(w, h); val lida = try { l.read(0) } catch (_: Exception) { return null } // CMYK e outros: a Estante sabe abrir
                i.createGraphics().run { drawImage(lida, 0, 0, null); dispose() }; return i
            } finally { l.dispose() }
        }
    }

    fun gravar(i: BufferedImage, f: Bitmap.CompressFormat, q: Int, o: OutputStream): Boolean {
        val opaca = !i.colorModel.hasAlpha() || semAlfa(i)
        // O Java não grava WebP. Quem abre a página olha o conteúdo, e não o nome: vai em JPEG, ou em PNG quando há transparência
        val jpeg = i.width < 65500 && i.height < 65500 && (f == Bitmap.CompressFormat.JPEG || opaca && (f == Bitmap.CompressFormat.WEBP_LOSSY || f == Bitmap.CompressFormat.WEBP && q < 100))
        if (!jpeg) return ImageIO.write(i, "png", o)
        val r = BufferedImage(i.width, i.height, BufferedImage.TYPE_INT_RGB); r.createGraphics().run { drawImage(i, 0, 0, null); dispose() }
        val e = ImageIO.getImageWritersByFormatName("jpeg").next()
        try {
            MemoryCacheImageOutputStream(o).use { s -> e.output = s; e.write(null, IIOImage(r, null, null), e.defaultWriteParam.apply { compressionMode = ImageWriteParam.MODE_EXPLICIT; compressionQuality = q / 100f }) }
        } finally { e.dispose() }
        return true
    }
    private fun semAlfa(i: BufferedImage): Boolean { val l = IntArray(i.width); for (y in 0 until i.height) { i.getRGB(0, y, i.width, 1, l, 0, i.width); if (l.any { it ushr 24 != 255 }) return false }; return true }
    fun fonte(b: ByteArray): java.awt.Font = java.awt.Font.createFont(java.awt.Font.TRUETYPE_FONT, ByteArrayInputStream(b)).deriveFont(12f)

    // ---- o que a Estante abre
    private val n = AtomicInteger(); private val espera = ConcurrentHashMap<Int, CompletableFuture<JsonObject>>()
    fun chegou(m: JsonObject) { val f = espera.remove(m["imagem"]!!.jsonPrimitive.int); if (f != null) f.complete(m) else m.txt("arquivo")?.let { runCatching { Troca.pegar(it) } } } // tarde demais: o arquivo não fica
    private fun pedir(a: File, b: JsonObjectBuilder.() -> Unit): JsonObject {
        if (!Navegador.conhecida) { Pedido.atual()?.nota = "incompativel" to "precisa do desenho do Android"; throw IOException("a Estante não abre esta imagem") }
        val k = n.incrementAndGet(); val f = CompletableFuture<JsonObject>(); espera[k] = f
        try {
            Conversa.mandar { put("imagem", k); put("arquivo", a.name); b() }
            val r = f.get(60, TimeUnit.SECONDS)
            r["erro"]?.let { throw IOException(it.jsonPrimitive.contentOrNull ?: "a Estante não abriu") }
            return r
        } catch (e: java.util.concurrent.TimeoutException) { throw IOException("a Estante não respondeu") } finally { espera.remove(k) }
    }
    private fun pontos(r: JsonObject): BufferedImage {
        val a = Troca.pegar(r["arquivo"]!!.jsonPrimitive.content); val w = r["largura"]!!.jsonPrimitive.int; val h = r["altura"]!!.jsonPrimitive.int
        val x = java.nio.ByteBuffer.wrap(a).order(java.nio.ByteOrder.LITTLE_ENDIAN).asIntBuffer(); val p = IntArray(w * h); x.get(p)
        for (k in p.indices) p[k] = virar(p[k])
        return nova(w, h).apply { setRGB(0, 0, w, h, p, 0, w) }
    }
    private fun daEstante(b: ByteArray, op: BitmapFactory.Options?): BufferedImage {
        val a = Troca.por(b); val so = op?.inJustDecodeBounds == true
        val r = try { pedir(a) { put("faz", if (so) "medir" else "abrir") } } finally { a.delete() }
        if (so) { op!!.outWidth = r["largura"]!!.jsonPrimitive.int; op.outHeight = r["altura"]!!.jsonPrimitive.int; return vazia }
        return pontos(r)
    }
    private fun <T> copia(a: File, f: (File) -> T): T { val c = Troca.por(a.readBytes()); try { return f(c) } finally { c.delete() } }
    fun pdf(a: File): List<Pair<Int, Int>> = copia(a) { c -> pedir(c) { put("faz", "pdf") }["paginas"]!!.jsonArray.map { it.jsonArray[0].jsonPrimitive.int to it.jsonArray[1].jsonPrimitive.int } }
    fun pagina(a: File, p: Int, w: Int, h: Int): BufferedImage = copia(a) { c -> pontos(pedir(c) { put("faz", "pagina"); put("pagina_pdf", p); put("largura", w); put("altura", h) }) }
}

/** A pasta que o motor e a Estante dividem. */
object Troca {
    lateinit var pasta: File
    private fun nome() = "m" + java.util.UUID.randomUUID().toString().replace("-", "").take(24)
    fun por(b: ByteArray): File = File(pasta, nome()).also { it.writeBytes(b) }
    fun pegar(nome: String): ByteArray { require(Regex("[a-z0-9]{1,60}").matches(nome)); val a = File(pasta, nome); try { return a.readBytes() } finally { a.delete() } }
}

/** File.createTempFile pergunta ao Windows o tamanho máximo de um nome, e a caixa não deixa. Files.createTempFile faz o mesmo sem perguntar. (Veja Carregador.) */
object Arquivos {
    @JvmStatic fun createTempFile(a: String, b: String?): File = createTempFile(a, b, null)
    @JvmStatic fun createTempFile(a: String, b: String?, d: File?): File {
        require(a.length >= 3) { "Prefix string too short" }
        return (if (d == null) java.nio.file.Files.createTempFile(a, b) else java.nio.file.Files.createTempFile(d.toPath(), a, b)).toFile()
    }
}
