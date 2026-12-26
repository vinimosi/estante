@file:Suppress("unused", "UNUSED_PARAMETER")
package android.text.method

interface MovementMethod
interface TransformationMethod { fun getTransformation(s: CharSequence?, v: android.view.View?): CharSequence? }
class LinkMovementMethod : MovementMethod { companion object { private val eu = LinkMovementMethod(); @JvmStatic fun getInstance(): MovementMethod = eu } }
class ScrollingMovementMethod : MovementMethod
class PasswordTransformationMethod : TransformationMethod { override fun getTransformation(s: CharSequence?, v: android.view.View?) = s?.let { "•".repeat(it.length) }; companion object { private val eu = PasswordTransformationMethod(); @JvmStatic fun getInstance() = eu } }
class HideReturnsTransformationMethod : TransformationMethod { override fun getTransformation(s: CharSequence?, v: android.view.View?) = s; companion object { private val eu = HideReturnsTransformationMethod(); @JvmStatic fun getInstance() = eu } }
