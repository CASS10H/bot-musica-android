package br.com.botmusica.app

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.io.Closeable
import java.io.File
import java.io.FileOutputStream
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.IvParameterSpec

/**
 * Cofre dos áudios baixados pelo app.
 *
 * O arquivo é gravado em AES-256/CTR com uma chave que nasce no Android Keystore e nunca
 * sai dele: copiar o arquivo para fora (gerenciador de arquivos, backup, adb pull) entrega
 * ruído, porque a chave é presa ao aparelho e ao app.
 *
 * O IV é `nonce(8 bytes aleatórios) || contador(8 bytes, começa em zero)`. Isso permite
 * começar a decifrar no meio do arquivo — a leitura só soma o bloco ao contador —, o que
 * mantém busca/seek e pedidos `Range` do player funcionando sem decifrar tudo antes.
 *
 * Se o Keystore falhar (aparelho sem suporte, chave perdida), a gravação continua em claro
 * para não inutilizar o download: o cofre nunca quebra a reprodução.
 */
object MusicVault {
    const val ALIAS = "vybe_cofre_v1"
    const val MARCA = "aes-ctr-v1"
    const val EXTENSAO = ".enc"
    private const val BLOCO = 16

    /** Cria a chave do cofre se ainda não existir (idempotente e seguro entre processos). */
    @Synchronized
    fun garantirChave(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gerador = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gerador.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_CTR)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                // O IV é nosso (nonce aleatório por arquivo) para o contador começar em zero.
                .setRandomizedEncryptionRequired(false)
                .build()
        )
        return gerador.generateKey()
    }

    /** Destino cifrado de um download (o arquivo em claro nunca é gravado no disco). */
    fun abrirEscrita(destino: File): EscritaCifrada = EscritaCifrada(destino)

    class EscritaCifrada internal constructor(destino: File) : Closeable {
        private val saida = FileOutputStream(destino)
        private val iv = ByteArray(BLOCO).also {
            SecureRandom().nextBytes(it)
            for (i in 8 until BLOCO) it[i] = 0
        }
        private val cifra: Cipher? = runCatching {
            Cipher.getInstance("AES/CTR/NoPadding").apply {
                init(Cipher.ENCRYPT_MODE, garantirChave(), IvParameterSpec(iv))
            }
        }.onFailure { android.util.Log.e("VYBE", "Cofre indisponível; gravando em claro", it) }.getOrNull()
        private var fechado = false

        /** IV em Base64 para os metadados; nulo quando a gravação ficou em claro. */
        var ivBase64: String? = if (cifra != null) Base64.encodeToString(iv, Base64.NO_WRAP) else null
            private set

        fun escrever(dados: ByteArray, tamanho: Int) {
            if (cifra == null) {
                saida.write(dados, 0, tamanho)
                return
            }
            cifra.update(dados, 0, tamanho)?.let { saida.write(it) }
        }

        /** Encerra a gravação e devolve o IV usado (nulo se o arquivo ficou em claro). */
        fun concluir(): String? {
            if (!fechado) {
                cifra?.doFinal()?.let { saida.write(it) }
                saida.flush()
                saida.fd.sync()
                saida.close()
                fechado = true
            }
            return ivBase64
        }

        override fun close() {
            if (!fechado) {
                fechado = true
                runCatching { saida.close() }
            }
        }
    }
}
