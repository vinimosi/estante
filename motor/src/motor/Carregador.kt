package estante

import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.net.URLClassLoader
import java.util.jar.JarFile

/**
 * As classes de uma extensão, com uma troca só: quem chama java.io.File.createTempFile chama estante.Arquivos.createTempFile, que faz o mesmo.
 * O original pergunta ao Windows o tamanho máximo de um nome olhando a raiz do disco, e a caixa das extensões não deixa.
 */
class Carregador(nome: String, arq: File, pai: ClassLoader) : URLClassLoader(nome, arrayOf(arq.toURI().toURL()), pai) {
    private val jar = JarFile(arq) // aberto aqui para poder ser fechado aqui: o que o Java abre por um endereço ele guarda, e o arquivo ficaria preso no disco
    override fun close() { super.close(); jar.close() }
    override fun findClass(n: String): Class<*> {
        val b = try { jar.getJarEntry(n.replace('.', '/') + ".class")?.let { e -> jar.getInputStream(e).use { it.readAllBytes() } } } catch (_: IllegalStateException) { null } ?: throw ClassNotFoundException(n)
        val t = if (String(b, Charsets.ISO_8859_1).contains("createTempFile")) trocar(b) else b
        val p = n.substringBeforeLast('.', ""); if (p.isNotEmpty() && getDefinedPackage(p) == null) try { definePackage(p, null, null, null, null, null, null, null) } catch (_: IllegalArgumentException) {}
        return defineClass(n, t, 0, t.size)
    }

    companion object {
        private const val DE = "java/io/File"; private const val PARA = "estante/Arquivos"
        fun trocar(b: ByteArray): ByteArray {
            val e = DataInputStream(b.inputStream()); val cab = e.readInt(); val v = e.readInt(); val n = e.readUnsignedShort()
            val tipo = IntArray(n); val x = arrayOfNulls<ByteArray>(n); val s = arrayOfNulls<String>(n); val r = IntArray(n); val q = IntArray(n); var i = 1
            while (i < n) {
                tipo[i] = e.readUnsignedByte()
                when (tipo[i]) {
                    1 -> { val d = ByteArray(e.readUnsignedShort()); e.readFully(d); x[i] = d; s[i] = String(d) }
                    7, 8, 16, 19, 20 -> r[i] = e.readUnsignedShort()
                    9, 10, 11, 12, 17, 18 -> { r[i] = e.readUnsignedShort(); q[i] = e.readUnsignedShort() }
                    15 -> { r[i] = e.readUnsignedByte(); q[i] = e.readUnsignedShort() }
                    3, 4 -> { x[i] = ByteArray(4); e.readFully(x[i]!!) }
                    5, 6 -> { x[i] = ByteArray(8); e.readFully(x[i]!!); i++ }
                    else -> return b
                }
                i++
            }
            var mudou = false
            for (k in 1 until n) if (tipo[k] == 10 && s[r[r[k]]] == DE && s[r[q[k]]] == "createTempFile") { r[k] = n + 1; mudou = true }
            if (!mudou || n + 2 > 65535) return b
            val o = ByteArrayOutputStream(b.size + 32); val d = DataOutputStream(o); d.writeInt(cab); d.writeInt(v); d.writeShort(n + 2); i = 1
            while (i < n) {
                d.writeByte(tipo[i])
                when (tipo[i]) {
                    1 -> { d.writeShort(x[i]!!.size); d.write(x[i]!!) }
                    7, 8, 16, 19, 20 -> d.writeShort(r[i])
                    9, 10, 11, 12, 17, 18 -> { d.writeShort(r[i]); d.writeShort(q[i]) }
                    15 -> { d.writeByte(r[i]); d.writeShort(q[i]) }
                    else -> { d.write(x[i]!!); if (tipo[i] == 5 || tipo[i] == 6) i++ }
                }
                i++
            }
            d.writeByte(1); d.writeUTF(PARA); d.writeByte(7); d.writeShort(n)
            e.copyTo(d); return o.toByteArray()
        }
    }
}
