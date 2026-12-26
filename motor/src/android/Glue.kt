@file:Suppress("unused")
package org.chromium.support_lib_glue

import android.webkit.WebView
import java.lang.reflect.InvocationHandler
import java.lang.reflect.InvocationTargetException
import java.lang.reflect.Method

/**
 * A parte do Chromium que a biblioteca androidx.webkit (e o núcleo do Keiyoushi) procura dentro do WebView. Só anuncia o que o navegador
 * da Estante faz de verdade: o que não está em TEM a extensão trata como um WebView mais antigo.
 */
object SupportLibReflectionUtil {
    @JvmStatic fun createWebViewProviderFactory(): InvocationHandler = Fabrica
    private val TEM = arrayOf("MUTE_AUDIO", "MULTI_PROFILE", "CUSTOM_REQUEST_HEADERS", "DOCUMENT_START_SCRIPT:1", "JS_INJECTION_IN_FRAME_AND_WORLD", "WEB_MESSAGE_LISTENER", "WEB_MESSAGE_ARRAY_BUFFER")

    private abstract class Cabo : InvocationHandler {
        final override fun invoke(p: Any?, m: Method, a: Array<out Any?>?): Any? = when (m.name) {
            "equals" -> p === a?.getOrNull(0); "hashCode" -> System.identityHashCode(p); "toString" -> javaClass.simpleName
            else -> faz(m.name, a ?: emptyArray())
        }
        abstract fun faz(n: String, a: Array<out Any?>): Any?
        fun nao(n: String): Nothing = throw UnsupportedOperationException("o navegador da Estante não tem $n")
    }
    @Suppress("UNCHECKED_CAST") private fun lista(x: Any?) = (x as Array<String>).toList()
    private val REGRA = Regex("""\*|[a-z][a-z0-9+.-]*://(\*\.)?(\[[0-9a-fA-F:.]+]|[^/*:?#\s]+)(:\d{1,5})?""", RegexOption.IGNORE_CASE)
    private fun origens(x: Any?) = lista(x).onEach { require(REGRA.matches(it)) { "allowedOriginRules $it is invalid" } }
    private fun nome(x: Any?) = (x as String).also { require(Regex("[A-Za-z_$][\\w$]*").matches(it)) { "jsObjectName $it is not a valid JavaScript identifier." } }

    private object Fabrica : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? = when (n) {
            "getSupportedFeatures" -> TEM.clone()
            "createWebView" -> Vista(a[0] as WebView)
            "getWebkitToCompatConverter" -> object : Cabo() { override fun faz(n: String, a: Array<out Any?>) = nao(n) }
            else -> nao(n)
        }
    }
    private class Tira(private val f: () -> Unit) : Cabo() { override fun faz(n: String, a: Array<out Any?>): Any? { if (n == "remove") f() else nao(n); return null } }

    private val mundos = LinkedHashMap<String, Int>().apply { put("", 0) }
    private class Vista(private val v: WebView) : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? {
            when (n) {
                "setAudioMuted" -> {} // o navegador da Estante nunca faz som
                "isAudioMuted" -> return true
                "getProfile" -> return Perfil(v)
                "getJavaScriptWorld" -> return synchronized(mundos) { mundos.getOrPut(a[0] as String) { mundos.size } } // o número do mundo; quem o separa é o nome
                "addDocumentStartJavaScript" -> return Tira(v.script(a[0] as String, origens(a[1]), "", false))
                "addJavaScriptOnEvent" -> return Tira(v.script(a[0] as String, origens(a[1]), a[3] as String, a[2] == 1))
                "addWebMessageListener" -> {
                    val x = nome(a[0]); val m = a.getOrNull(3) as? String ?: ""; val ouve = a[2] as InvocationHandler
                    v.ponte(WebView.Ponte(x, origens(a[1]), m) { t, o, principal, quadro -> chamar(ouve, v, Recado(t), android.net.Uri.parse(o), principal, Resposta(v, x, quadro)) })
                }
                "removeWebMessageListener" -> v.tirarPonte(a[0] as String)
                "getWebViewClient" -> return v.getWebViewClient()
                "getWebChromeClient" -> return v.getWebChromeClient()
                else -> nao(n)
            }
            return null
        }
    }
    private class Perfil(private val v: WebView) : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? {
            when (n) {
                "getName" -> return "Default"
                "getCookieManager" -> return android.webkit.CookieManager.getInstance()
                "addOriginMatchedHeader" -> v.cabecalho(a[0] as String, a[1] as String, (a[2] as Set<*>).map { it.toString() }.onEach { require(REGRA.matches(it)) { "allowedOriginRules $it is invalid" } })
                "clearOriginMatchedHeader" -> v.cabecalho(a[0] as String, null, emptyList())
                else -> nao(n)
            }
            return null
        }
    }
    private class Recado(private val t: String) : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? = when (n) {
            "getSupportedFeatures" -> arrayOf("WEB_MESSAGE_ARRAY_BUFFER"); "getMessagePayload" -> Conteudo(t); "getData" -> t; "getPorts" -> emptyArray<InvocationHandler>(); else -> nao(n)
        }
    }
    private class Conteudo(private val t: String) : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? = when (n) { "getSupportedFeatures" -> emptyArray<String>(); "getType" -> 0; "getAsString" -> t; "getAsArrayBuffer" -> t.toByteArray(); else -> nao(n) }
    }
    private class Resposta(private val v: WebView, private val nome: String, private val quadro: String) : Cabo() {
        override fun faz(n: String, a: Array<out Any?>): Any? {
            when (n) {
                "getSupportedFeatures" -> return arrayOf("WEB_MESSAGE_ARRAY_BUFFER")
                "postMessage" -> v.recado(nome, quadro, a[0] as String)
                "postMessageWithPayload" -> nao(n)
                "executeJavaScript" -> { val c = a.getOrNull(1) as? InvocationHandler; v.executar(a[0] as String, quadro) { certo, t -> if (c != null) if (certo) uma(c, "onSuccess", t) else uma(c, "onFailure", "o script deu erro") } }
                else -> nao(n)
            }
            return null
        }
    }

    // Quem recebe do outro lado espera um método de interface: estas têm os nomes dos métodos do Chromium.
    private interface Ouvinte { fun onPostMessage(v: Any?, m: Any?, o: Any?, principal: Any?, r: Any?); fun onSuccess(x: Any?); fun onFailure(x: Any?) }
    private fun metodo(n: String) = Ouvinte::class.java.methods.first { it.name == n }
    private fun chamar(h: InvocationHandler, vararg a: Any?) { faz(h, "onPostMessage", *a) }
    private fun uma(h: InvocationHandler, n: String, x: Any?) { faz(h, n, x) }
    private fun faz(h: InvocationHandler, n: String, vararg a: Any?) { try { h.invoke(h, metodo(n), arrayOf(*a)) } catch (e: InvocationTargetException) { throw e.targetException } }
}
