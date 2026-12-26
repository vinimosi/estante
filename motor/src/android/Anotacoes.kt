@file:Suppress("unused")
package android.annotation

@Retention(AnnotationRetention.BINARY) annotation class SuppressLint(vararg val value: String)
@Retention(AnnotationRetention.BINARY) annotation class TargetApi(val value: Int)
