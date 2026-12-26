@file:Suppress("unused", "UNUSED_PARAMETER")
package android.graphics

import estante.Desenho
import java.awt.BasicStroke
import java.awt.Font
import java.awt.Graphics2D
import java.awt.RenderingHints
import java.awt.Shape
import java.awt.font.FontRenderContext
import java.awt.font.TextAttribute
import java.awt.geom.AffineTransform
import java.awt.geom.Ellipse2D
import java.awt.geom.Line2D
import java.awt.geom.Path2D
import java.awt.geom.Point2D
import java.awt.geom.Rectangle2D
import java.awt.geom.RoundRectangle2D

object PixelFormat { const val TRANSLUCENT = -3; const val TRANSPARENT = -2; const val OPAQUE = -1; const val RGBA_8888 = 1 }

object Color {
    const val BLACK = -0x1000000; const val DKGRAY = -0xbbbbbc; const val GRAY = -0x777778; const val LTGRAY = -0x333334; const val WHITE = -0x1
    const val RED = -0x10000; const val GREEN = -0xff0100; const val BLUE = -0xffff01; const val YELLOW = -0x100; const val CYAN = -0xff0001; const val MAGENTA = -0xff01; const val TRANSPARENT = 0
    @JvmStatic fun alpha(c: Int) = c ushr 24
    @JvmStatic fun red(c: Int) = c shr 16 and 255
    @JvmStatic fun green(c: Int) = c shr 8 and 255
    @JvmStatic fun blue(c: Int) = c and 255
    @JvmStatic fun rgb(r: Int, g: Int, b: Int) = argb(255, r, g, b)
    @JvmStatic fun argb(a: Int, r: Int, g: Int, b: Int) = a shl 24 or (r shl 16) or (g shl 8) or b
    private val nomes = mapOf("black" to BLACK, "darkgray" to DKGRAY, "gray" to GRAY, "lightgray" to LTGRAY, "white" to WHITE, "red" to RED, "green" to GREEN, "blue" to BLUE, "yellow" to YELLOW, "cyan" to CYAN, "magenta" to MAGENTA)
    @JvmStatic fun parseColor(s: String): Int = if (s.startsWith("#")) when (s.length) { 7 -> s.drop(1).toLong(16).toInt() or BLACK; 9 -> s.drop(1).toLong(16).toInt(); else -> throw IllegalArgumentException("Unknown color") }
        else nomes[s.lowercase()] ?: throw IllegalArgumentException("Unknown color")
}

class Point(@JvmField var x: Int, @JvmField var y: Int) { constructor() : this(0, 0); fun set(a: Int, b: Int) { x = a; y = b }; override fun equals(other: Any?) = other is Point && other.x == x && other.y == y; override fun hashCode() = 31 * x + y }

