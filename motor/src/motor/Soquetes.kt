package estante

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.ConnectException
import java.net.Inet6Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketAddress
import java.net.SocketException
import java.net.SocketTimeoutException
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong
import javax.net.SocketFactory

/** Internet: ligação comum. Este computador e a rede da casa: só pela Estante, que aceita apenas o endereço que a pessoa digitou. */
object Soquetes : SocketFactory() {
    override fun createSocket(): Socket = Ligacao()
    override fun createSocket(h: String, p: Int) = createSocket().apply { connect(InetSocketAddress(h, p)) }
    override fun createSocket(h: String, p: Int, l: InetAddress?, lp: Int) = createSocket(h, p)
    override fun createSocket(h: InetAddress, p: Int) = createSocket().apply { connect(InetSocketAddress(h, p)) }
    override fun createSocket(h: InetAddress, p: Int, l: InetAddress?, lp: Int) = createSocket(h, p)
}

private fun InetAddress.daCasa() = isLoopbackAddress || isAnyLocalAddress || isLinkLocalAddress || isSiteLocalAddress ||
    (this is Inet6Address && address[0].toInt() and 0xfe == 0xfc) || (address.size == 4 && address[0].toInt() == 100 && address[1].toInt() and 0xc0 == 64)

object Tuneis {
    private val n = AtomicInteger()
    private val todos = ConcurrentHashMap<Int, Tunel>()
    fun abrir(a: InetSocketAddress, prazo: Int): Tunel {
        val t = Tunel(n.incrementAndGet()); todos[t.n] = t
        Conversa.mandar { put("tunel", t.n); put("abre", a.address.hostAddress.substringBefore('%')); put("porta", a.port) }
        val r = t.chega.poll(if (prazo > 0) prazo.toLong() else 30_000L, TimeUnit.MILLISECONDS)
        if (r == null) { fechar(t); throw SocketTimeoutException("a Estante não respondeu") }
        if (r.isNotEmpty()) { todos.remove(t.n); throw ConnectException(String(r)) }
        return t
    }
    fun fechar(t: Tunel) { if (todos.remove(t.n) != null) Conversa.mandar { put("tunel", t.n); put("fim", true) } }
    fun chegou(m: JsonObject) {
        val t = todos[m["tunel"]!!.jsonPrimitive.content.toInt()] ?: return
        when {
            "erro" in m -> t.chega.put(m["erro"]!!.jsonPrimitive.contentOrNull.orEmpty().ifEmpty { "recusado" }.toByteArray())
            "ok" in m -> t.chega.put(ByteArray(0))
            "b" in m -> { val b = Base64.getDecoder().decode(m["b"]!!.jsonPrimitive.content); if (t.parado.addAndGet(b.size.toLong()) > 64L shl 20) { t.chega.put(FIM); fechar(t) } else t.chega.put(b) }
            else -> { todos.remove(t.n); t.chega.put(FIM) }
        }
    }
}
private val FIM = ByteArray(0)
class Tunel(val n: Int) { val chega = LinkedBlockingQueue<ByteArray>(); val parado = AtomicLong() }

private class Ligacao : Socket() {
    private var t: Tunel? = null
    private var para: InetSocketAddress? = null
    private var espera = 0
    @Volatile private var fechado = false
    private var resto = ByteArray(0); private var pos = 0; private var acabou = false

    override fun connect(a: SocketAddress, prazo: Int) {
        a as InetSocketAddress
        if (a.address?.daCasa() != true) return super.connect(a, prazo)
        para = a; t = Tuneis.abrir(a, prazo)
    }
    override fun connect(a: SocketAddress) = connect(a, 0)
    override fun isConnected() = t != null || super.isConnected()
    override fun isClosed() = if (t != null) fechado else super.isClosed()
    override fun close() { val x = t; if (x == null) super.close() else if (!fechado) { fechado = true; Tuneis.fechar(x); x.chega.put(FIM) } }
    override fun setSoTimeout(ms: Int) { espera = ms; if (t == null) super.setSoTimeout(ms) }
    override fun getSoTimeout() = if (t != null) espera else super.getSoTimeout()
    override fun getInetAddress(): InetAddress? = para?.address ?: super.getInetAddress()
    override fun getPort() = para?.port ?: super.getPort()
    override fun getRemoteSocketAddress(): SocketAddress? = para ?: super.getRemoteSocketAddress()
    override fun isInputShutdown() = if (t != null) acabou else super.isInputShutdown()
    override fun isOutputShutdown() = if (t != null) false else super.isOutputShutdown()
    override fun shutdownInput() { if (t == null) super.shutdownInput() }
    override fun shutdownOutput() { if (t == null) super.shutdownOutput() }
    override fun getInputStream(): InputStream { val x = t ?: return super.getInputStream(); return Entra(x) }
    override fun getOutputStream(): OutputStream { val x = t ?: return super.getOutputStream(); return Sai(x) }

    private inner class Entra(val x: Tunel) : InputStream() {
        override fun read(): Int { val b = ByteArray(1); return if (read(b, 0, 1) < 0) -1 else b[0].toInt() and 255 }
        override fun read(b: ByteArray, o: Int, n: Int): Int {
            if (n == 0) return 0
            if (fechado) throw SocketException("fechado")
            if (acabou) return -1
            if (pos == resto.size) {
                val r = (if (espera > 0) x.chega.poll(espera.toLong(), TimeUnit.MILLISECONDS) else x.chega.take()) ?: throw SocketTimeoutException("sem resposta")
                if (fechado) throw SocketException("fechado")
                if (r.isEmpty()) { acabou = true; return -1 }
                x.parado.addAndGet(-r.size.toLong()); resto = r; pos = 0
            }
            val q = minOf(n, resto.size - pos); System.arraycopy(resto, pos, b, o, q); pos += q; return q
        }
        override fun available() = resto.size - pos
        override fun close() = this@Ligacao.close()
    }
    private inner class Sai(val x: Tunel) : OutputStream() {
        override fun write(b: Int) = write(byteArrayOf(b.toByte()))
        override fun write(b: ByteArray, o: Int, n: Int) {
            if (fechado) throw IOException("fechado")
            var i = 0
            while (i < n) { val q = minOf(65536, n - i); val s = Base64.getEncoder().encodeToString(b.copyOfRange(o + i, o + i + q)); Conversa.mandar { put("tunel", x.n); put("b", s) }; i += q }
        }
        override fun close() = this@Ligacao.close()
    }
}
