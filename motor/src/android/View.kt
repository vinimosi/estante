@file:Suppress("unused", "UNUSED_PARAMETER", "MemberVisibilityCanBePrivate")
package android.view

import android.content.Context
import android.graphics.Canvas
import android.graphics.drawable.Drawable
import android.os.Handler
import android.os.Looper

/*
 * As telas do Android. Aqui nada aparece: a Estante não tem uma tela do Android para mostrar, e quem tenta abrir uma recebe o mesmo erro
 * que o Android dá sem uma tela na frente (Dialog.show). As classes guardam o que a extensão pediu, porque ela lê de volta.
 */
interface ViewParent { fun getParent(): ViewParent?; fun requestLayout() }
interface ViewManager { fun addView(v: View, p: ViewGroup.LayoutParams?); fun removeView(v: View) }
interface MenuItem
interface Menu
class ContextThemeWrapper(private val c: Context?, private val tema: Int) : android.content.ContextWrapper(c)
object Gravity { const val NO_GRAVITY = 0; const val CENTER_HORIZONTAL = 1; const val LEFT = 3; const val RIGHT = 5; const val CENTER_VERTICAL = 16; const val CENTER = 17; const val TOP = 48; const val BOTTOM = 80; const val FILL = 119; const val START = 0x800003; const val END = 0x800005 }
open class KeyEvent { companion object { const val KEYCODE_BACK = 4; const val KEYCODE_ENTER = 66; const val ACTION_DOWN = 0; const val ACTION_UP = 1 } }

/** Só carrega os dados: a Estante não faz toques na página no lugar da pessoa (View.dispatchTouchEvent). */
class MotionEvent private constructor(private val a: Int, private val x: Float, private val y: Float) {
    class PointerCoords { @JvmField var x = 0f; @JvmField var y = 0f; @JvmField var pressure = 0f; @JvmField var size = 0f; @JvmField var touchMajor = 0f; @JvmField var touchMinor = 0f; @JvmField var toolMajor = 0f; @JvmField var toolMinor = 0f; @JvmField var orientation = 0f }
    class PointerProperties { @JvmField var id = 0; @JvmField var toolType = 0 }
    fun getAction() = a
    fun getX() = x
    fun getY() = y
    fun setSource(n: Int) {}
    fun recycle() {}
    companion object {
        const val ACTION_DOWN = 0; const val ACTION_UP = 1; const val ACTION_MOVE = 2; const val ACTION_CANCEL = 3; const val TOOL_TYPE_UNKNOWN = 0; const val TOOL_TYPE_FINGER = 1; const val TOOL_TYPE_STYLUS = 2; const val TOOL_TYPE_MOUSE = 3
        @JvmStatic fun obtain(de: Long, em: Long, a: Int, x: Float, y: Float, m: Int) = MotionEvent(a, x, y)
        @JvmStatic fun obtain(de: Long, em: Long, a: Int, n: Int, p: Array<PointerProperties>, c: Array<PointerCoords>, m: Int, b: Int, px: Float, py: Float, d: Int, e: Int, s: Int, f: Int) = MotionEvent(a, c.firstOrNull()?.x ?: 0f, c.firstOrNull()?.y ?: 0f)
    }
}