class Rect(@JvmField var left: Int, @JvmField var top: Int, @JvmField var right: Int, @JvmField var bottom: Int) {
    constructor() : this(0, 0, 0, 0)
    constructor(r: Rect?) : this(r?.left ?: 0, r?.top ?: 0, r?.right ?: 0, r?.bottom ?: 0)
    fun width() = right - left
    fun height() = bottom - top
    fun isEmpty() = left >= right || top >= bottom
    fun centerX() = left + right shr 1
    fun centerY() = top + bottom shr 1
    fun exactCenterX() = (left + right) * .5f
    fun exactCenterY() = (top + bottom) * .5f
    fun set(a: Int, b: Int, c: Int, d: Int) { left = a; top = b; right = c; bottom = d }
    fun set(r: Rect) = set(r.left, r.top, r.right, r.bottom)
    fun setEmpty() = set(0, 0, 0, 0)
    fun offset(x: Int, y: Int) = set(left + x, top + y, right + x, bottom + y)
    fun offsetTo(x: Int, y: Int) = set(x, y, x + width(), y + height())
    fun inset(x: Int, y: Int) = set(left + x, top + y, right - x, bottom - y)
    fun contains(x: Int, y: Int) = left < right && top < bottom && x in left until right && y in top until bottom
    override fun equals(other: Any?) = other is Rect && other.left == left && other.top == top && other.right == right && other.bottom == bottom
    override fun hashCode() = ((left * 31 + top) * 31 + right) * 31 + bottom
    override fun toString() = "Rect($left, $top - $right, $bottom)"
}
class RectF(@JvmField var left: Float, @JvmField var top: Float, @JvmField var right: Float, @JvmField var bottom: Float) {
    constructor() : this(0f, 0f, 0f, 0f)
    constructor(r: Rect?) : this(r?.left?.toFloat() ?: 0f, r?.top?.toFloat() ?: 0f, r?.right?.toFloat() ?: 0f, r?.bottom?.toFloat() ?: 0f)
    fun width() = right - left
    fun height() = bottom - top
    fun centerX() = (left + right) * .5f
    fun centerY() = (top + bottom) * .5f
    fun isEmpty() = left >= right || top >= bottom
    fun set(a: Float, b: Float, c: Float, d: Float) { left = a; top = b; right = c; bottom = d }
    fun offset(x: Float, y: Float) = set(left + x, top + y, right + x, bottom + y)
    fun inset(x: Float, y: Float) = set(left + x, top + y, right - x, bottom - y)
}

class Matrix {
    internal val t = AffineTransform()
    val isIdentity: Boolean get() = t.isIdentity
    private fun antes(x: AffineTransform): Boolean { t.concatenate(x); return true }
    private fun depois(x: AffineTransform): Boolean { t.preConcatenate(x); return true }
    private fun em(sx: Float, sy: Float, x: Float, y: Float) = AffineTransform.getTranslateInstance(x.toDouble(), y.toDouble()).apply { scale(sx.toDouble(), sy.toDouble()); translate(-x.toDouble(), -y.toDouble()) }
    private fun gira(g: Float, x: Float, y: Float) = AffineTransform.getRotateInstance(Math.toRadians(g.toDouble()), x.toDouble(), y.toDouble())
    private fun leva(x: Float, y: Float) = AffineTransform.getTranslateInstance(x.toDouble(), y.toDouble())
    fun reset() = t.setToIdentity()
    fun setScale(x: Float, y: Float) = t.setToScale(x.toDouble(), y.toDouble())
    fun setTranslate(x: Float, y: Float) = t.setToTranslation(x.toDouble(), y.toDouble())
    fun setRotate(g: Float) = t.setToRotation(Math.toRadians(g.toDouble()))
    fun postScale(x: Float, y: Float) = depois(em(x, y, 0f, 0f))
    fun postScale(x: Float, y: Float, px: Float, py: Float) = depois(em(x, y, px, py))
    fun preScale(x: Float, y: Float) = antes(em(x, y, 0f, 0f))
    fun preScale(x: Float, y: Float, px: Float, py: Float) = antes(em(x, y, px, py))
    fun postTranslate(x: Float, y: Float) = depois(leva(x, y))
    fun preTranslate(x: Float, y: Float) = antes(leva(x, y))
    fun postRotate(g: Float) = depois(gira(g, 0f, 0f))
    fun postRotate(g: Float, x: Float, y: Float) = depois(gira(g, x, y))
    fun preRotate(g: Float) = antes(gira(g, 0f, 0f))
}

open class ColorFilter
class ColorMatrix(v: FloatArray) {
    constructor() : this(floatArrayOf(1f, 0f, 0f, 0f, 0f, 0f, 1f, 0f, 0f, 0f, 0f, 0f, 1f, 0f, 0f, 0f, 0f, 0f, 1f, 0f))
    internal val m = v.copyOf(20)
    val array: FloatArray get() = m
    fun setSaturation(s: Float) { val r = .213f * (1 - s); val g = .715f * (1 - s); val b = .072f * (1 - s); floatArrayOf(r + s, g, b, 0f, 0f, r, g + s, b, 0f, 0f, r, g, b + s, 0f, 0f, 0f, 0f, 0f, 1f, 0f).copyInto(m) }
}
class ColorMatrixColorFilter(internal val m: ColorMatrix) : ColorFilter() { constructor(v: FloatArray) : this(ColorMatrix(v)) }

