@file:Suppress("unused", "UNUSED_PARAMETER")
package android.text

import android.graphics.Canvas
import android.graphics.Paint
import java.awt.font.LineBreakMeasurer
import java.awt.font.TextAttribute
import java.awt.font.TextLayout
import java.text.AttributedString

open class TextPaint(marcas: Int) : Paint(marcas) { constructor() : this(0); constructor(p: Paint?) : this(0) { p?.let { set(it) } } }

interface Spanned : CharSequence {
    fun <T> getSpans(a: Int, b: Int, t: Class<T>): Array<T>
    fun getSpanStart(o: Any): Int
    fun getSpanEnd(o: Any): Int
    fun getSpanFlags(o: Any): Int
    companion object { const val SPAN_INCLUSIVE_EXCLUSIVE = 17; const val SPAN_INCLUSIVE_INCLUSIVE = 18; const val SPAN_EXCLUSIVE_EXCLUSIVE = 33; const val SPAN_EXCLUSIVE_INCLUSIVE = 34 }
}
interface Spannable : Spanned { fun setSpan(o: Any, a: Int, b: Int, f: Int); fun removeSpan(o: Any) }
open class SpannableString(s: CharSequence) : Spannable {
    private class M(val o: Any, val a: Int, val b: Int, val f: Int)
    private var t = s.toString(); private var l = ArrayList<M>()
    init { copiar(s, 0) }
    private fun copiar(s: CharSequence, em: Int) { if (s is SpannableString) for (m in s.l) l += M(m.o, m.a + em, m.b + em, m.f) }
    protected fun trocar(a: Int, b: Int, s: CharSequence) {
        t = t.substring(0, a) + s + t.substring(b); val d = s.length - (b - a)
        l = l.mapNotNullTo(ArrayList()) { m -> val x = if (m.a >= b) m.a + d else minOf(m.a, a); val y = if (m.b >= b) m.b + d else minOf(m.b, a); if (x < y || m.a == m.b) M(m.o, x, y, m.f) else null }
        copiar(s, a)
    }
    override val length get() = t.length
    override fun get(index: Int) = t[index]
    override fun subSequence(startIndex: Int, endIndex: Int): CharSequence = SpannableString(t.substring(startIndex, endIndex)).also { n -> for (m in l) { val a = maxOf(m.a, startIndex); val b = minOf(m.b, endIndex); if (a < b) n.setSpan(m.o, a - startIndex, b - startIndex, m.f) } }
    override fun toString() = t
    override fun setSpan(o: Any, a: Int, b: Int, f: Int) { if (a < 0 || b > t.length || a > b) throw IndexOutOfBoundsException("setSpan ($a ... $b)"); removeSpan(o); l += M(o, a, b, f) }
    override fun removeSpan(o: Any) { l.removeAll { it.o === o } }
    @Suppress("UNCHECKED_CAST")
    override fun <T> getSpans(a: Int, b: Int, t: Class<T>): Array<T> { val r = l.filter { t.isInstance(it.o) && it.a <= b && it.b >= a }.map { it.o }; return (java.lang.reflect.Array.newInstance(t, r.size) as Array<Any?>).also { x -> r.forEachIndexed { i, o -> x[i] = o } } as Array<T> }
    override fun getSpanStart(o: Any) = l.firstOrNull { it.o === o }?.a ?: -1
    override fun getSpanEnd(o: Any) = l.firstOrNull { it.o === o }?.b ?: -1
    override fun getSpanFlags(o: Any) = l.firstOrNull { it.o === o }?.f ?: 0
}

object Html {
    const val FROM_HTML_MODE_LEGACY = 0; const val FROM_HTML_MODE_COMPACT = 63
    @JvmStatic fun fromHtml(s: String): Spanned = fromHtml(s, 0)
    @JvmStatic fun fromHtml(s: String, modo: Int): Spanned {
        val b = StringBuilder(); val entre = if (modo == FROM_HTML_MODE_COMPACT) 1 else 2
        fun linhas(n: Int) { if (b.isEmpty()) return; val tem = b.length - b.trimEnd('\n').length; repeat(n - tem) { b.append('\n') } }
        fun anda(x: org.jsoup.nodes.Node) { for (c in x.childNodes()) when {
            c is org.jsoup.nodes.TextNode -> { val t = c.wholeText.replace(Regex("[ \\t\\r\\n]+"), " "); b.append(if (b.isEmpty() || b.last() == '\n' || b.last() == ' ') t.trimStart(' ') else t) }
            c is org.jsoup.nodes.Element -> when (c.normalName()) {
                "br" -> b.append('\n'); "script", "style", "head", "title" -> {}
                "p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "ul" -> { linhas(entre); anda(c); linhas(entre) }
                "div", "li" -> { linhas(1); anda(c); linhas(1) }
                "img" -> b.append('\uFFFC'); else -> anda(c)
            }
        } }
        anda(org.jsoup.Jsoup.parseBodyFragment(s).body()); return SpannableString(b)
    }
    @JvmStatic fun escapeHtml(s: CharSequence): String = buildString { for (c in s) when { c == '<' -> append("&lt;"); c == '>' -> append("&gt;"); c == '&' -> append("&amp;"); c.code > 0x7e || c < ' ' -> append("&#${c.code};"); else -> append(c) } }
}

