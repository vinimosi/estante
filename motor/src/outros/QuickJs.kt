@file:Suppress("unused", "UNUSED_PARAMETER")
package app.cash.quickjs

import estante.Executor
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

class QuickJsException(m: String?, j: String? = null) : RuntimeException(m)

/** Executa JavaScript avulso, sem página e sem rede: quem executa é o navegador da Estante, numa aba vazia. */
class QuickJs private constructor(private val e: Executor) : java.io.Closeable {
    fun evaluate(js: String): Any? = evaluate(js, "?")
    fun evaluate(js: String, nome: String): Any? {
        // o erro do script precisa chegar com o texto dele
        val r = e.executar("(()=>{try{const v=(0,eval)(${JsonPrimitive(js)});return{v:typeof v==='function'||typeof v==='object'&&v!==null&&!Array.isArray(v)?null:v,i:Number.isInteger(v)}}catch(x){return{e:String(x)}}})()")
        val o = estante.json.parseToJsonElement(r) as? kotlinx.serialization.json.JsonObject ?: return null
        o["e"]?.let { throw QuickJsException((it as JsonPrimitive).content) }
        return valor(o["v"])
    }
    fun compile(js: String, nome: String): ByteArray = js.toByteArray()
    fun execute(b: ByteArray): Any? = evaluate(String(b))
    private fun valor(v: JsonElement?): Any? = when (v) {
        null, JsonNull -> null
        is JsonArray -> v.map { valor(it) }.toTypedArray()
        is JsonPrimitive -> if (v.isString) v.content else v.booleanOrNull ?: v.intOrNull ?: v.content.toDoubleOrNull()
        else -> null
    }
    override fun close() = e.close()
    companion object { @JvmStatic fun create() = QuickJs(Executor()) }
}