class Typeface private constructor(internal val f: Font) {
    val style: Int get() = f.style
    val isBold: Boolean get() = f.isBold
    val isItalic: Boolean get() = f.isItalic
    companion object {
        const val NORMAL = 0; const val BOLD = 1; const val ITALIC = 2; const val BOLD_ITALIC = 3
        @JvmField val DEFAULT = Typeface(Font(Font.SANS_SERIF, 0, 12))
        @JvmField val DEFAULT_BOLD = Typeface(Font(Font.SANS_SERIF, 1, 12))
        @JvmField val SANS_SERIF = DEFAULT
        @JvmField val SERIF = Typeface(Font(Font.SERIF, 0, 12))
        @JvmField val MONOSPACE = Typeface(Font(Font.MONOSPACED, 0, 12))
        @JvmStatic fun create(t: Typeface?, estilo: Int) = Typeface((t ?: DEFAULT).f.deriveFont(estilo))
        @JvmStatic fun create(nome: String?, estilo: Int) = Typeface(Font(when (nome) { "serif" -> Font.SERIF; "monospace" -> Font.MONOSPACED; else -> Font.SANS_SERIF }, estilo, 12))
        @JvmStatic fun createFromFile(a: java.io.File): Typeface = Typeface(try { a.inputStream().use { Desenho.fonte(it.readNBytes(Desenho.BYTES)) } } catch (e: Exception) { throw RuntimeException("Font asset not found or invalid", e) })
        @JvmStatic fun createFromFile(a: String): Typeface = createFromFile(java.io.File(a))
        @JvmStatic fun defaultFromStyle(e: Int) = create(DEFAULT, e)
    }
}

open class Paint(marcas: Int) {
    constructor() : this(0)
    constructor(p: Paint?) : this(0) { p?.let { por(it) } }
    enum class Style { FILL, STROKE, FILL_AND_STROKE }
    enum class Align { LEFT, CENTER, RIGHT }
    enum class Join { MITER, ROUND, BEVEL }
    enum class Cap { BUTT, ROUND, SQUARE }
    class FontMetrics { @JvmField var top = 0f; @JvmField var ascent = 0f; @JvmField var descent = 0f; @JvmField var bottom = 0f; @JvmField var leading = 0f }

    var color = Color.BLACK
    var textSize = 12f
    var textScaleX = 1f
    var letterSpacing = 0f
    var style: Style? = Style.FILL
    var textAlign: Align? = Align.LEFT
    var strokeWidth = 0f
    var strokeMiter = 4f
    var strokeJoin: Join? = Join.MITER
    var strokeCap: Cap? = Cap.BUTT
    var isAntiAlias = marcas and ANTI_ALIAS_FLAG != 0
    var isFilterBitmap = marcas and FILTER_BITMAP_FLAG != 0
    var isDither = false
    var isSubpixelText = false
    var isFakeBoldText = false
    var isUnderlineText = false
    private var cara: Typeface? = null
    private var filtro: ColorFilter? = null
    var alpha: Int get() = color ushr 24; set(a) { color = color and 0xffffff or (a shl 24) }
    fun getTypeface() = cara
    open fun setTypeface(t: Typeface?): Typeface? { cara = t; return t }
    fun getColorFilter() = filtro
    fun setColorFilter(f: ColorFilter?): ColorFilter? { filtro = f; return f }
    fun reset() = por(Paint())
    fun set(p: Paint) = por(p)
    private fun por(p: Paint) {
        color = p.color; textSize = p.textSize; textScaleX = p.textScaleX; letterSpacing = p.letterSpacing; style = p.style; textAlign = p.textAlign; strokeWidth = p.strokeWidth; strokeMiter = p.strokeMiter
        strokeJoin = p.strokeJoin; strokeCap = p.strokeCap; isAntiAlias = p.isAntiAlias; isFilterBitmap = p.isFilterBitmap; isFakeBoldText = p.isFakeBoldText; isUnderlineText = p.isUnderlineText; cara = p.cara; filtro = p.filtro
    }