abstract class Layout {
    enum class Alignment { ALIGN_NORMAL, ALIGN_OPPOSITE, ALIGN_CENTER }
    companion object { const val BREAK_STRATEGY_SIMPLE = 0; const val BREAK_STRATEGY_HIGH_QUALITY = 1; const val BREAK_STRATEGY_BALANCED = 2; const val HYPHENATION_FREQUENCY_NONE = 0; const val HYPHENATION_FREQUENCY_NORMAL = 1; const val HYPHENATION_FREQUENCY_FULL = 2 }
}

/** Texto quebrado em linhas. O Java não separa sílabas: quem pede hifenização recebe a quebra por palavras. */
class StaticLayout(s: CharSequence, private val p: TextPaint, private val w: Int, private val al: Alignment, vezes: Float, mais: Float, pad: Boolean) : Layout() {
    private class L(val t: TextLayout?, val x: Float, val base: Float, val fim: Float, val largo: Float)
    private val ls = ArrayList<L>()
    init {
        var y = 0f; val m = p.getFontMetrics(); if (pad) y += m.ascent - m.top
        val texto = s.toString(); var i = 0
        while (i <= texto.length) {
            val f = texto.indexOf('\n', i).let { if (it < 0) texto.length else it }
            if (f == i) { val alt = (m.descent - m.ascent) * vezes + mais; ls += L(null, 0f, y - m.ascent, y + alt, 0f); y += alt }
            else {
                val a = AttributedString(texto.substring(i, f)); a.addAttribute(TextAttribute.FONT, p.fonte())
                (s as? Spanned)?.getSpans(i, f, android.text.style.MetricAffectingSpan::class.java)?.forEach { e ->
                    val de = maxOf(i, s.getSpanStart(e)); val ate = minOf(f, s.getSpanEnd(e)); if (de < ate) { val q = TextPaint(p); e.updateMeasureState(q); e.updateDrawState(q); a.addAttribute(TextAttribute.FONT, q.fonte(), de - i, ate - i) } }
                val q = LineBreakMeasurer(a.iterator, Paint.FRC); val fim = f - i
                while (q.position < fim) {
                    val t = q.nextLayout(maxOf(1f, w.toFloat())) ?: break
                    val largo = t.visibleAdvance; val direita = !t.isLeftToRight
                    val x = when (al) { Alignment.ALIGN_CENTER -> (w - largo) / 2; Alignment.ALIGN_OPPOSITE -> if (direita) 0f else w - largo; else -> if (direita) w - largo else 0f }
                    val sobe = maxOf(t.ascent, -m.ascent); val alt = (sobe + maxOf(t.descent, m.descent)) * vezes + mais
                    ls += L(t, x, y + sobe, y + alt, largo); y += alt
                }
            }
            i = f + 1
        }
    }
    val height: Int = Math.ceil(ls.last().fim.toDouble() + if (pad) p.getFontMetrics().let { (it.bottom - it.descent).toDouble() } else 0.0).toInt()
    val width: Int get() = w
    val lineCount: Int get() = ls.size
    fun getLineWidth(n: Int) = ls[n].largo
    fun getLineBaseline(n: Int) = Math.round(ls[n].base)
    fun getLineBottom(n: Int) = Math.round(ls[n].fim)
    fun getLineTop(n: Int) = if (n == 0) 0 else getLineBottom(n - 1)
    fun draw(c: Canvas) { for (l in ls) l.t?.let { c.texto(it, l.x, l.base, p) } }

    class Builder private constructor(private val s: CharSequence, private val p: TextPaint, private val w: Int) {
        private var al = Alignment.ALIGN_NORMAL; private var mais = 0f; private var vezes = 1f; private var pad = true
        fun setAlignment(a: Alignment) = apply { al = a }
        fun setLineSpacing(m: Float, v: Float) = apply { mais = m; vezes = v }
        fun setIncludePad(b: Boolean) = apply { pad = b }
        fun setBreakStrategy(n: Int) = apply {}
        fun setHyphenationFrequency(n: Int) = apply {}
        fun build() = StaticLayout(s, p, w, al, vezes, mais, pad)
        companion object { @JvmStatic fun obtain(s: CharSequence, a: Int, b: Int, p: TextPaint, w: Int) = Builder(s.subSequence(a, b), p, w) }
    }
}
