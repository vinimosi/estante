@file:Suppress("unused")
package android.util

/** O que um site escreve no console dele (que as extensões repetem com este nome) não vai para o registro: pode ter dados da conta da pessoa. */
object Log {
    const val VERBOSE = 2; const val DEBUG = 3; const val INFO = 4; const val WARN = 5; const val ERROR = 6; const val ASSERT = 7
    @JvmStatic fun println(p: Int, t: String?, m: String?): Int { if (p >= WARN && t != "KeiyoushiWebView") System.err.println("[$t] $m"); return 0 }
    private fun j(p: Int, t: String?, m: String?, e: Throwable?) = println(p, t, if (e == null) m else "$m: $e")
    @JvmStatic fun v(t: String?, m: String?) = 0
    @JvmStatic fun d(t: String?, m: String?) = 0
    @JvmStatic fun d(t: String?, m: String?, e: Throwable?) = 0
    @JvmStatic fun i(t: String?, m: String?) = println(INFO, t, m)
    @JvmStatic fun i(t: String?, m: String?, e: Throwable?) = j(INFO, t, m, e)
    @JvmStatic fun w(t: String?, m: String?) = println(WARN, t, m)
    @JvmStatic fun w(t: String?, m: String?, e: Throwable?) = j(WARN, t, m, e)
    @JvmStatic fun e(t: String?, m: String?) = println(ERROR, t, m)
    @JvmStatic fun e(t: String?, m: String?, e: Throwable?) = j(ERROR, t, m, e)
}

object Base64 {
    const val DEFAULT = 0; const val NO_PADDING = 1; const val NO_WRAP = 2; const val CRLF = 4; const val URL_SAFE = 8
    @JvmStatic fun decode(s: String, f: Int): ByteArray = java.util.Base64.getDecoder().decode(
        s.filterNot { it.isWhitespace() || it == '=' }.replace('-', '+').replace('_', '/'))
    @JvmStatic fun decode(b: ByteArray, f: Int) = decode(String(b, Charsets.ISO_8859_1), f)
    @JvmStatic fun encodeToString(b: ByteArray, f: Int): String {
        val fim = if (f and CRLF != 0) "\r\n" else "\n"
        var e = if (f and URL_SAFE != 0) java.util.Base64.getUrlEncoder() else java.util.Base64.getEncoder()
        if (f and NO_PADDING != 0) e = e.withoutPadding()
        val s = e.encodeToString(b)
        return if (f and NO_WRAP != 0) s else s.chunked(76).joinToString("") { it + fim }
    }
    @JvmStatic fun encode(b: ByteArray, f: Int) = encodeToString(b, f).toByteArray(Charsets.ISO_8859_1)
}
