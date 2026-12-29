package app.csnext.diagnostic

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder
import java.io.FileInputStream

/**
 * Bounded HTTP client for the authenticated CS-next loopback Bridge.
 *
 * The base URL must be a loopback http URL. The bearer token is kept in the
 * app-private SharedPreferences by the caller and is never logged here.
 */
class CsBridgeClient(private val baseUrl: String, private val token: String) {
    init {
        require(LOOPBACK_URL.matches(baseUrl)) {
            "Bridge URL must be a loopback http URL such as http://127.0.0.1:8765"
        }
        require(token.length >= 32) { "Bridge token must contain at least 32 characters" }
    }

    fun health(): JSONObject = request("GET", "/v1/health", null)

    fun capabilities(): JSONObject = request("GET", "/v1/capabilities", null)

    fun execute(action: String, input: JSONObject): JSONObject {
        require(action.isNotBlank()) { "Bridge action is required" }
        val body = JSONObject()
            .put("action", action)
            .put("input", input)
            .toString()
            .toByteArray(Charsets.UTF_8)
        check(body.size <= MAX_REQUEST_BYTES) { "Bridge request body is too large" }
        val response = request("POST", "/v1/execute", body)
        check(response.optBoolean("ok")) {
            response.optString("error", "Bridge operation failed")
        }
        return response.optJSONObject("data") ?: JSONObject()
    }

    fun uploadWorkspaceMedia(workspaceId: String, title: String, assetType: String, file: File): JSONObject {
        require(file.isFile && file.length() > 0L) { "File media kosong atau tidak ditemukan" }
        require(file.length() <= MAX_BINARY_BYTES) { "File media melebihi batas 20 GiB" }
        val query = listOf(
            "workspace_id" to workspaceId,
            "title" to title,
            "asset_type" to assetType,
            "filename" to file.name
        ).joinToString("&") { (key, value) ->
            "$key=${URLEncoder.encode(value, "UTF-8")}"
        }
        var lastFailure: IOException? = null
        for (attempt in 1..3) {
            val connection = (URL("$baseUrl/v1/media/upload?$query").openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
                requestMethod = "PUT"
                connectTimeout = CONNECT_TIMEOUT_MS
                readTimeout = 10 * 60 * 1000
                instanceFollowRedirects = false
                useCaches = false
                doOutput = true
                setFixedLengthStreamingMode(file.length())
                setRequestProperty("Authorization", "Bearer $token")
                setRequestProperty("Content-Type", "application/octet-stream")
                setRequestProperty("Accept", "application/json")
            }
            try {
                FileInputStream(file).use { input ->
                    connection.outputStream.use { output -> input.copyTo(output, 1024 * 1024) }
                }
                val code = connection.responseCode
                val stream = if (code in 200..299) connection.inputStream else connection.errorStream
                val payload = JSONObject(stream?.use { it.readBytes() }?.toString(Charsets.UTF_8).orEmpty())
                if (code in 500..599) throw IOException("Server upload merespons HTTP $code; percobaan $attempt/3.")
                check(code in 200..299 && payload.optBoolean("ok")) {
                    payload.optString("error", "Upload media gagal (HTTP $code)")
                }
                return payload.optJSONObject("data") ?: JSONObject()
            } catch (e: IOException) {
                lastFailure = e
                if (attempt == 3) throw e
                try {
                    Thread.sleep(400L * attempt)
                } catch (interrupted: InterruptedException) {
                    Thread.currentThread().interrupt()
                    throw IOException("Upload dihentikan sebelum selesai.", interrupted)
                }
            } finally {
                connection.disconnect()
            }
        }
        throw lastFailure ?: IOException("Upload media gagal setelah tiga percobaan.")
    }

