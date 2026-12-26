@file:Suppress("unused")
package android.util

class DisplayMetrics { @JvmField var widthPixels = 1920; @JvmField var heightPixels = 1080; @JvmField var density = 1f; @JvmField var scaledDensity = 1f; @JvmField var densityDpi = 160 }
class TypedValue { @JvmField var data = 0; @JvmField var resourceId = 0; @JvmField var type = 0
    companion object { const val COMPLEX_UNIT_PX = 0; const val COMPLEX_UNIT_DIP = 1; const val COMPLEX_UNIT_SP = 2
        @JvmStatic fun applyDimension(u: Int, v: Float, m: DisplayMetrics) = if (u == COMPLEX_UNIT_PX) v else v * m.density } }
interface AttributeSet
class Size(private val w: Int, private val h: Int) { fun getWidth() = w; fun getHeight() = h }

/** O menos usado sai primeiro. */
open class LruCache<K : Any, V : Any>(private var max: Int) {
    private val m = LinkedHashMap<K, V>(0, .75f, true); private var tam = 0
    init { require(max > 0) { "maxSize <= 0" } }
    protected open fun sizeOf(k: K, v: V) = 1
    protected open fun create(k: K): V? = null
    protected open fun entryRemoved(saiu: Boolean, k: K, velho: V, novo: V?) {}
    fun get(k: K): V? { synchronized(this) { m[k]?.let { return it } }; val n = create(k) ?: return null; put(k, n); return n }
    fun put(k: K, v: V): V? { val a: V?; synchronized(this) { tam += sizeOf(k, v); a = m.put(k, v); if (a != null) tam -= sizeOf(k, a) }; if (a != null) entryRemoved(false, k, a, v); trimToSize(max); return a }
    fun remove(k: K): V? { val a = synchronized(this) { m.remove(k)?.also { tam -= sizeOf(k, it) } }; if (a != null) entryRemoved(false, k, a, null); return a }
    open fun trimToSize(n: Int) { while (true) { val e = synchronized(this) { if (tam <= n || m.isEmpty()) null else m.entries.first().toPair().also { m.remove(it.first); tam -= sizeOf(it.first, it.second) } } ?: return; entryRemoved(true, e.first, e.second, null) } }
    open fun resize(n: Int) { max = n; trimToSize(n) }
    fun evictAll() = trimToSize(-1)
    @Synchronized fun size() = tam
    fun maxSize() = max
    @Synchronized fun snapshot(): Map<K, V> = LinkedHashMap(m)
}
open class SparseArray<E> { private val m = java.util.TreeMap<Int, E>(); fun get(k: Int): E? = m[k]; fun put(k: Int, v: E) { m[k] = v }; fun remove(k: Int) { m.remove(k) }; fun size() = m.size; fun keyAt(i: Int) = m.keys.elementAt(i); fun valueAt(i: Int): E = m.values.elementAt(i); fun clear() = m.clear() }
