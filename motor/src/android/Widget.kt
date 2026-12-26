@file:Suppress("unused", "UNUSED_PARAMETER")
package android.widget

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.text.Editable
import android.text.TextWatcher
import android.text.method.MovementMethod
import android.text.method.TransformationMethod
import android.view.View
import android.view.ViewGroup

/** Anota o que a extensão pediu, para a Estante desenhar o campo dela (e saber quando é senha). */
open class TextView(c: Context?) : View(c) {
    constructor() : this(null)
    var tipo = 0; private set
    var dica: String? = null; private set
    private var erro: CharSequence? = null; protected var texto: CharSequence = ""; private var transforma: TransformationMethod? = null; private var mov: MovementMethod? = null; private var letra: Typeface? = null; private var tam = 14f; private var cor = 0
    var gravity = 0; var maxLines = Int.MAX_VALUE; var minLines = 0; var lineHeight = 0; var ellipsize: android.text.TextUtils.TruncateAt? = null; var letterSpacing = 0f; var imeOptions = 0; var autoLinkMask = 0; var linksClickable = true
    fun getInputType() = tipo
    fun setInputType(t: Int) { tipo = t }
    fun getHint(): CharSequence? = dica
    fun setHint(s: CharSequence?) { dica = s?.toString() }
    fun setError(s: CharSequence?) { erro = s }
    fun getError() = erro
    open fun getText(): CharSequence? = texto
    open fun setText(s: CharSequence?) { texto = s ?: "" }
    fun setText(n: Int) {}
    fun setTextSize(n: Float) { tam = n }
    fun setTextSize(u: Int, n: Float) { tam = n }
    fun getTextSize() = tam
    fun setTextColor(n: Int) { cor = n }
    fun getCurrentTextColor() = cor
    fun setTextIsSelectable(b: Boolean) {}
    fun setTextAppearance(n: Int) {}
    fun setTypeface(t: Typeface?) { letra = t }
    fun setTypeface(t: Typeface?, e: Int) { letra = Typeface.create(t, e) }
    fun getTypeface() = letra
    fun setLineSpacing(m: Float, v: Float) {}
    fun setLines(n: Int) { minLines = n; maxLines = n }
    fun setCompoundDrawables(a: Drawable?, b: Drawable?, c: Drawable?, d: Drawable?) {}
    fun setCompoundDrawablePadding(n: Int) {}
    fun getTransformationMethod() = transforma
    fun setTransformationMethod(m: TransformationMethod?) { transforma = m }
    fun getMovementMethod() = mov
    fun setMovementMethod(m: MovementMethod?) { mov = m }
    fun addTextChangedListener(w: TextWatcher?) {}
    fun removeTextChangedListener(w: TextWatcher?) {}
    fun setHorizontallyScrolling(b: Boolean) {}
    fun setSingleLine(b: Boolean) {}
    fun setSingleLine() {}
    open fun getSelectionStart() = -1
    open fun getSelectionEnd() = -1
    fun length() = texto.length
}
open class EditText(c: Context?) : TextView(c) {
    constructor() : this(null)
    private var a = 0; private var b = 0
    override fun getText(): Editable = android.text.SpannableStringBuilder(texto)
    override fun getSelectionStart() = a
    override fun getSelectionEnd() = b
    fun selectAll() { a = 0; b = length() }
    fun setSelection(i: Int) = setSelection(i, i)
    fun setSelection(i: Int, f: Int) { a = i; b = f }
}
open class Button(c: Context?) : TextView(c) { constructor() : this(null) }
open class CompoundButton(c: Context?) : Button(c) { fun interface OnCheckedChangeListener { fun onCheckedChanged(b: CompoundButton?, s: Boolean) }; var isChecked = false; fun setOnCheckedChangeListener(l: OnCheckedChangeListener?) {}; fun toggle() { isChecked = !isChecked } }
open class CheckBox(c: Context?) : CompoundButton(c)
open class RadioButton(c: Context?) : CompoundButton(c)
open class ImageView(c: Context?) : View(c) {
    enum class ScaleType { MATRIX, FIT_XY, FIT_START, FIT_CENTER, FIT_END, CENTER, CENTER_CROP, CENTER_INSIDE }
    private var d: Drawable? = null; var scaleType: ScaleType? = ScaleType.FIT_CENTER; var adjustViewBounds = false
    fun getDrawable() = d
    fun setImageDrawable(x: Drawable?) { d = x }
    fun setImageBitmap(b: Bitmap?) {}
    fun setImageResource(n: Int) {}
    fun setColorFilter(n: Int) {}
}
open class ImageButton(c: Context?) : ImageView(c)
open class ProgressBar(c: Context?) : View(c) { var isIndeterminate = true; var max = 100; var progress = 0 }

open class FrameLayout(c: Context?) : ViewGroup(c) {
    open class LayoutParams(w: Int, h: Int) : MarginLayoutParams(w, h) { @JvmField var gravity = -1; constructor(w: Int, h: Int, g: Int) : this(w, h) { gravity = g } }
}
open class LinearLayout(c: Context?) : ViewGroup(c) {
    open class LayoutParams(w: Int, h: Int) : MarginLayoutParams(w, h) { @JvmField var weight = 0f; @JvmField var gravity = -1; constructor(w: Int, h: Int, p: Float) : this(w, h) { weight = p } }
    var orientation = HORIZONTAL; var gravity = 0; var weightSum = -1f; var dividerPadding = 0; var showDividers = 0; var isBaselineAligned = true
    companion object { const val HORIZONTAL = 0; const val VERTICAL = 1 }
}
open class RelativeLayout(c: Context?) : ViewGroup(c) { open class LayoutParams(w: Int, h: Int) : MarginLayoutParams(w, h) { fun addRule(n: Int) {}; fun addRule(n: Int, m: Int) {} } }
open class ScrollView(c: Context?) : FrameLayout(c) { var isFillViewport = false }
open class HorizontalScrollView(c: Context?) : FrameLayout(c) { var isFillViewport = false }
interface Adapter { fun getCount(): Int; fun getItem(n: Int): Any?; fun getItemId(n: Int): Long }
interface ListAdapter : Adapter
abstract class BaseAdapter : ListAdapter { fun notifyDataSetChanged() {} }
open class ArrayAdapter<T>(private val c: Context?, private val r: Int, private val l: MutableList<T>) : BaseAdapter() { constructor(c: Context?, r: Int, x: Array<T>) : this(c, r, x.toMutableList()); override fun getCount() = l.size; override fun getItem(n: Int): Any? = l[n]; override fun getItemId(n: Int) = n.toLong() }

class Toast private constructor(private val t: String) {
    fun show() { System.err.println("[recado] $t") }
    fun cancel() {}
    companion object {
        const val LENGTH_SHORT = 0; const val LENGTH_LONG = 1
        @JvmStatic fun makeText(c: Context?, t: CharSequence?, d: Int) = Toast(t.toString())
    }
}