open class View(private val c: Context?) {
    fun interface OnClickListener { fun onClick(v: View?) }
    fun interface OnLongClickListener { fun onLongClick(v: View?): Boolean }
    fun interface OnTouchListener { fun onTouch(v: View?, e: MotionEvent?): Boolean }
    fun interface OnFocusChangeListener { fun onFocusChange(v: View?, b: Boolean) }
    object MeasureSpec {
        const val UNSPECIFIED = 0; const val EXACTLY = 1 shl 30; const val AT_MOST = 2 shl 30
        @JvmStatic fun makeMeasureSpec(t: Int, m: Int) = t and 0x3fffffff or m
        @JvmStatic fun getSize(e: Int) = e and 0x3fffffff
        @JvmStatic fun getMode(e: Int) = e and (3 shl 30)
    }
    internal var pai: ViewGroup? = null
    private var clique: OnClickListener? = null
    var id = NO_ID; var tag: Any? = null; var visibility = VISIBLE; var alpha = 1f; var translationX = 0f; var translationY = 0f; var scaleX = 1f; var scaleY = 1f; var rotation = 0f; var elevation = 0f
    var layoutParams: ViewGroup.LayoutParams? = null; var background: Drawable? = null; var contentDescription: CharSequence? = null; var importantForAccessibility = 0; var minimumHeight = 0; var minimumWidth = 0; var layoutDirection = 0; var textAlignment = 1; var overScrollMode = 0
    var isClickable = false; var isFocusable = false; var isFocusableInTouchMode = false; var isLongClickable = false; var isVerticalScrollBarEnabled = true; var isHorizontalScrollBarEnabled = true; var isSelected = false; var fitsSystemWindows = false; var keepScreenOn = false
    var left = 0; private set
    var top = 0; private set
    var right = 0; private set
    var bottom = 0; private set
    var paddingLeft = 0; private set
    var paddingTop = 0; private set
    var paddingRight = 0; private set
    var paddingBottom = 0; private set
    private var ligada = true; private var mw = 0; private var mh = 0
    fun getPaddingStart() = paddingLeft
    fun getPaddingEnd() = paddingRight
    val width: Int get() = right - left
    val height: Int get() = bottom - top
    fun getMeasuredWidth() = mw
    fun getMeasuredHeight() = mh
    fun getContext(): Context? = c
    fun getResources(): android.content.res.Resources = android.content.res.Resources.getSystem()
    fun getParent(): ViewParent? = pai
    fun getRootView(): View = generateSequence(this) { it.pai }.last()
    fun isEnabled() = ligada
    open fun setEnabled(b: Boolean) { ligada = b }
    internal open fun achar(n: Int): View? = takeIf { it.id == n && n != NO_ID }
    @Suppress("UNCHECKED_CAST") fun <T : View?> findViewById(id: Int): T = achar(id) as T
    fun post(r: Runnable) = Handler(Looper.getMainLooper()).post(r)
    fun postDelayed(r: Runnable, ms: Long) = Handler(Looper.getMainLooper()).postDelayed(r, ms)
    fun removeCallbacks(r: Runnable?) = true
    fun setPadding(a: Int, b: Int, c: Int, d: Int) { paddingLeft = a; paddingTop = b; paddingRight = c; paddingBottom = d }
    fun setPaddingRelative(a: Int, b: Int, c: Int, d: Int) = setPadding(a, b, c, d)
    fun setBackgroundColor(n: Int) { background = android.graphics.drawable.ColorDrawable(n) }
    fun setBackgroundResource(n: Int) {}
    fun setLayerType(n: Int, p: android.graphics.Paint?) {}
    fun setOnClickListener(l: OnClickListener?) { clique = l }
    fun setOnLongClickListener(l: OnLongClickListener?) {}
    fun setOnTouchListener(l: OnTouchListener?) {}
    fun setOnFocusChangeListener(l: OnFocusChangeListener?) {}
    fun performClick(): Boolean { val l = clique ?: return false; l.onClick(this); return true }
    fun measure(w: Int, h: Int) { mw = MeasureSpec.getSize(w); mh = MeasureSpec.getSize(h) }
    open fun layout(a: Int, b: Int, c: Int, d: Int) { left = a; top = b; right = c; bottom = d }
    open fun draw(c: Canvas) {}
    fun invalidate() {}
    fun requestLayout() {}
    fun requestFocus() = false
    fun clearFocus() {}
    fun hasFocus() = false
    fun isAttachedToWindow() = false
    fun isShown() = false
    fun getWindowToken(): android.os.IBinder? = null
    fun scrollTo(x: Int, y: Int) {}
    fun scrollBy(x: Int, y: Int) {}
    fun dispatchTouchEvent(e: MotionEvent?) = false
    fun dispatchKeyEvent(e: KeyEvent?) = false
    companion object {
        const val NO_ID = -1; const val VISIBLE = 0; const val INVISIBLE = 4; const val GONE = 8; const val LAYER_TYPE_NONE = 0; const val LAYER_TYPE_SOFTWARE = 1; const val LAYER_TYPE_HARDWARE = 2
        const val IMPORTANT_FOR_ACCESSIBILITY_AUTO = 0; const val IMPORTANT_FOR_ACCESSIBILITY_YES = 1; const val IMPORTANT_FOR_ACCESSIBILITY_NO = 2; const val IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS = 4
        const val LAYOUT_DIRECTION_RTL = 1; const val OVER_SCROLL_NEVER = 2; const val TEXT_ALIGNMENT_CENTER = 4; const val TEXT_ALIGNMENT_VIEW_START = 5
        @JvmStatic fun generateViewId() = conta.incrementAndGet()
        private val conta = java.util.concurrent.atomic.AtomicInteger()
    }
}

