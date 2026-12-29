package app.csnext.diagnostic

import android.content.Context
import android.os.StatFs
import android.system.Os
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.zip.ZipInputStream

/**
 * Handles app-owned provisioning of CS-next's Python engine (bundled in APK
 * assets as csengine.zip) and the pinned Cybara Linux ARM64 sidecar binary
 * (downloaded over HTTPS with SHA-256 verification).
 *
 * Users do not need ADB, Termux, or manual file copying.
 */
object RuntimeProvisioner {
    const val CYBARA_VERSION = "1.0.2628"
    const val CYBARA_ARM64_URL =
        "https://github.com/metaspartan/cybara/releases/download/v$CYBARA_VERSION/cybara-v$CYBARA_VERSION-linux-arm64-cli"
    const val CYBARA_ARM64_SHA256 =
        "d3db648a9abb19c6a1d19e81b70163daefc46974fec5d0bbfd138e5939a1eede"
    private const val MIN_CYBARA_FREE_BYTES = 420L * 1024L * 1024L
    private const val MAX_CYBARA_DOWNLOAD_BYTES = 350L * 1024L * 1024L
    private const val MAX_REDIRECTS = 5
    private const val ENGINE_STAMP_FILE = ".csengine.sha256"

    fun ensureCsEngine(context: Context, log: (String) -> Unit = {}): File {
        val target = File(context.filesDir, "csengine")
        val stampFile = File(target, ENGINE_STAMP_FILE)
        val assetDigest = digestAsset(context, "csengine.zip")
        val bridgeFile = File(target, "engine/bridge.py")
        val mcpFile = File(target, "engine/cs_mcp_server.py")
        if (bridgeFile.isFile && mcpFile.isFile && stampFile.isFile &&
            stampFile.readText(Charsets.UTF_8).trim() == assetDigest
        ) {
            log("CS engine already up to date.")
            return target
        }

        val staging = File(context.filesDir, "csengine-staging")
        staging.deleteRecursively()
        check(staging.mkdirs()) { "Cannot create csengine staging directory" }
        try {
            val baseCanonical = staging.canonicalFile
            var fileCount = 0
            context.assets.open("csengine.zip").use { raw ->
                ZipInputStream(raw).use { zip ->
                    val buffer = ByteArray(16 * 1024)
                    var entry = zip.nextEntry
                    while (entry != null) {
                        val name = entry.name
                        require(name.isNotBlank() && !name.startsWith("/") && !name.contains('\\')) {
                            "Invalid csengine entry path: $name"
                        }
                        require(name.split('/').none { it == ".." }) {
                            "Unsafe csengine entry path: $name"
                        }
                        val outFile = File(baseCanonical, name).canonicalFile
                        require(outFile.path.startsWith(baseCanonical.path + File.separator)) {
                            "csengine entry escapes staging dir: $name"
                        }
                        if (entry.isDirectory) {
                            outFile.mkdirs()
                        } else {
                            outFile.parentFile?.mkdirs()
                            FileOutputStream(outFile).use { out ->
                                var count = zip.read(buffer)
                                while (count >= 0) {
                                    if (count > 0) out.write(buffer, 0, count)
                                    count = zip.read(buffer)
                                }
                            }
                            fileCount++
                        }
                        zip.closeEntry()
                        entry = zip.nextEntry
                    }
                }
            }
            check(File(staging, "engine/bridge.py").isFile) { "csengine.zip is missing engine/bridge.py" }
            check(File(staging, "engine/cs_mcp_server.py").isFile) { "csengine.zip is missing engine/cs_mcp_server.py" }
            File(staging, ENGINE_STAMP_FILE).writeText(assetDigest + "\n", Charsets.UTF_8)

            val backup = File(context.filesDir, "csengine-old")
            backup.deleteRecursively()
            val hadPreviousEngine = target.exists()
            if (hadPreviousEngine) {
                check(target.renameTo(backup)) {
                    "Cannot preserve the existing CS engine before updating it"
                }
            }
            if (!staging.renameTo(target)) {
                if (hadPreviousEngine && backup.exists() && !backup.renameTo(target)) {
                    log("FAIL: new CS engine could not be activated and the previous engine remains in csengine-old.")
                }
                throw IllegalStateException("Cannot activate extracted CS engine")
            }
            backup.deleteRecursively()
            log("CS engine extracted ($fileCount files).")
            return target
        } finally {
            if (staging.exists()) staging.deleteRecursively()
        }
    }