    internal fun fonte(): Font {
        val f = (cara ?: Typeface.DEFAULT).f; val m = HashMap<TextAttribute, Any>()
        if (letterSpacing != 0f) m[TextAttribute.TRACKING] = letterSpacing
        if (textScaleX != 1f) m[TextAttribute.WIDTH] = textScaleX
        if (isUnderlineText) m[TextAttribute.UNDERLINE] = TextAttribute.UNDERLINE_ON
        val g = f.deriveFont(if (isFakeBoldText) f.style or Font.BOLD else f.style, textSize)
        return if (m.isEmpty()) g else g.deriveFont(m)
    }
    internal fun traco() = BasicStroke(maxOf(strokeWidth, .1f), intArrayOf(BasicStroke.CAP_BUTT, BasicStroke.CAP_ROUND, BasicStroke.CAP_SQUARE)[(strokeCap ?: Cap.BUTT).ordinal],
        intArrayOf(BasicStroke.JOIN_MITER, BasicStroke.JOIN_ROUND, BasicStroke.JOIN_BEVEL)[(strokeJoin ?: Join.MITER).ordinal], maxOf(1f, strokeMiter))
    private fun medida() = fonte().getLineMetrics("Ág", FRC)
    fun ascent() = -medida().ascent
    fun descent() = medida().descent
    fun getFontMetrics() = FontMetrics().also { getFontMetrics(it) }
    fun getFontMetrics(m: FontMetrics?): Float { val x = medida(); m?.run { ascent = -x.ascent; descent = x.descent; top = ascent * 1.1f; bottom = descent * 1.1f; leading = x.leading }; return x.ascent + x.descent }
    fun getFontSpacing(): Float = getFontMetrics(null)
    fun measureText(s: String): Float = if (s.isEmpty()) 0f else fonte().getStringBounds(s, FRC).width.toFloat()
    fun measureText(s: String, a: Int, b: Int) = measureText(s.substring(a, b))
    fun measureText(s: CharSequence, a: Int, b: Int) = measureText(s.subSequence(a, b).toString())
    fun getTextBounds(s: String, a: Int, b: Int, r: Rect) { val x = fonte().createGlyphVector(FRC, s.substring(a, b)).visualBounds; r.set(Math.floor(x.minX).toInt(), Math.floor(x.minY).toInt(), Math.ceil(x.maxX).toInt(), Math.ceil(x.maxY).toInt()) }
    fun hasGlyph(s: String): Boolean = fonte().canDisplayUpTo(s) == -1
    companion object { const val ANTI_ALIAS_FLAG = 1; const val FILTER_BITMAP_FLAG = 2; const val DITHER_FLAG = 4; const val UNDERLINE_TEXT_FLAG = 8; const val SUBPIXEL_TEXT_FLAG = 128; internal val FRC = FontRenderContext(null, true, true) }
}

class Path {
    internal val p = Path2D.Float()
    private fun ini() { if (p.currentPoint == null) p.moveTo(0f, 0f) }
    fun moveTo(x: Float, y: Float) = p.moveTo(x, y)
    fun lineTo(x: Float, y: Float) { ini(); p.lineTo(x, y) }
    fun quadTo(a: Float, b: Float, x: Float, y: Float) { ini(); p.quadTo(a, b, x, y) }
    fun cubicTo(a: Float, b: Float, c: Float, d: Float, x: Float, y: Float) { ini(); p.curveTo(a, b, c, d, x, y) }
    fun close() { if (p.currentPoint != null) p.closePath() }
    fun reset() = p.reset()
    val isEmpty: Boolean get() = p.currentPoint == null
}

