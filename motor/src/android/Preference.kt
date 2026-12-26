@file:Suppress("unused", "UNUSED_PARAMETER")
package androidx.preference

import android.content.Context
import android.widget.EditText

open class Preference(private val c: Context?) {
    fun interface OnPreferenceChangeListener { fun onPreferenceChange(p: Preference, v: Any?): Boolean }
    fun interface OnPreferenceClickListener { fun onPreferenceClick(p: Preference): Boolean }
    private var chave: String? = null
    private var titulo: CharSequence? = null
    private var resumo: CharSequence? = null
    var padrao: Any? = null; private set
    var ligada = true; private set
    var visivel = true; private set
    var ouve: OnPreferenceChangeListener? = null; private set
    fun getContext() = c
    fun getKey() = chave
    fun setKey(k: String?) { chave = k }
    fun getTitle() = titulo
    fun setTitle(t: CharSequence?) { titulo = t }
    open fun getSummary() = resumo
    open fun setSummary(t: CharSequence?) { resumo = t }
    fun setDefaultValue(v: Any?) { padrao = v }
    fun setEnabled(b: Boolean) { ligada = b }
    fun setVisible(b: Boolean) { visivel = b }
    fun setOnPreferenceChangeListener(l: OnPreferenceChangeListener?) { ouve = l }
    fun setOnPreferenceClickListener(l: OnPreferenceClickListener?) {}
}
class PreferenceScreen(private val c: Context) {
    val itens = ArrayList<Preference>()
    fun addPreference(p: Preference) = itens.add(p)
    fun getContext() = c
}
abstract class DialogPreference(c: Context?) : Preference(c) {
    private var t: CharSequence? = null
    private var m: CharSequence? = null
    fun getDialogTitle() = t
    fun setDialogTitle(s: CharSequence?) { t = s }
    fun getDialogMessage() = m
    fun setDialogMessage(s: CharSequence?) { m = s }
}
open class EditTextPreference(c: Context?) : DialogPreference(c) {
    fun interface OnBindEditTextListener { fun onBindEditText(e: EditText) }
    private var texto: String? = null
    var campo: OnBindEditTextListener? = null; private set
    fun getText() = texto
    fun setText(s: String?) { texto = s }
    fun setOnBindEditTextListener(l: OnBindEditTextListener?) { campo = l }
}
open class ListPreference(c: Context?) : Preference(c) {
    private var e: Array<CharSequence>? = null
    private var v: Array<CharSequence>? = null
    private var atual: String? = null
    fun getEntries() = e
    fun setEntries(x: Array<CharSequence>?) { e = x }
    fun getEntryValues() = v
    fun setEntryValues(x: Array<CharSequence>?) { v = x }
    fun findIndexOfValue(s: String?) = v?.indexOfFirst { it.toString() == s } ?: -1
    fun getValue() = atual
    fun setValue(s: String?) { atual = s }
    fun setValueIndex(i: Int) { atual = v?.getOrNull(i)?.toString() }
    fun getEntry() = e?.getOrNull(findIndexOfValue(atual))
}
open class MultiSelectListPreference(c: Context?) : DialogPreference(c) {
    private var e: Array<CharSequence>? = null
    private var v: Array<CharSequence>? = null
    private var atuais: Set<String> = emptySet()
    fun getEntries() = e
    fun setEntries(x: Array<CharSequence>?) { e = x }
    fun getEntryValues() = v
    fun setEntryValues(x: Array<CharSequence>?) { v = x }
    fun getValues() = atuais
    fun setValues(s: Set<String>?) { atuais = s ?: emptySet() }
    fun findIndexOfValue(s: String?) = v?.indexOfFirst { it.toString() == s } ?: -1
}
open class TwoStatePreference(c: Context?) : Preference(c) {
    private var marcada = false
    private var sim: CharSequence? = null
    private var nao: CharSequence? = null
    fun isChecked() = marcada
    fun setChecked(b: Boolean) { marcada = b }
    fun getSummaryOn() = sim
    fun setSummaryOn(s: CharSequence?) { sim = s }
    fun getSummaryOff() = nao
    fun setSummaryOff(s: CharSequence?) { nao = s }
    fun getDisableDependentsState() = false
    fun setDisableDependentsState(b: Boolean) {}
}
open class SwitchPreferenceCompat(c: Context?) : TwoStatePreference(c)
open class CheckBoxPreference(c: Context?) : TwoStatePreference(c)
