@file:Suppress("unused")
package android.icu.text

import java.text.CharacterIterator
import java.util.Locale

private fun CharacterIterator.texto(): String { val b = StringBuilder(); var c = first(); while (c != CharacterIterator.DONE || index < endIndex) { b.append(c); c = next() }; return b.toString() }

/** A ordem alfabética, com a do Java por baixo. */
abstract class Collator : Comparator<Any> {
    abstract fun compare(a: String, b: String): Int
    override fun compare(a: Any, b: Any) = compare(a as String, b as String)
    abstract fun setStrength(n: Int)
    abstract fun getStrength(): Int
    abstract fun setDecomposition(n: Int)
    abstract fun getDecomposition(): Int
    open fun freeze(): Collator = this
    companion object {
        const val PRIMARY = 0; const val SECONDARY = 1; const val TERTIARY = 2; const val QUATERNARY = 3; const val IDENTICAL = 15; const val NO_DECOMPOSITION = 16; const val CANONICAL_DECOMPOSITION = 17
        @JvmStatic fun getInstance(): Collator = getInstance(Locale.getDefault())
        @JvmStatic fun getInstance(l: Locale): Collator = RuleBasedCollator(java.text.Collator.getInstance(l))
    }
}
class RuleBasedCollator internal constructor(private val c: java.text.Collator) : Collator() {
    private var numeros = false; private var caixa = false
    private var forca = TERTIARY; private var decomposicao = NO_DECOMPOSITION
    init { c.strength = java.text.Collator.TERTIARY }
    override fun compare(a: String, b: String): Int {
        if (!numeros) return c.compare(a, b)
        // números pelo valor: "Capítulo 9" vem antes de "Capítulo 10"
        val x = PARTES.findAll(a).map { it.value }.toList(); val y = PARTES.findAll(b).map { it.value }.toList()
        for (i in 0 until minOf(x.size, y.size)) {
            val r = if (x[i][0].isDigit() && y[i][0].isDigit()) x[i].toBigInteger().compareTo(y[i].toBigInteger()) else c.compare(x[i], y[i])
            if (r != 0) return r
        }
        return x.size.compareTo(y.size)
    }
    override fun setStrength(n: Int) { forca = n; c.strength = if (n >= QUATERNARY) java.text.Collator.IDENTICAL else n }
    override fun getStrength() = forca
    override fun setDecomposition(n: Int) { decomposicao = n; c.decomposition = if (n == NO_DECOMPOSITION) java.text.Collator.NO_DECOMPOSITION else java.text.Collator.CANONICAL_DECOMPOSITION }
    override fun getDecomposition() = decomposicao
    fun setNumericCollation(v: Boolean) { numeros = v }
    fun getNumericCollation() = numeros
    fun setCaseLevel(v: Boolean) { caixa = v }
    fun isCaseLevel() = caixa
    private companion object { val PARTES = Regex("[0-9]+|[^0-9]+") }
}

/** As divisas entre letras, palavras e frases, pelas do Java. */
class BreakIterator internal constructor(private val b: java.text.BreakIterator, private val palavras: Boolean) {
    private var t = ""; private var antes = 0
    fun setText(s: String) { t = s; b.setText(s); antes = 0 }
    fun setText(s: CharacterIterator) = setText(s.texto())
    fun first(): Int { antes = 0; return b.first() }
    fun last() = b.last()
    fun current() = b.current()
    fun next(): Int { antes = b.current(); return b.next() }
    fun previous() = b.previous().also { antes = if (it > 0) b.preceding(it).also { _ -> b.isBoundary(it) } else 0 }
    fun following(n: Int) = b.following(n)
    fun preceding(n: Int) = b.preceding(n)
    fun isBoundary(n: Int) = b.isBoundary(n)
    /** O que é o trecho que acabou de passar: número, letras, ideogramas ou nada disso. */
    fun getRuleStatus(): Int {
        val fim = b.current(); if (!palavras || fim == DONE || antes >= fim) return WORD_NONE
        val s = t.substring(antes, fim)
        return when { s.any { Character.isIdeographic(it.code) } -> WORD_IDEO; s.any { it.isLetter() } -> WORD_LETTER; s.any { it.isDigit() } -> WORD_NUMBER; else -> WORD_NONE }
    }
    companion object {
        const val DONE = -1; const val WORD_NONE = 0; const val WORD_NUMBER = 100; const val WORD_LETTER = 200; const val WORD_KANA = 300; const val WORD_IDEO = 400
        @JvmStatic fun getCharacterInstance() = BreakIterator(java.text.BreakIterator.getCharacterInstance(), false)
        @JvmStatic fun getWordInstance() = BreakIterator(java.text.BreakIterator.getWordInstance(), true)
        @JvmStatic fun getSentenceInstance() = BreakIterator(java.text.BreakIterator.getSentenceInstance(), false)
        @JvmStatic fun getWordInstance(l: Locale) = BreakIterator(java.text.BreakIterator.getWordInstance(l), true)
        @JvmStatic fun getCharacterInstance(l: Locale) = BreakIterator(java.text.BreakIterator.getCharacterInstance(l), false)
    }
}

class Normalizer2 private constructor(private val forma: java.text.Normalizer.Form, private val minusculas: Boolean) {
    fun normalize(s: CharSequence): String = java.text.Normalizer.normalize(s, forma).let { if (minusculas) java.text.Normalizer.normalize(it.lowercase(Locale.ROOT), forma) else it }
    fun isNormalized(s: CharSequence) = normalize(s) == s.toString()
    companion object {
        @JvmStatic fun getNFCInstance() = Normalizer2(java.text.Normalizer.Form.NFC, false)
        @JvmStatic fun getNFDInstance() = Normalizer2(java.text.Normalizer.Form.NFD, false)
        @JvmStatic fun getNFKCInstance() = Normalizer2(java.text.Normalizer.Form.NFKC, false)
        @JvmStatic fun getNFKDInstance() = Normalizer2(java.text.Normalizer.Form.NFKD, false)
        @JvmStatic fun getNFKCCasefoldInstance() = Normalizer2(java.text.Normalizer.Form.NFKC, true)
    }
}

/** Procura um texto dentro de outro pela mesma régua do Collator (sem acento e sem maiúscula, quando ela é a mais frouxa). */
class StringSearch(private var p: String, alvo: CharacterIterator, private val c: RuleBasedCollator) {
    constructor(p: String, alvo: String) : this(p, java.text.StringCharacterIterator(alvo), Collator.getInstance() as RuleBasedCollator)
    private var t = alvo.texto(); private var onde = DONE; private var tamanho = 0; private var sobre = false
    fun setPattern(s: String) { p = s; onde = DONE }
    fun getPattern() = p
    fun setTarget(s: CharacterIterator) { t = s.texto(); onde = DONE }
    fun setOverlapping(v: Boolean) { sobre = v }
    fun isOverlapping() = sobre
    fun getMatchStart() = onde
    fun getMatchLength() = tamanho
    fun getMatchedText(): String? = if (onde == DONE) null else t.substring(onde, onde + tamanho)
    fun first() = de(0)
    fun next() = if (onde == DONE) DONE else de(onde + if (sobre) 1 else maxOf(1, tamanho))
    private fun de(i: Int): Int {
        if (p.isNotEmpty()) for (a in i..t.length) for (n in intArrayOf(p.length, p.length - 1, p.length + 1, p.length + 2))
            if (n > 0 && a + n <= t.length && c.compare(t.substring(a, a + n), p) == 0) { onde = a; tamanho = n; return a }
        onde = DONE; tamanho = 0; return DONE
    }
    companion object { const val DONE = -1 }
}
