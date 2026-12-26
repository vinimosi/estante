@file:Suppress("unused")
package android.text.util

import android.text.Spannable
import android.text.style.URLSpan

object Linkify {
    const val WEB_URLS = 1; const val EMAIL_ADDRESSES = 2; const val ALL = 15
    @JvmStatic fun addLinks(s: Spannable, m: Int): Boolean { val l = if (m and WEB_URLS != 0) Regex("https?://[^\\s<>\"]+").findAll(s).toList() else emptyList(); l.forEach { s.setSpan(URLSpan(it.value), it.range.first, it.range.last + 1, 33) }; return l.isNotEmpty() }
}
