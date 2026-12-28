package app.csnext.diagnostic

import android.content.Context
import org.json.JSONObject
import java.io.File

/**
 * Diagnosis helpers for local runtime provisioning and Bridge startup.
 *
 * They read only app-private files and return plain-language (Indonesian)
 * messages so the product UI can show why the workspace is not ready yet.
 */
internal object RuntimeRecovery {
    data class Component(val name: String, val ready: Boolean)

    fun checklist(context: Context): List<Component> {
        val files = context.filesDir
        val prefix = File(files, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        return listOf(
            Component(
                "Bootstrap lokal (bash, proot)",
                File(prefix, "bin/bash").canExecute() &&
                    File(prefix, "bin/proot").canExecute() &&
                    File(prefix, "libexec/proot/loader").exists()
            ),
            Component("Sistem Debian ARM64", File(rootfs, "etc/os-release").isFile),
            Component("Mesin CS (Python)", File(files, "csengine/engine/bridge.py").isFile),
            Component("Cybara ARM64", File(files, "cybara/cybara").isFile),
            Component("Penanda runtime", File(files, "runtime-ready-v1").isFile)
        )
    }

    fun isRuntimeReady(context: Context): Boolean = checklist(context).all { it.ready }

    fun missingComponents(context: Context): List<String> =
        checklist(context).filterNot { it.ready }.map { it.name }

    fun bridgeLogTail(context: Context, maxLines: Int = 12): List<String> {
        val file = File(context.filesDir, "logs/cs-bridge.log")
        if (!file.isFile) return emptyList()
        return try {
            file.readLines(Charsets.UTF_8).filter { it.isNotBlank() }.takeLast(maxLines)
        } catch (_: Exception) {
            emptyList()
        }
    }

    fun lastBridgeFailure(context: Context): String? =
        bridgeLogTail(context, 200)
            .lastOrNull { it.contains("FAIL:", ignoreCase = true) }
            ?.trim()

    fun provisioningFailureText(context: Context, error: String): String = buildString {
        append(error.ifBlank { "Penyiapan ruang kerja gagal." })
        val missing = missingComponents(context)
        if (missing.isNotEmpty()) {
            append("\nKomponen belum lengkap: ").append(missing.joinToString(", "))
        }
        append("\nKomponen yang sudah terpasang tidak diulang. Periksa koneksi internet dan ruang penyimpanan, lalu tekan Coba lagi.")
    }

    fun interruptedProvisioningText(context: Context): String = buildString {
        append("Penyiapan ruang kerja terhenti sebelum selesai.")
        val missing = missingComponents(context)
        if (missing.isNotEmpty()) {
            append("\nKomponen belum lengkap: ").append(missing.joinToString(", "))
        }
        append("\nTekan Coba lagi untuk melanjutkan pemasangan.")
    }

    fun bridgeFailureText(context: Context, url: String, port: Int, token: String): String = buildString {
        append("Layanan lokal belum merespons di $url.")
        if (token.length < 32) {
            append("\nToken layanan lokal hilang atau terlalu pendek.")
        }
        if (port !in 1024..65535) {
            append("\nPort layanan lokal tidak valid: $port.")
        }
        val missing = missingComponents(context)
        if (missing.isNotEmpty()) {
            append("\nKomponen runtime belum lengkap: ").append(missing.joinToString(", "))
        }
        val bridge = RuntimeStatusStore.readBridge(context)
        if (bridge.first == "failed" && bridge.second.isNotBlank()) {
            append("\nStatus layanan: ").append(bridge.second)
        }
        val failure = lastBridgeFailure(context)
        if (failure != null) {
            append("\nLog terakhir: ").append(failure.take(300))
        }
        append("\nTekan Coba lagi untuk memulai ulang layanan lokal.")
    }
}

/** Durable state files for runtime provisioning and Bridge service health. */
internal object RuntimeStatusStore {
    enum class Phase { RUNNING, READY, FAILED }

    data class Snapshot(val phase: Phase?, val message: String, val error: String, val updatedMs: Long)

    private const val PROVISIONING_FILE = "runtime-provisioning.json"
    private const val BRIDGE_FILE = "runtime-bridge.json"

    private fun writeAtomically(file: File, text: String) {
        try {
            file.parentFile?.mkdirs()
            val tmp = File(file.parentFile, "${file.name}.tmp")
            tmp.writeText(text, Charsets.UTF_8)
            if (!tmp.renameTo(file)) {
                file.writeText(text, Charsets.UTF_8)
                tmp.delete()
            }
        } catch (_: Exception) {
            // State files are advisory; never crash the caller on a write failure.
        }
    }

