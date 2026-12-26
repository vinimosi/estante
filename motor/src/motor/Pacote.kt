package estante

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add
import org.w3c.dom.Element
import java.io.File
import java.security.MessageDigest
import java.util.jar.JarFile
import javax.xml.XMLConstants
import javax.xml.parsers.DocumentBuilderFactory

class Recusado(m: String) : Exception(m)

/** O que o pacote diz de si, lido sem executar nada dele. */
class Pacote(val arq: File) {
    val pacote: String; val versao: String; val codigo: Long; val nome: String; val lib: String; val classes: List<String>; val adulto: Boolean
    val permissoes: List<String>; val chaves: Set<String>; val faltam: List<String>

    init {
        JarFile(arq, true).use { j ->
            var total = 0L; val b = ByteArray(1 shl 16); var de: Set<String>? = null; val usa = sortedSetOf<String>()
            val es = j.entries().toList()
            if (es.size > 20_000) throw Recusado("pacote com arquivos demais")
            if (es.map { it.name }.toSet().size != es.size) throw Recusado("pacote com nomes repetidos")
            for (e in es) {
                if (e.isDirectory) continue
                val o = java.io.ByteArrayOutputStream()
                try { j.getInputStream(e).use { i -> while (true) { val n = i.read(b); if (n < 0) break; total += n; if (total > 200L shl 20) throw Recusado("pacote grande demais"); if (e.name.endsWith(".class")) o.write(b, 0, n) } } }
                catch (x: SecurityException) { throw Recusado("conteúdo diferente do que foi assinado") }
                if (e.name.endsWith(".class")) {
                    val s = o.toString(Charsets.ISO_8859_1)
                    val cronet = "keiyoushi.lib.cronet" in s && "cronet-runtime.apk" in s
                    for ((k, v) in NAO_TEM) if (k in s && !(cronet && (k == "dalvik/system/DexClassLoader" || k == "dalvik/system/PathClassLoader"))) usa += v
                }
                val u = e.name.uppercase()
                if (u.startsWith("META-INF/") && u.count { it == '/' } == 1 && (u.endsWith(".MF") || u.endsWith(".SF") || u.endsWith(".RSA") || u.endsWith(".DSA") || u.endsWith(".EC"))) continue
                // cada arquivo precisa estar assinado, e todos pelas mesmas chaves
                val c = e.codeSigners?.map { resumo(it.signerCertPath.certificates[0].encoded) }?.toSet() ?: throw Recusado("parte do pacote não está assinada")
                if (de == null) de = c else if (de != c) throw Recusado("pacote assinado por mais de uma chave")
            }
            chaves = de ?: throw Recusado("pacote vazio"); faltam = usa.toList()
            val m = j.getJarEntry("AndroidManifest.xml") ?: throw Recusado("pacote sem identificação")
            if (m.size > 1 shl 20) throw Recusado("identificação grande demais")
            val f = DocumentBuilderFactory.newInstance().apply { setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true) }
            val r = j.getInputStream(m).use { f.newDocumentBuilder().parse(it).documentElement }
            fun todos(t: String) = r.getElementsByTagName(t).let { l -> (0 until l.length).map { l.item(it) as Element } }
            val dados = todos("meta-data").associate { it.getAttribute("android:name") to it.getAttribute("android:value") }
            pacote = r.getAttribute("package"); versao = r.getAttribute("android:versionName"); codigo = r.getAttribute("android:versionCode").toLong()
            nome = dados["tachiyomix.name"] ?: todos("application").firstOrNull()?.getAttribute("android:label").orEmpty().removePrefix("Tachiyomi: ")
            lib = dados["tachiyomix.extensionLib"] ?: versao.substringBeforeLast('.')
            classes = dados["tachiyomi.extension.class"].orEmpty().split(";").map { it.trim() }.filter { it.isNotEmpty() }.map { if (it.startsWith(".")) pacote + it else it }
            adulto = dados["tachiyomi.extension.nsfw"] == "1"
            permissoes = todos("uses-permission").map { it.getAttribute("android:name") }
        }
    }
    fun json(): JsonObject = buildJsonObject {
        put("pacote", pacote); put("versao", versao); put("codigo", codigo); put("nome", nome); put("lib", lib); put("adulto", adulto)
        putJsonArray("chaves") { chaves.forEach { add(it) } }; putJsonArray("permissoes") { permissoes.forEach { add(it) } }; putJsonArray("faltam") { faltam.forEach { add(it) } }
    }
    companion object {
        /** O que vale contar antes de instalar. As três primeiras a Estante tem, com um porém que a tela explica; as outras ela não tem. */
        val NAO_TEM = mapOf("android/webkit/WebView" to "navegador embutido", "app/cash/quickjs" to "navegador embutido", "android/graphics/Canvas" to "desenho do Android",
            "dalvik/system/DexClassLoader" to "programas baixados depois de instalar", "dalvik/system/PathClassLoader" to "programas baixados depois de instalar", "me/zhanghai/android/libarchive" to "o leitor de arquivos compactados do Mihon", "android/media/MediaMetadataRetriever" to "o leitor de vídeo do Android")
        fun resumo(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }
    }
}
