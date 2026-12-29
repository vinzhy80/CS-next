package app.csnext.diagnostic

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL

/** Product-facing contract; concrete runtimes must preserve CS session/scope boundaries. */
internal interface AgentRuntimeClient {
    fun health(): JSONObject
    fun sendMessage(message: String, sessionId: String? = null, agentId: String? = null): JSONObject
    fun getSession(sessionId: String): JSONObject
    fun sessionMessages(session: JSONObject): List<Pair<String, String>>
}

/** Small authenticated client for the optional local Cybara gateway. */
internal class CybaraAgentClient(
    private val port: Int,
    private val apiKey: String
) : AgentRuntimeClient {
    init {
        require(port in 1024..65535) { "Port gateway tidak valid" }
        require(apiKey.isNotBlank()) { "Kunci gateway belum dikonfigurasi" }
    }

    override fun health(): JSONObject = request("GET", "/api/health")

    override fun sendMessage(message: String, sessionId: String?, agentId: String?): JSONObject {
        require(message.isNotBlank()) { "Pesan tidak boleh kosong" }
        val body = JSONObject().put("message", message.trim()).put("queueMode", "queue")
        if (!sessionId.isNullOrBlank()) body.put("sessionId", sessionId)
        if (!agentId.isNullOrBlank()) body.put("agentId", agentId)
        return request("POST", "/api/chat", body)
    }

    override fun getSession(sessionId: String): JSONObject {
        require(sessionId.matches(Regex("^[A-Za-z0-9_-]{1,128}$"))) { "ID sesi tidak valid" }
        return request("GET", "/api/sessions/$sessionId")
    }

    private fun request(method: String, path: String, body: JSONObject? = null): JSONObject {
        require(path.startsWith("/api/") && !path.contains("..")) { "Path gateway tidak valid" }
        val connection = (URL("http://127.0.0.1:$port$path").openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 4_000
            readTimeout = if (path == "/api/chat") 180_000 else 8_000
            instanceFollowRedirects = false
            setRequestProperty("Authorization", "Bearer $apiKey")
            setRequestProperty("Accept", "application/json")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val bytes = stream?.use { input ->
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                var total = 0
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    check(total <= 4 * 1024 * 1024) { "Respons Agent melebihi batas 4 MB" }
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            } ?: ByteArray(0)
            val text = bytes.toString(Charsets.UTF_8)
            if (code !in 200..299) {
                val detail = try { JSONObject(text).optString("error").ifBlank { JSONObject(text).optString("message") } } catch (_: Exception) { "" }
                throw IllegalStateException(detail.ifBlank { "Gateway Agent merespons HTTP $code" })
            }
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        } finally {
            connection.disconnect()
        }
    }

    override fun sessionMessages(session: JSONObject): List<Pair<String, String>> {
        val root = session.optJSONObject("session") ?: session
        val rows = root.optJSONArray("messages") ?: session.optJSONArray("messages") ?: JSONArray()
        return buildList {
            for (index in 0 until rows.length()) {
                val row = rows.optJSONObject(index) ?: continue
                val role = row.optString("role")
                val content = row.optString("content")
                if (role in setOf("user", "assistant") && content.isNotBlank()) add(role to content)
            }
        }
    }
}
