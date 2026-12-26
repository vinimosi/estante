@file:Suppress("unused")
package android.net

/** Como o do Android: aceita qualquer texto e não reclama do que está malformado. */
abstract class Uri private constructor() {
    private class Texto(val s: String) : Uri() { override fun toString() = s }
    private val partes by lazy { Regex("^(?:([^:/?#]+):)?(?://([^/?#]*))?([^?#]*)(?:\\?([^#]*))?(?:#(.*))?$", RegexOption.DOT_MATCHES_ALL).find(toString())!!.groups }
    fun getScheme(): String? = partes[1]?.value
    fun getEncodedAuthority(): String? = partes[2]?.value
    fun getAuthority(): String? = getEncodedAuthority()?.let(::decode)
    fun getUserInfo(): String? = getAuthority()?.takeIf { '@' in it }?.substringBeforeLast('@')
    private val lugar by lazy { getEncodedAuthority()?.substringAfterLast('@') }
    fun getHost(): String? = lugar?.let { decode(it.replace(Regex(":\\d*$"), "")) }
    fun getPort(): Int = lugar?.let { Regex(":(\\d+)$").find(it)?.groupValues?.get(1)?.toIntOrNull() } ?: -1
    fun getEncodedPath(): String? = if (isOpaque()) null else partes[3]?.value
    fun getPath(): String? = getEncodedPath()?.let(::decode)
    fun getEncodedQuery(): String? = partes[4]?.value
    fun getQuery(): String? = getEncodedQuery()?.let(::decode)
    fun getEncodedFragment(): String? = partes[5]?.value
    fun getFragment(): String? = getEncodedFragment()?.let(::decode)
    fun getEncodedSchemeSpecificPart(): String? = toString().substringAfter(':', toString()).substringBefore('#')
    fun getSchemeSpecificPart(): String? = getEncodedSchemeSpecificPart()?.let(::decode)
    fun isOpaque() = getScheme() != null && partes[2] == null && partes[3]?.value?.startsWith("/") != true
    fun isHierarchical() = !isOpaque()
    fun isAbsolute() = getScheme() != null
    fun isRelative() = getScheme() == null
    fun getPathSegments(): List<String> = getEncodedPath().orEmpty().split("/").filter { it.isNotEmpty() }.map(::decode)
    fun getLastPathSegment(): String? = getPathSegments().lastOrNull()
    private fun pares() = getEncodedQuery()?.split("&")?.filter { it.isNotEmpty() }?.map { val (k, v) = (it.split("=", limit = 2) + "").take(2); decode(k.replace("+", " ")) to decode(v.replace("+", " ")) }.orEmpty()
    fun getQueryParameter(k: String): String? = pares().firstOrNull { it.first == k }?.second
    fun getQueryParameters(k: String): List<String> = pares().filter { it.first == k }.map { it.second }
    fun getQueryParameterNames(): Set<String> = pares().mapTo(LinkedHashSet()) { it.first }
    fun getBooleanQueryParameter(k: String, d: Boolean) = getQueryParameter(k)?.lowercase()?.let { it != "false" && it != "0" } ?: d
    fun buildUpon(): Builder = Builder().also { b -> b.esquema = getScheme(); b.dono = getEncodedAuthority(); b.caminho = partes[3]?.value.orEmpty(); b.busca = getEncodedQuery(); b.fim = getEncodedFragment() }
    override fun equals(other: Any?) = other is Uri && other.toString() == toString()
    override fun hashCode() = toString().hashCode()

    class Builder {
        internal var esquema: String? = null; internal var dono: String? = null; internal var caminho = ""; internal var busca: String? = null; internal var fim: String? = null
        fun scheme(s: String?) = apply { esquema = s }
        fun authority(s: String?) = apply { dono = s?.let { encode(it, "@:[]") } }
        fun encodedAuthority(s: String?) = apply { dono = s }
        fun path(s: String?) = apply { caminho = encode(s.orEmpty(), "/") }
        fun encodedPath(s: String?) = apply { caminho = s.orEmpty() }
        fun appendPath(s: String) = appendEncodedPath(encode(s))
        fun appendEncodedPath(s: String) = apply { caminho = caminho.trimEnd('/') + "/" + s.trimStart('/') }
        fun query(s: String?) = apply { busca = s?.let { encode(it, "=&") } }
        fun encodedQuery(s: String?) = apply { busca = s }
        fun clearQuery() = apply { busca = null }
        fun appendQueryParameter(k: String, v: String?) = apply { busca = (busca?.ifEmpty { null }?.plus("&") ?: "") + encode(k) + "=" + encode(v ?: "null") }
        fun fragment(s: String?) = apply { fim = s?.let { encode(it) } }
        fun encodedFragment(s: String?) = apply { fim = s }
        fun build(): Uri = parse(toString())
        override fun toString() = buildString { esquema?.let { append(it).append(':') }; dono?.let { append("//").append(it); if (caminho.isNotEmpty() && !caminho.startsWith("/")) append('/') }; append(caminho); busca?.ifEmpty { null }?.let { append('?').append(it) }; fim?.ifEmpty { null }?.let { append('#').append(it) } }
    }
    companion object {
        @JvmField val EMPTY: Uri = Texto("")
        @JvmStatic fun parse(s: String): Uri = Texto(s)
        @JvmStatic fun fromParts(a: String, b: String, c: String?): Uri = parse("$a:${encode(b)}" + (c?.let { "#" + encode(it) } ?: ""))
        @JvmStatic fun fromFile(f: java.io.File): Uri = parse("file://" + encode(f.absolutePath.replace('\\', '/'), "/"))
        /** Um % sem dois números depois fica como está, em vez de dar erro. */
        @JvmStatic fun decode(s: String): String {
            if ('%' !in s) return s
            val o = java.io.ByteArrayOutputStream(s.length); var i = 0
            while (i < s.length) { val c = s[i]
                val n = if (c == '%' && i + 2 < s.length) s.substring(i + 1, minOf(i + 3, s.length)).takeIf { it.length == 2 }?.toIntOrNull(16) else null
                if (n != null) { o.write(n); i += 3 } else { val f = if (c.isHighSurrogate() && i + 1 < s.length) 2 else 1; o.write(s.substring(i, i + f).toByteArray()); i += f } }
            return o.toString(Charsets.UTF_8)
        }
        @JvmStatic fun encode(s: String): String = encode(s, null)
        @JvmStatic fun encode(s: String, deixar: String?): String = buildString {
            for (b in s.toByteArray()) { val c = b.toInt().toChar(); if (c.code in 33..126 && (c.isLetterOrDigit() || c in "_-!.~'()*" || deixar?.contains(c) == true)) append(c) else append("%%%02X".format(b)) }
        }
    }
}
