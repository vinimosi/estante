// Do Mihon (Apache-2.0), core/common/src/main/kotlin/eu/kanade/tachiyomi/network/ProgressListener.kt, commit f0c8cca. Ver licencas/.
package eu.kanade.tachiyomi.network

interface ProgressListener {
    fun update(bytesRead: Long, contentLength: Long, done: Boolean)
}