abstract class ViewGroup(c: Context?) : View(c), ViewParent, ViewManager {
    open class LayoutParams(@JvmField var width: Int, @JvmField var height: Int) { constructor(p: LayoutParams) : this(p.width, p.height); companion object { const val MATCH_PARENT = -1; const val FILL_PARENT = -1; const val WRAP_CONTENT = -2 } }
    open class MarginLayoutParams(w: Int, h: Int) : LayoutParams(w, h) {
        @JvmField var leftMargin = 0; @JvmField var topMargin = 0; @JvmField var rightMargin = 0; @JvmField var bottomMargin = 0
        fun setMargins(a: Int, b: Int, c: Int, d: Int) { leftMargin = a; topMargin = b; rightMargin = c; bottomMargin = d }
        fun setMarginsRelative(a: Int, b: Int, c: Int, d: Int) = setMargins(a, b, c, d)
        var marginStart: Int get() = leftMargin; set(v) { leftMargin = v }
        var marginEnd: Int get() = rightMargin; set(v) { rightMargin = v }
    }
    private val dentro = ArrayList<View>()
    var clipChildren = true; var clipToPadding = true
    fun getChildCount() = dentro.size
    fun getChildAt(n: Int): View? = dentro.getOrNull(n)
    fun indexOfChild(v: View?) = dentro.indexOf(v)
    open fun addView(v: View) = addView(v, null)
    open fun addView(v: View, n: Int) = por(v, n, null)
    open fun addView(v: View, w: Int, h: Int) = addView(v, LayoutParams(w, h))
    override fun addView(v: View, p: LayoutParams?) = por(v, -1, p)
    open fun addView(v: View, n: Int, p: LayoutParams?) = por(v, n, p)
    private fun por(v: View, n: Int, p: LayoutParams?) {
        check(v.pai == null) { "The specified child already has a parent. You must call removeView() on the child's parent first." }
        v.pai = this; if (p != null) v.layoutParams = p; if (n < 0) dentro.add(v) else dentro.add(n, v)
    }
    override fun removeView(v: View) { if (dentro.remove(v)) v.pai = null }
    fun removeViewAt(n: Int) = removeView(dentro[n])
    fun removeAllViews() { dentro.toList().forEach { removeView(it) } }
    override fun achar(n: Int): View? = super.achar(n) ?: dentro.firstNotNullOfOrNull { it.achar(n) }
}

open class Window(private val c: Context?) {
    private val a = WindowManager.LayoutParams(); private val decoracao by lazy { android.widget.FrameLayout(c) }
    fun getAttributes() = a
    fun setAttributes(p: WindowManager.LayoutParams) { a.flags = p.flags; a.alpha = p.alpha; a.dimAmount = p.dimAmount; a.width = p.width; a.height = p.height; a.gravity = p.gravity }
    fun addFlags(n: Int) { a.flags = a.flags or n }
    fun clearFlags(n: Int) { a.flags = a.flags and n.inv() }
    fun setFlags(n: Int, m: Int) { a.flags = a.flags and m.inv() or (n and m) }
    fun setLayout(w: Int, h: Int) { a.width = w; a.height = h }
    fun setGravity(n: Int) { a.gravity = n }
    fun setDimAmount(n: Float) { a.dimAmount = n }
    fun setSoftInputMode(n: Int) { a.softInputMode = n }
    fun setBackgroundDrawable(d: Drawable?) {}
    fun setBackgroundDrawableResource(n: Int) {}
    fun setType(n: Int) {}
    fun requestFeature(n: Int) = true
    fun getDecorView(): View = decoracao
    fun getContext() = c
    companion object { const val FEATURE_NO_TITLE = 1 }
}
interface WindowManager : ViewManager {
    class BadTokenException(m: String?) : RuntimeException(m)
    open class LayoutParams : ViewGroup.LayoutParams(-1, -1) {
        @JvmField var alpha = 1f; @JvmField var flags = 0; @JvmField var dimAmount = 1f; @JvmField var gravity = 0; @JvmField var softInputMode = 0; @JvmField var x = 0; @JvmField var y = 0; @JvmField var type = 0
        companion object {
            const val FLAG_DIM_BEHIND = 2; const val FLAG_NOT_FOCUSABLE = 8; const val FLAG_NOT_TOUCHABLE = 16; const val FLAG_NOT_TOUCH_MODAL = 32; const val FLAG_LAYOUT_NO_LIMITS = 512; const val FLAG_FULLSCREEN = 1024; const val FLAG_ALT_FOCUSABLE_IM = 131072; const val FLAG_HARDWARE_ACCELERATED = 16777216
            const val SOFT_INPUT_STATE_VISIBLE = 4; const val SOFT_INPUT_STATE_ALWAYS_VISIBLE = 5; const val SOFT_INPUT_ADJUST_RESIZE = 16
        }
    }
}
