@file:Suppress("unused", "UNUSED_PARAMETER")
package tachiyomi.decoder

import android.graphics.Bitmap
import android.graphics.Rect
import estante.Desenho
import java.io.InputStream

/** O leitor de imagens do Tachiyomi, com o desenho da Estante por baixo. */
class ImageDecoder private constructor(private var b: Bitmap?) {
    val width: Int = b!!.width
    val height: Int = b!!.height
    fun decode(region: Rect = Rect(0, 0, width, height), sampleSize: Int = 1): Bitmap? {
        val t = b ?: return null; val r = if (region.left == 0 && region.top == 0 && region.right == width && region.bottom == height) t.copy(Bitmap.Config.ARGB_8888, true)!! else Bitmap.createBitmap(t, region.left, region.top, region.width(), region.height())
        return if (sampleSize <= 1) r else Bitmap.createScaledBitmap(r, maxOf(1, r.width / sampleSize), maxOf(1, r.height / sampleSize), true)
    }
    fun recycle() { b = null }
    companion object {
        fun newInstance(stream: InputStream, cropBorders: Boolean = false, displayProfile: ByteArray? = null): ImageDecoder? = Desenho.abrir(stream.readNBytes(Desenho.BYTES), null)?.let { ImageDecoder(it) }
    }
}
