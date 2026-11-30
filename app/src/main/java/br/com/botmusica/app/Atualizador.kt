package br.com.botmusica.app

import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.webkit.JavascriptInterface
import android.widget.Toast
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File

/**
 * Ponte do painel com o instalador do Android.
 *
 * O backend baixa o APK e confere o SHA-256; aqui só se abre o instalador — o
 * Android sempre pede confirmação ao usuário, então nada é instalado sozinho.
 */
class Atualizador(private val activity: MainActivity) {

    /** Versão instalada, usada pelo painel e gravada em versao.json para o Python. */
    fun versaoJson(): String {
        val info = activity.packageManager.getPackageInfo(activity.packageName, 0)
        val code = if (Build.VERSION.SDK_INT >= 28) info.longVersionCode
        else @Suppress("DEPRECATION") info.versionCode.toLong()
        return JSONObject()
            .put("versao", info.versionName ?: "")
            .put("code", code)
            .put("plataforma", "android")
            .toString()
    }

    /** Grava a versão atual para o backend Python consultar sem depender do WebView. */
    fun gravarVersao(pastaDados: File) {
        runCatching {
            pastaDados.mkdirs()
            File(pastaDados, "versao.json").writeText(versaoJson())
        }
    }

    @JavascriptInterface
    fun versao(): String = versaoJson()

    @JavascriptInterface
    fun abrirLink(url: String) {
        if (!URL_OK.matches(url)) return
        runCatching {
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        }.onFailure { aviso("Não foi possível abrir o navegador.") }
    }

    /** Abre o instalador de pacotes para o APK já baixado e verificado. */
    @JavascriptInterface
    fun instalar(caminho: String) {
        activity.runOnUiThread {
            val arquivo = File(caminho)
            val raiz = activity.filesDir.canonicalFile
            val alvo = runCatching { arquivo.canonicalFile }.getOrNull()
            if (alvo == null || !alvo.path.startsWith(raiz.path) || !alvo.name.endsWith(".apk")) {
                aviso("Arquivo de atualização inválido.")
                return@runOnUiThread
            }
            if (!alvo.isFile || alvo.length() < 1024) {
                aviso("Baixe a atualização antes de instalar.")
                return@runOnUiThread
            }
            if (Build.VERSION.SDK_INT >= 26 &&
                !activity.packageManager.canRequestPackageInstalls()
            ) {
                aviso("Autorize o VYBE a instalar apps e toque em instalar de novo.")
                runCatching {
                    activity.startActivity(
                        Intent(
                            Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:${activity.packageName}")
                        )
                    )
                }
                return@runOnUiThread
            }
            try {
                val uri = FileProvider.getUriForFile(
                    activity, "${activity.packageName}.fileprovider", alvo
                )
                val intent = Intent(Intent.ACTION_VIEW).apply {
                    setDataAndType(uri, "application/vnd.android.package-archive")
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                activity.startActivity(intent)
            } catch (e: Exception) {
                aviso("Não foi possível abrir o instalador: ${e.message ?: "erro desconhecido"}")
            }
        }
    }

    private fun aviso(msg: String) {
        Toast.makeText(activity, msg, Toast.LENGTH_LONG).show()
    }

    private companion object {
        val URL_OK = Regex("https://[A-Za-z0-9._~:/?#\\[\\]@!$&'()*+,;=%-]{4,300}")
    }
}
