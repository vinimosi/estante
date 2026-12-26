@file:Suppress("unused")
package android.net.http

open class SslError(private val u: String?, private val e: Int) { fun getUrl() = u; fun getPrimaryError() = e }
