package app.csnext.diagnostic

import android.content.Context
import android.util.Base64
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.spec.GCMParameterSpec

/**
 * Encrypts provider credentials with a non-exportable Android Keystore AES key.
 * Only the ciphertext is stored in app-private preferences; the key never
 * leaves Android Keystore. Backup is disabled for this app.
 */
internal object ProviderSecretStore {
    private const val KEY_ALIAS = "csnext.provider.credentials.v1"
    private const val PREFS_NAME = "csnext_provider_secrets"
    private const val CIPHER_KEY = "provider_api_key_v1"
    private const val PROVIDER_KEY = "provider_id_v1"
    private const val MODEL_KEY = "provider_model_v1"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val IV_BYTES = 12
    private const val TAG_BITS = 128

    fun readProvider(context: Context): String = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        .getString(PROVIDER_KEY, "groq") ?: "groq"

    fun readModel(context: Context): String = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        .getString(MODEL_KEY, "llama-3.3-70b-versatile") ?: "llama-3.3-70b-versatile"

    fun read(context: Context): String? {
        val encoded = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(CIPHER_KEY, null) ?: return null
        return try {
            val packed = Base64.decode(encoded, Base64.NO_WRAP)
            require(packed.size > IV_BYTES + 16)
            val iv = packed.copyOfRange(0, IV_BYTES)
            val ciphertext = packed.copyOfRange(IV_BYTES, packed.size)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getKey(), GCMParameterSpec(TAG_BITS, iv))
            cipher.doFinal(ciphertext).toString(Charsets.UTF_8).takeIf { it.isNotBlank() }
        } catch (_: Exception) {
            clear(context)
            null
        }
    }

    fun save(context: Context, apiKey: String, provider: String, model: String) {
        require(provider in setOf("groq", "openrouter", "google", "z.ai")) { "Provider tidak didukung" }
        require(model.isNotBlank() && model.length <= 200) { "Model tidak valid" }
        require(apiKey.isNotBlank()) { "API key kosong" }
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getKey())
        val encrypted = cipher.doFinal(apiKey.toByteArray(Charsets.UTF_8))
        val packed = cipher.iv + encrypted
        val encoded = Base64.encodeToString(packed, Base64.NO_WRAP)
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(CIPHER_KEY, encoded)
            .putString(PROVIDER_KEY, provider)
            .putString(MODEL_KEY, model)
            .apply()
    }

    fun clear(context: Context) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().remove(CIPHER_KEY).remove(PROVIDER_KEY).remove(MODEL_KEY).apply()
        try {
            KeyStore.getInstance("AndroidKeyStore").apply { load(null) }.deleteEntry(KEY_ALIAS)
        } catch (_: Exception) {
            // Clearing stored ciphertext remains best-effort if Keystore is unavailable.
        }
    }

    private fun getKey(): java.security.Key {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = store.getKey(KEY_ALIAS, null)
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }
}
