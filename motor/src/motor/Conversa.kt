package estante

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import java.io.FileOutputStream
import java.io.InputStream
import java.io.PrintStream

const val VERSAO = "0.1.0"
const val PROTOCOLO = 1
const val LINHA_MAXIMA = 8 * 1024 * 1024
val json = Json { ignoreUnknownKeys = true }
/** O leitor que as extensões recebem, com as mesmas opções do Mihon. */
val jsonDasExtensoes = Json { ignoreUnknownKeys = true; explicitNulls = false }

/** Uma linha de JSON por mensagem. A saída verdadeira fica só aqui; o que a extensão imprimir vai para o registro. */
object Conversa {
    private lateinit var sai: FileOutputStream
    private lateinit var entra: InputStream
    fun preparar() {
        sai = FileOutputStream(java.io.FileDescriptor.out)
        entra = System.`in`.buffered(1 shl 16)
        System.setIn(InputStream.nullInputStream())
        System.setOut(PrintStream(FileOutputStream(java.io.FileDescriptor.err), true, "UTF-8"))
        System.setErr(System.out)
    }
    fun mandar(b: JsonObjectBuilder.() -> Unit) {
        val l = (buildJsonObject(b).toString() + "\n").toByteArray()
        synchronized(sai) { sai.write(l) }
    }
    /** A próxima linha, ou null quando a Estante fechou. */
    fun ler(): JsonObject? {
        val b = java.io.ByteArrayOutputStream(512)
        while (true) {
            val c = entra.read()
            if (c < 0) return null
            if (c == 10) break
            if (b.size() >= LINHA_MAXIMA) error("linha grande demais")
            b.write(c)
        }
        return json.parseToJsonElement(b.toString("UTF-8")) as JsonObject
    }
}