    fun read(context: Context): Snapshot {
        val file = File(context.filesDir, PROVISIONING_FILE)
        if (!file.isFile) return Snapshot(null, "", "", 0L)
        return try {
            val json = JSONObject(file.readText(Charsets.UTF_8))
            val phase = runCatching { Phase.valueOf(json.optString("phase")) }.getOrNull()
            Snapshot(
                phase,
                json.optString("message"),
                json.optString("error"),
                json.optLong("updated_ms")
            )
        } catch (_: Exception) {
            Snapshot(null, "", "", 0L)
        }
    }

    fun write(context: Context, phase: Phase, message: String, error: String = "") {
        writeAtomically(
            File(context.filesDir, PROVISIONING_FILE),
            JSONObject()
                .put("phase", phase.name)
                .put("message", message)
                .put("error", error)
                .put("updated_ms", System.currentTimeMillis())
                .toString()
        )
    }

    fun clear(context: Context) {
        File(context.filesDir, PROVISIONING_FILE).delete()
    }

    fun writeBridge(context: Context, state: String, detail: String) {
        writeAtomically(
            File(context.filesDir, BRIDGE_FILE),
            JSONObject()
                .put("state", state)
                .put("detail", detail)
                .put("updated_ms", System.currentTimeMillis())
                .toString()
        )
    }

    fun readBridge(context: Context): Pair<String, String> {
        val file = File(context.filesDir, BRIDGE_FILE)
        if (!file.isFile) return "" to ""
        return try {
            val json = JSONObject(file.readText(Charsets.UTF_8))
            json.optString("state") to json.optString("detail")
        } catch (_: Exception) {
            "" to ""
        }
    }
}


/** User-facing setup stage derived from internal provisioning output. */
internal data class RuntimeSetupProgress(
    val step: Int,
    val title: String,
    val detail: String,
    val downloadPercent: Int? = null
)

/**
 * Keeps low-level shell output out of the product UI. Progress is reported as
 * named stages; a percentage is shown only when the downloader reports a real
 * byte-based percentage.
 */
internal object RuntimeSetupProgressMapper {
    const val TOTAL_STEPS = 7

    fun fromMessage(message: String): RuntimeSetupProgress {
        val value = message.trim()
        val normalized = value.lowercase()
        val percent = Regex("""cybara download:\s*(\\d+)%""", RegexOption.IGNORE_CASE)
            .find(value)?.groupValues?.getOrNull(1)?.toIntOrNull()?.coerceIn(0, 100)

        return when {
            "mengekstrak bootstrap" in normalized || "bootstrap sudah tersedia" in normalized ->
                RuntimeSetupProgress(1, "Menyiapkan fondasi Linux", "Mempersiapkan alat dasar ARM64 untuk menjalankan lingkungan Linux.")
            "pemeriksaan bootstrap" in normalized ->
                RuntimeSetupProgress(2, "Memeriksa komponen dasar", "Memastikan alat sistem dan pengelola paket siap digunakan.")
            "prepare-proot.sh" in normalized ->
                RuntimeSetupProgress(3, "Menyiapkan lingkungan PRoot", "Mengatur direktori dan konfigurasi agar Debian berjalan di dalam aplikasi.")
            "install-debian-rootfs.sh" in normalized ->
                RuntimeSetupProgress(4, "Memasang Debian ARM64", "Menyiapkan sistem Debian dan paket yang diperlukan. Tahap ini dapat memerlukan waktu dan jaringan internet.")
            "run-debian-proot-probe.sh" in normalized ->
                RuntimeSetupProgress(5, "Memeriksa Debian", "Memastikan lingkungan Debian dapat dijalankan dengan benar.")
            "cs engine" in normalized || "csengine" in normalized ->
                RuntimeSetupProgress(6, "Menyiapkan mesin Content Studio", "Memasang dan memeriksa komponen inti Content Studio.")
            "cybara download" in normalized || "downloading cybara" in normalized || "cybara v" in normalized ->
                RuntimeSetupProgress(
                    7,
                    "Menyiapkan komponen Agent",
                    if (percent != null) "Mengunduh komponen Agent dan memverifikasi integritas berkas."
                    else "Memeriksa komponen Agent untuk lingkungan lokal.",
                    percent
                )
            "runtime lokal siap" in normalized ->
                RuntimeSetupProgress(7, "Penyelesaian", "Seluruh komponen lokal sudah siap.")
            else ->
                RuntimeSetupProgress(4, "Menyiapkan Debian ARM64", "Pemasangan sistem lokal sedang berjalan. Detail teknis disembunyikan agar proses tetap mudah dipahami.")
        }
    }
}