    fun isCybaraInstalled(context: Context): Boolean {
        val bin = File(context.filesDir, "cybara/cybara")
        return bin.isFile && bin.canExecute() && sha256File(bin) == CYBARA_ARM64_SHA256
    }

    fun ensureCybaraBinary(context: Context, log: (String) -> Unit = {}): File {
        val destDir = File(context.filesDir, "cybara")
        destDir.mkdirs()
        val bin = File(destDir, "cybara")
        if (bin.isFile && sha256File(bin) == CYBARA_ARM64_SHA256) {
            Os.chmod(bin.absolutePath, 448)
            log("Cybara v$CYBARA_VERSION ARM64 already present and checksum verified.")
            return bin
        }

        val available = StatFs(destDir.absolutePath).availableBytes
        check(available >= MIN_CYBARA_FREE_BYTES) {
            "Insufficient free storage: need at least 420 MB, available ${available / (1024 * 1024)} MB"
        }

        val tmp = File(destDir, ".cybara.download")
        tmp.delete()
        log("Downloading Cybara v$CYBARA_VERSION Linux ARM64 (~204 MB)…")
        try {
            val conn = openHttpsWithRedirects(CYBARA_ARM64_URL)
            try {
                val total = conn.contentLengthLong
                val digest = MessageDigest.getInstance("SHA-256")
                var downloaded = 0L
                var lastPct = -10
                val buffer = ByteArray(64 * 1024)
                conn.inputStream.use { input ->
                    FileOutputStream(tmp).use { output ->
                        while (true) {
                            val read = input.read(buffer)
                            if (read < 0) break
                            downloaded += read
                            check(downloaded <= MAX_CYBARA_DOWNLOAD_BYTES) {
                                "Cybara download exceeded size limit"
                            }
                            digest.update(buffer, 0, read)
                            output.write(buffer, 0, read)
                            if (total > 0) {
                                val pct = ((downloaded * 100) / total).toInt()
                                if (pct >= lastPct + 10) {
                                    lastPct = pct
                                    log("Cybara download: $pct% (${downloaded / (1024 * 1024)}/${total / (1024 * 1024)} MB)")
                                }
                            }
                        }
                    }
                }
                val actualHash = digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
                check(actualHash == CYBARA_ARM64_SHA256) {
                    "Cybara checksum mismatch: expected $CYBARA_ARM64_SHA256 got $actualHash"
                }
            } finally {
                conn.disconnect()
            }
            Os.chmod(tmp.absolutePath, 448)
            if (bin.exists()) bin.delete()
            check(tmp.renameTo(bin)) { "Cannot move verified Cybara binary into place" }
            log("PASS: Cybara v$CYBARA_VERSION ARM64 downloaded and SHA-256 verified.")
            return bin
        } finally {
            if (tmp.exists()) tmp.delete()
        }
    }

    fun availableStorageMb(context: Context): Long {
        return StatFs(context.filesDir.absolutePath).availableBytes / (1024L * 1024L)
    }

    private fun openHttpsWithRedirects(startUrl: String): HttpURLConnection {
        var current = URL(startUrl)
        repeat(MAX_REDIRECTS + 1) { hop ->
            check(current.protocol == "https") { "Refusing non-HTTPS URL: $current" }
            val conn = (current.openConnection() as HttpURLConnection).apply {
                instanceFollowRedirects = false
                connectTimeout = 20_000
                readTimeout = 60_000
                setRequestProperty("User-Agent", "CS-next-Android/0.1")
            }
            val code = conn.responseCode
            if (code in 300..399) {
                val location = conn.getHeaderField("Location")
                conn.disconnect()
                check(!location.isNullOrBlank()) { "Redirect missing Location header (HTTP $code)" }
                check(hop < MAX_REDIRECTS) { "Too many redirects downloading Cybara" }
                current = URL(current, location)
                return@repeat
            }
            check(code in 200..299) {
                val status = code
                conn.disconnect()
                "Cybara download failed with HTTP $status"
            }
            return conn
        }
        error("Too many redirects downloading Cybara")
    }

    private fun digestAsset(context: Context, assetName: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(16 * 1024)
        context.assets.open(assetName).use { input ->
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    private fun sha256File(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(64 * 1024)
        file.inputStream().use { input ->
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }
}
