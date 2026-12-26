@file:Suppress("unused", "UNUSED_PARAMETER")
package android.graphics.pdf

import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import android.os.ParcelFileDescriptor
import estante.Desenho

/** O PDF é aberto pela Estante, que já tem o que precisa para ler quadrinhos em PDF. */
class PdfRenderer(private val d: ParcelFileDescriptor) : AutoCloseable {
    private val medidas = Desenho.pdf(d.arq)
    val pageCount: Int get() = medidas.size
    fun shouldScaleForPrinting() = false
    fun openPage(n: Int): Page { require(n in medidas.indices) { "Invalid page index" }; return Page(this, n) }
    override fun close() = d.close()
    class Page internal constructor(private val dono: PdfRenderer, val index: Int) : AutoCloseable {
        val width: Int get() = dono.medidas[index].first
        val height: Int get() = dono.medidas[index].second
        fun render(b: Bitmap, para: Rect?, m: Matrix?, modo: Int) {
            if (m != null) throw UnsupportedOperationException("PdfRenderer.Page.render com Matrix")
            val r = para ?: Rect(0, 0, b.width, b.height)
            val i = Desenho.pagina(dono.d.arq, index, r.width(), r.height())
            b.i.createGraphics().run { drawImage(i, r.left, r.top, null); dispose() }
        }
        override fun close() {}
        companion object { const val RENDER_MODE_FOR_DISPLAY = 1; const val RENDER_MODE_FOR_PRINT = 2 }
    }
}
