@file:Suppress("unused", "UNUSED_PARAMETER")
package android.graphics

import estante.Desenho
import java.awt.RenderingHints
import java.awt.image.BufferedImage
import java.awt.image.DataBufferInt
import java.io.InputStream
import java.io.OutputStream
import java.nio.Buffer
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.IntBuffer

/** Uma imagem na memória. */
class Bitmap internal constructor(internal var img: BufferedImage?, private val cfg: Config = Config.ARGB_8888, private val muda: Boolean = true) {
    enum class Config { ALPHA_8, RGB_565, ARGB_4444, ARGB_8888, RGBA_F16, HARDWARE, RGBA_1010102 }
    enum class CompressFormat { JPEG, PNG, WEBP, WEBP_LOSSY, WEBP_LOSSLESS }

    internal val i: BufferedImage get() = img ?: throw IllegalStateException("Can't use a recycled bitmap")

    val width: Int get() = i.width
    val height: Int get() = i.height
    val config: Config? get() = cfg
    val isMutable: Boolean get() = muda
    val isRecycled: Boolean get() = img == null
    val rowBytes: Int get() = width * 4
    val byteCount: Int get() = rowBytes * height
    val allocationByteCount: Int get() = byteCount
    fun hasAlpha() = i.colorModel.hasAlpha()
    fun setHasAlpha(b: Boolean) {}
    fun prepareToDraw() {}
    fun recycle() { img = null }

    fun compress(f: CompressFormat, qualidade: Int, o: OutputStream): Boolean {
        require(qualidade in 0..100) { "quality must be 0..100" }
        return Desenho.gravar(i, f, qualidade, o)
    }
    fun copy(c: Config, muda: Boolean): Bitmap? = Bitmap(Desenho.copia(i, 0, 0, width, height), c, muda)
    fun eraseColor(c: Int) { val x = i; for (y in 0 until x.height) x.setRGB(0, y, x.width, 1, IntArray(x.width) { c }, 0, x.width) }
    fun getPixel(x: Int, y: Int): Int = i.getRGB(x, y)
    fun getPixels(p: IntArray, o: Int, passo: Int, x: Int, y: Int, w: Int, h: Int) {
        require(x >= 0 && y >= 0 && w >= 0 && h >= 0 && x + w <= width && y + h <= height) { "fora da imagem" }
        if (w > 0 && h > 0) i.getRGB(x, y, w, h, p, o, passo)
    }
    fun setPixels(p: IntArray, o: Int, passo: Int, x: Int, y: Int, w: Int, h: Int) {
        require(x >= 0 && y >= 0 && w >= 0 && h >= 0 && x + w <= width && y + h <= height) { "fora da imagem" }
        if (w > 0 && h > 0) i.setRGB(x, y, w, h, p, o, passo)
    }
    fun copyPixelsFromBuffer(b: Buffer) {
        val n = width * height; val px = IntArray(n)
        when (b) {
            is ByteBuffer -> { require(b.remaining() >= n * 4) { "Buffer not large enough for pixels" }; val x = b.order(ByteOrder.LITTLE_ENDIAN).asIntBuffer(); x.get(px); b.position(b.position() + n * 4) }
            is IntBuffer -> b.get(px)
            else -> throw IllegalArgumentException("unsupported Buffer subclass")
        }
        for (k in 0 until n) px[k] = Desenho.virar(px[k]) // a memória do Android guarda vermelho primeiro
        i.setRGB(0, 0, width, height, px, 0, width)
    }
    fun copyPixelsToBuffer(b: Buffer) {
        val px = IntArray(width * height); i.getRGB(0, 0, width, height, px, 0, width)
        for (k in px.indices) px[k] = Desenho.virar(px[k])
        when (b) { is ByteBuffer -> { b.order(ByteOrder.LITTLE_ENDIAN).asIntBuffer().put(px); b.position(b.position() + px.size * 4) }; is IntBuffer -> b.put(px); else -> throw IllegalArgumentException("unsupported Buffer subclass") }
    }

