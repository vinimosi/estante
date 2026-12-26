// Do Mihon (Apache-2.0), source-api/src/main/kotlin/eu/kanade/tachiyomi/source/SourceFactory.kt, commit f0c8cca. Ver licencas/.
package eu.kanade.tachiyomi.source

/**
 * A factory for creating sources at runtime.
 */
interface SourceFactory {
    /**
     * Create a new copy of the sources
     * @return The created sources
     */
    fun createSources(): List<Source>
}
