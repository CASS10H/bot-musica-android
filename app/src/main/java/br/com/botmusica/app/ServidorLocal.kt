package br.com.botmusica.app

import android.content.Context
import java.net.ServerSocket

/**
 * Porta do backend Python local.
 *
 * A 8000 é a preferida, mas pode estar ocupada por outro app; nesse caso escolhemos
 * uma porta livre e guardamos aqui, para o WebView, o player e os downloads usarem
 * sempre o mesmo endereço.
 */
object ServidorLocal {
    private const val PREFS = "vybe_servidor"
    private const val CHAVE = "porta"
    const val PADRAO = 8000

    @Volatile
    var porta: Int = PADRAO
        private set

    private var escolhida = false

    fun carregar(context: Context) {
        porta = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getInt(CHAVE, PADRAO)
    }

    /** Escolhe a porta uma única vez por processo (tela e serviço pedem a mesma). */
    @Synchronized
    fun escolher(context: Context): Int {
        if (escolhida) return porta
        for (candidata in linkedSetOf(porta, PADRAO)) {
            if (livre(candidata)) {
                definir(context, candidata)
                escolhida = true
                return candidata
            }
        }
        val alternativa = try { ServerSocket(0).use { it.localPort } } catch (_: Exception) { PADRAO }
        definir(context, alternativa)
        escolhida = true
        return alternativa
    }

    fun definir(context: Context, valor: Int) {
        porta = valor
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putInt(CHAVE, valor).apply()
    }

    fun url(caminho: String = ""): String = "http://127.0.0.1:$porta$caminho"

    private fun livre(valor: Int): Boolean = try {
        ServerSocket(valor).use { true }
    } catch (_: Exception) {
        false
    }
}