    companion object {
        @JvmStatic fun createBitmap(w: Int, h: Int, c: Config): Bitmap = Bitmap(Desenho.nova(w, h), c)
        @JvmStatic fun createBitmap(w: Int, h: Int, c: Config, alfa: Boolean): Bitmap = createBitmap(w, h, c)
        @JvmStatic fun createBitmap(b: Bitmap): Bitmap = createBitmap(b, 0, 0, b.width, b.height)
        @JvmStatic fun createBitmap(b: Bitmap, x: Int, y: Int, w: Int, h: Int): Bitmap {
            require(x >= 0 && y >= 0 && w > 0 && h > 0) { "x, y must be >= 0; width and height must be > 0" }
            require(x + w <= b.width) { "x + width must be <= bitmap.width()" }; require(y + h <= b.height) { "y + height must be <= bitmap.height()" }
            if (x == 0 && y == 0 && w == b.width && h == b.height && !b.isMutable) return b
            return Bitmap(Desenho.copia(b.i, x, y, w, h), b.cfg, false)
        }
        @JvmStatic fun createBitmap(b: Bitmap, x: Int, y: Int, w: Int, h: Int, m: Matrix?, filtra: Boolean): Bitmap {
            val c = createBitmap(b, x, y, w, h); if (m == null || m.isIdentity) return c
            val r = m.t.createTransformedShape(java.awt.Rectangle(0, 0, w, h)).bounds2D
            val n = createBitmap(maxOf(1, Math.round(r.width).toInt()), maxOf(1, Math.round(r.height).toInt()), b.cfg)
            n.i.createGraphics().run { if (filtra) setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR); translate(-r.x, -r.y); drawImage(c.i, m.t, null); dispose() }
            return n
        }
        @JvmStatic fun createBitmap(p: IntArray, w: Int, h: Int, c: Config): Bitmap = createBitmap(p, 0, w, w, h, c)
        @JvmStatic fun createBitmap(p: IntArray, o: Int, passo: Int, w: Int, h: Int, c: Config): Bitmap = Bitmap(Desenho.nova(w, h).apply { setRGB(0, 0, w, h, p, o, passo) }, c, false)
        @JvmStatic fun createScaledBitmap(b: Bitmap, w: Int, h: Int, filtra: Boolean): Bitmap {
            val n = createBitmap(w, h, b.cfg)
            n.i.createGraphics().run { if (filtra) setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR); drawImage(b.i, 0, 0, w, h, null); dispose() }
            return n
        }
    }
}

object BitmapFactory {
    class Options {
        @JvmField var inJustDecodeBounds = false
        @JvmField var inSampleSize = 1
        @JvmField var inMutable = false
        @JvmField var inPreferredConfig: Bitmap.Config? = Bitmap.Config.ARGB_8888
        @JvmField var inScaled = true
        @JvmField var inBitmap: Bitmap? = null
        @JvmField var outWidth = -1
        @JvmField var outHeight = -1
        @JvmField var outMimeType: String? = null
    }
    @JvmStatic fun decodeByteArray(b: ByteArray, o: Int, n: Int): Bitmap? = decodeByteArray(b, o, n, null)
    @JvmStatic fun decodeByteArray(b: ByteArray, o: Int, n: Int, op: Options?): Bitmap? = Desenho.abrir(if (o == 0 && n == b.size) b else b.copyOfRange(o, o + n), op)
    @JvmStatic fun decodeStream(i: InputStream?): Bitmap? = decodeStream(i, null, null)
    @JvmStatic fun decodeStream(i: InputStream?, r: Rect?, op: Options?): Bitmap? = i?.let { Desenho.abrir(it.readNBytes(Desenho.BYTES), op) }
    @JvmStatic fun decodeFile(a: String?): Bitmap? = decodeFile(a, null)
    @JvmStatic fun decodeFile(a: String?, op: Options?): Bitmap? = runCatching { java.io.File(a!!).readBytes() }.getOrNull()?.let { Desenho.abrir(it, op) }
}