open class Canvas(private val b: Bitmap) {
    internal val g: Graphics2D = b.i.createGraphics()
    private val pilha = ArrayDeque<Pair<AffineTransform, Shape?>>()
    val width: Int get() = b.width
    val height: Int get() = b.height
    fun save(): Int { pilha.addLast(g.transform to g.clip); return pilha.size }
    fun restore() { val (t, c) = pilha.removeLastOrNull() ?: throw IllegalStateException("Underflow in restore"); g.transform = t; g.clip = c }
    fun restoreToCount(n: Int) { while (pilha.size >= n && pilha.isNotEmpty()) restore() }
    fun getSaveCount() = pilha.size + 1
    fun translate(x: Float, y: Float) = g.translate(x.toDouble(), y.toDouble())
    fun scale(x: Float, y: Float) = g.scale(x.toDouble(), y.toDouble())
    fun scale(x: Float, y: Float, px: Float, py: Float) { translate(px, py); scale(x, y); translate(-px, -py) }
    fun rotate(a: Float) = g.rotate(Math.toRadians(a.toDouble()))
    fun rotate(a: Float, x: Float, y: Float) = g.rotate(Math.toRadians(a.toDouble()), x.toDouble(), y.toDouble())
    fun concat(m: Matrix?) { m?.let { g.transform(it.t) } }
    fun clipRect(a: Float, b: Float, c: Float, d: Float): Boolean { g.clip(Rectangle2D.Float(a, b, c - a, d - b)); return g.clipBounds?.isEmpty != true }
    fun clipRect(a: Int, b: Int, c: Int, d: Int) = clipRect(a.toFloat(), b.toFloat(), c.toFloat(), d.toFloat())
    fun clipRect(r: Rect) = clipRect(r.left, r.top, r.right, r.bottom)

