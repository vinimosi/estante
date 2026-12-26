@file:Suppress("unused")
package android.text.style

import android.text.TextPaint

abstract class CharacterStyle { abstract fun updateDrawState(p: TextPaint) }
abstract class MetricAffectingSpan : CharacterStyle() { abstract fun updateMeasureState(p: TextPaint) }
open class StyleSpan(private val e: Int) : MetricAffectingSpan() { fun getStyle() = e; override fun updateDrawState(p: TextPaint) = updateMeasureState(p); override fun updateMeasureState(p: TextPaint) { p.setTypeface(android.graphics.Typeface.create(p.getTypeface(), (p.getTypeface()?.style ?: 0) or e)) } }
open class ForegroundColorSpan(private val c: Int) : CharacterStyle() { fun getForegroundColor() = c; override fun updateDrawState(p: TextPaint) { p.color = c } }
open class RelativeSizeSpan(private val n: Float) : MetricAffectingSpan() { override fun updateDrawState(p: TextPaint) = updateMeasureState(p); override fun updateMeasureState(p: TextPaint) { p.textSize *= n } }
open class UnderlineSpan : CharacterStyle() { override fun updateDrawState(p: TextPaint) { p.isUnderlineText = true } }
abstract class ClickableSpan : CharacterStyle() { abstract fun onClick(v: android.view.View); override fun updateDrawState(p: TextPaint) {} }
open class URLSpan(private val u: String?) : ClickableSpan() { fun getURL() = u; override fun onClick(v: android.view.View) {} }
