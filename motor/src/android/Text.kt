@file:Suppress("unused")
package android.text

interface Editable : CharSequence, Spannable, Appendable {
    fun replace(a: Int, b: Int, s: CharSequence): Editable
    fun insert(a: Int, s: CharSequence): Editable
    fun delete(a: Int, b: Int): Editable
    fun clear()
}
open class SpannableStringBuilder(s: CharSequence) : SpannableString(s), Editable {
    constructor() : this("")
    override fun append(s: CharSequence?) = apply { trocar(length, length, s ?: "null") }
    override fun append(s: CharSequence?, a: Int, b: Int) = apply { trocar(length, length, (s ?: "null").subSequence(a, b)) }
    override fun append(c: Char) = apply { trocar(length, length, c.toString()) }
    fun append(s: CharSequence, o: Any, f: Int) = apply { val a = length; append(s); setSpan(o, a, length, f) }
    override fun replace(a: Int, b: Int, s: CharSequence) = apply { trocar(a, b, s) }
    override fun insert(a: Int, s: CharSequence) = replace(a, a, s)
    override fun delete(a: Int, b: Int) = replace(a, b, "")
    override fun clear() { trocar(0, length, "") }
}
interface TextWatcher {
    fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int)
    fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int)
    fun afterTextChanged(s: Editable?)
}
interface InputType { companion object { const val TYPE_CLASS_TEXT = 1; const val TYPE_CLASS_NUMBER = 2; const val TYPE_TEXT_VARIATION_PASSWORD = 128; const val TYPE_TEXT_VARIATION_URI = 16; const val TYPE_TEXT_VARIATION_VISIBLE_PASSWORD = 144; const val TYPE_NUMBER_VARIATION_PASSWORD = 16; const val TYPE_TEXT_FLAG_MULTI_LINE = 0x20000; const val TYPE_TEXT_FLAG_NO_SUGGESTIONS = 0x80000 } }
object TextUtils {
    enum class TruncateAt { START, MIDDLE, END, MARQUEE }
    @JvmStatic fun isEmpty(s: CharSequence?) = s.isNullOrEmpty()
    @JvmStatic fun join(d: CharSequence, i: Iterable<*>) = i.joinToString(d)
    @JvmStatic fun htmlEncode(s: String): String = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;").replace("'", "&#39;")
    @JvmStatic fun isDigitsOnly(s: CharSequence) = s.all { it.isDigit() }
    @JvmStatic fun equals(a: CharSequence?, b: CharSequence?) = a?.toString() == b?.toString()
}
