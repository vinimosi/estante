@file:Suppress("unused", "UNUSED_PARAMETER")
package android.graphics.drawable

import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.Rect

abstract class Drawable {
    interface Callback
    private val b = Rect()
    abstract fun draw(c: Canvas)
    abstract fun setAlpha(n: Int)
    abstract fun setColorFilter(f: ColorFilter?)
    abstract fun getOpacity(): Int
    open fun getIntrinsicWidth() = -1
    open fun getIntrinsicHeight() = -1
    fun getBounds() = b
    fun setBounds(r: Rect) { b.set(r) }
    open fun setBounds(x: Int, y: Int, z: Int, w: Int) { b.set(x, y, z, w) }
    fun setTint(n: Int) {}
    open fun mutate(): Drawable = this
    open fun invalidateSelf() {}
}
open class ColorDrawable(private var cor: Int) : Drawable() {
    constructor() : this(0)
    fun getColor() = cor
    override fun draw(c: Canvas) = c.drawRect(getBounds(), android.graphics.Paint().also { it.color = cor })
    override fun setAlpha(n: Int) { cor = cor and 0xffffff or (n shl 24) }
    override fun setColorFilter(f: ColorFilter?) {}
    override fun getOpacity() = -3
}
open class GradientDrawable : Drawable() {
    fun setColor(n: Int) {}
    fun setCornerRadius(n: Float) {}
    fun setStroke(n: Int, c: Int) {}
    fun setShape(n: Int) {}
    override fun draw(c: Canvas) {}
    override fun setAlpha(n: Int) {}
    override fun setColorFilter(f: ColorFilter?) {}
    override fun getOpacity() = -3
}