    fun download(path: String): ByteArray {
        require(path.startsWith("/v1/export/download?")) { "Only authenticated export downloads are allowed" }
        val connection = (URL(baseUrl + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = CONNECT_TIMEOUT_MS
            readTimeout = READ_TIMEOUT_MS
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Accept", "*/*")
        }
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val data = readBoundedBytes(stream, MAX_EXPORT_BYTES.toLong())
            if (code !in 200..299) {
                val message = try { JSONObject(data.toString(Charsets.UTF_8)).optString("error") } catch (_: Exception) { "" }
                throw IllegalStateException(message.ifBlank { "Export download returned HTTP $code" })
            }
            return data
        } finally {
            connection.disconnect()
        }
    }

    /** Stream one authenticated export or media download into a private app file. */
    fun downloadToFile(path: String, target: File, maxBytes: Long = MAX_BINARY_BYTES): Long {
        require(path.startsWith("/v1/export/download?") || path.startsWith("/v1/media/download?") || path.startsWith("/v1/workspace-media/download?")) {
            "Only authenticated Bridge downloads are allowed"
        }
        val connection = (URL(baseUrl + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = CONNECT_TIMEOUT_MS
            readTimeout = READ_TIMEOUT_MS
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Accept", "*/*")
        }
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            if (code !in 200..299) {
                val message = try {
                    JSONObject(readBoundedBytes(stream, MAX_RESPONSE_BYTES.toLong()).toString(Charsets.UTF_8)).optString("error")
                } catch (_: Exception) { "" }
                throw IllegalStateException(message.ifBlank { "Download returned HTTP $code" })
            }
            require(maxBytes >= 0L) { "Download limit must not be negative" }
            val parent = target.parentFile
                ?: throw IllegalArgumentException("Target download harus memiliki direktori induk")
            check(parent.isDirectory || parent.mkdirs()) { "Cannot create download directory" }
            val temporary = File.createTempFile(".csnext-", ".part", parent)
            var total = 0L
            try {
                stream.use { input ->
                    FileOutputStream(temporary).use { output ->
                        val buffer = ByteArray(1 shl 16)
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            check(total <= maxBytes) { "Downloaded file is too large" }
                            output.write(buffer, 0, count)
                        }
                        output.flush()
                    }
                }
                check(temporary.renameTo(target)) { "Cannot activate downloaded file" }
            } catch (e: Exception) {
                // The target is an existing user file until the temp file is activated.
                // Never delete it when a download or rename fails.
                temporary.delete()
                throw e
            }
            return total
        } finally {
            connection.disconnect()
        }
    }

    private fun request(method: String, path: String, body: ByteArray?): JSONObject {
        val connection = (URL(baseUrl + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = CONNECT_TIMEOUT_MS
            readTimeout = READ_TIMEOUT_MS
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Accept", "application/json")
        }
        try {
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body) }
            }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = readBounded(stream)
            val payload = try {
                if (text.isBlank()) JSONObject() else JSONObject(text)
            } catch (_: Exception) {
                throw IllegalStateException("Bridge returned an invalid JSON response (HTTP $code)")
            }
            if (code !in 200..299) {
                throw IllegalStateException(payload.optString("error", "Bridge returned HTTP $code"))
            }
            return payload
        } finally {
            connection.disconnect()
        }
    }

    private fun readBoundedBytes(stream: InputStream?, maxBytes: Long): ByteArray {
        if (stream == null) return ByteArray(0)
        require(maxBytes >= 0L) { "Download limit must not be negative" }
        stream.use { input ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            var total = 0L
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                check(total <= maxBytes) { "Export file is too large" }
                output.write(buffer, 0, count)
            }
            return output.toByteArray()
        }
    }

    private fun readBounded(stream: InputStream?): String {
        if (stream == null) return ""
        stream.use { input ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            var total = 0
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                if (total > MAX_RESPONSE_BYTES) {
                    throw IllegalStateException("Bridge response is too large")
                }
                output.write(buffer, 0, count)
            }
            return output.toString("UTF-8")
        }
    }

    companion object {
        private val LOOPBACK_URL = Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$")
        private const val CONNECT_TIMEOUT_MS = 5_000
        private const val READ_TIMEOUT_MS = 60_000
        private const val MAX_REQUEST_BYTES = 256 * 1024
        private const val MAX_RESPONSE_BYTES = 2 * 1024 * 1024
        private const val MAX_EXPORT_BYTES = 2 * 1024 * 1024
        private const val MAX_BINARY_BYTES = 2L * 1024 * 1024 * 1024
    }
}