    fun drawColor(c: Int) { val t = g.transform; g.transform = AffineTransform(); g.color = java.awt.Color(c, true); g.fillRect(0, 0, b.width, b.height); g.transform = t }
    fun drawBitmap(o: Bitmap, x: Float, y: Float, p: Paint?) = por(o, 0.0, 0.0, o.width.toDouble(), o.height.toDouble(), x.toDouble(), y.toDouble(), (x + o.width).toDouble(), (y + o.height).toDouble(), p)
    fun drawBitmap(o: Bitmap, de: Rect?, para: Rect, p: Paint?) = drawBitmap(o, de, RectF(para), p)
    fun drawBitmap(o: Bitmap, de: Rect?, para: RectF, p: Paint?) {
        val r = de ?: Rect(0, 0, o.width, o.height)
        por(o, r.left.toDouble(), r.top.toDouble(), r.right.toDouble(), r.bottom.toDouble(), para.left.toDouble(), para.top.toDouble(), para.right.toDouble(), para.bottom.toDouble(), p)
    }
    fun drawBitmap(o: Bitmap, m: Matrix, p: Paint?) { save(); g.transform(m.t); try { drawBitmap(o, 0f, 0f, p) } finally { restore() } }
    private fun por(o: Bitmap, sx: Double, sy: Double, sr: Double, sb: Double, dx: Double, dy: Double, dr: Double, db: Double, p: Paint?) {
        if (sr <= sx || sb <= sy) return
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, if (p?.isFilterBitmap == true) RenderingHints.VALUE_INTERPOLATION_BILINEAR else RenderingHints.VALUE_INTERPOLATION_NEAREST_NEIGHBOR)
        val antes = g.composite; val alfa = p?.alpha ?: 255
        if (alfa != 255) g.composite = java.awt.AlphaComposite.getInstance(java.awt.AlphaComposite.SRC_OVER, alfa / 255f)
        val img = (p?.getColorFilter() as? ColorMatrixColorFilter)?.let { Desenho.filtrar(o.i, it.m.m) } ?: o.i
        if (dr - dx == sr - sx && db - dy == sb - sy && sx == 0.0 && sy == 0.0 && sr == img.width.toDouble() && sb == img.height.toDouble()) g.drawImage(img, AffineTransform.getTranslateInstance(dx, dy), null)
        else g.drawImage(img, Math.round(dx).toInt(), Math.round(dy).toInt(), Math.round(dr).toInt(), Math.round(db).toInt(), sx.toInt(), sy.toInt(), sr.toInt(), sb.toInt(), null)
        g.composite = antes
    }

    private fun forma(s: Shape, p: Paint) {
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, if (p.isAntiAlias) RenderingHints.VALUE_ANTIALIAS_ON else RenderingHints.VALUE_ANTIALIAS_OFF)
        g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE); g.color = java.awt.Color(p.color, true)
        if (p.style != Paint.Style.STROKE) g.fill(s)
        if (p.style != Paint.Style.FILL) { g.stroke = p.traco(); g.draw(s) }
    }
    fun drawRect(a: Float, b: Float, c: Float, d: Float, p: Paint) = forma(Rectangle2D.Float(a, b, c - a, d - b), p)
    fun drawRect(r: Rect, p: Paint) = drawRect(r.left.toFloat(), r.top.toFloat(), r.right.toFloat(), r.bottom.toFloat(), p)
    fun drawRect(r: RectF, p: Paint) = drawRect(r.left, r.top, r.right, r.bottom, p)
    fun drawRoundRect(r: RectF, x: Float, y: Float, p: Paint) = forma(RoundRectangle2D.Float(r.left, r.top, r.width(), r.height(), x * 2, y * 2), p)
    fun drawOval(r: RectF, p: Paint) = forma(Ellipse2D.Float(r.left, r.top, r.width(), r.height()), p)
    fun drawCircle(x: Float, y: Float, r: Float, p: Paint) = forma(Ellipse2D.Float(x - r, y - r, r * 2, r * 2), p)
    fun drawPath(c: Path, p: Paint) = forma(c.p, p)
    fun drawLine(a: Float, b: Float, c: Float, d: Float, p: Paint) { val s = p.style; p.style = Paint.Style.STROKE; try { forma(Line2D.Float(a, b, c, d), p) } finally { p.style = s } }
    fun drawText(s: String, x: Float, y: Float, p: Paint) {
        if (s.isEmpty()) return
        val l = java.awt.font.TextLayout(s, p.fonte(), Paint.FRC)
        val w = l.advance; val dx = when (p.textAlign) { Paint.Align.CENTER -> x - w / 2; Paint.Align.RIGHT -> x - w; else -> x }
        texto(l, dx, y, p)
    }
    fun drawText(s: CharSequence, a: Int, b: Int, x: Float, y: Float, p: Paint) = drawText(s.subSequence(a, b).toString(), x, y, p)
    internal fun texto(l: java.awt.font.TextLayout, x: Float, y: Float, p: Paint) {
        if (p.style == Paint.Style.FILL || p.style == null) {
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, if (p.isAntiAlias) RenderingHints.VALUE_TEXT_ANTIALIAS_ON else RenderingHints.VALUE_TEXT_ANTIALIAS_OFF)
            g.setRenderingHint(RenderingHints.KEY_FRACTIONALMETRICS, RenderingHints.VALUE_FRACTIONALMETRICS_ON); g.color = java.awt.Color(p.color, true); l.draw(g, x, y)
        } else forma(l.getOutline(AffineTransform.getTranslateInstance(x.toDouble(), y.toDouble())), p)
    }
}
