@file:Suppress("unused")
package ca.mpreg.imagedecoder

import android.graphics.Bitmap
import estante.Desenho
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer

/** O leitor de imagens do Mihon 0.21, com o desenho da Estante por baixo. Só o primeiro quadro das animadas. */
class ImageDecoder private constructor(private val b: Bitmap) : AutoCloseable {
    val width: Int = b.width
    val height: Int = b.height
    val isHdr: Boolean get() = false
    fun decodeNext(): Frame = Frame(b.width, b.height, ByteBuffer.allocate(b.byteCount).also { b.copyPixelsToBuffer(it); it.rewind() })
    override fun close() = b.recycle()
    class Frame internal constructor(val width: Int, val height: Int, val image: ByteBuffer) : AutoCloseable { override fun close() {} }
    companion object {
        fun open(stream: InputStream, crop: Boolean = false): ImageDecoder = ImageDecoder(Desenho.abrir(stream.readNBytes(Desenho.BYTES), null) ?: throw IOException("o que veio não é uma imagem"))
    }
}
