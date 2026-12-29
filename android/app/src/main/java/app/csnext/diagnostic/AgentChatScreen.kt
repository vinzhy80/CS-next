package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.Closeable
import java.util.UUID
import java.security.SecureRandom

@Composable
internal fun AgentChatScreen(
    workspaceId: String,
    projectId: String,
    initialPrompt: String = "",
    onInitialPromptConsumed: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val prefs = remember(context) { context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE) }
    val scope = rememberCoroutineScope()
    val port = prefs.getInt("gateway_port", 4269)
    val savedGatewayKey = prefs.getString("gateway_api_key", "").orEmpty()
    val sessionKey = remember(workspaceId, projectId) { "agent_session_${workspaceId}_${projectId}" }
    val draftKey = remember(workspaceId, projectId) { "agent_draft_${workspaceId}_${projectId}" }
    val readyKey = "cybara_agent_configured"

    var provider by remember { mutableStateOf(prefs.getString("provider", "kilo").orEmpty().ifBlank { "kilo" }) }
    var showAdvancedProvider by remember { mutableStateOf(prefs.getString("provider", "kilo").orEmpty() != "kilo") }
    var model by remember { mutableStateOf(prefs.getString("model", "kilo-auto/free").orEmpty().ifBlank { "kilo-auto/free" }) }
    var providerKey by remember { mutableStateOf("") }
    var gatewayKey by remember { mutableStateOf(savedGatewayKey.ifBlank { newGatewayKey() }) }
    var confirmFreeTier by remember { mutableStateOf(false) }
    var configured by remember { mutableStateOf(prefs.getBoolean(readyKey, false)) }
    var showSettings by remember { mutableStateOf(!configured) }
    var sessionId by remember { mutableStateOf(prefs.getString(sessionKey, "").orEmpty()) }
    var messages by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var draft by remember { mutableStateOf(initialPrompt.ifBlank { prefs.getString(draftKey, "").orEmpty() }) }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var streamingReply by remember { mutableStateOf("") }
    var streamStatus by remember { mutableStateOf("") }
    var activeStatusStream by remember { mutableStateOf<Closeable?>(null) }

    LaunchedEffect(initialPrompt, draftKey) {
        if (initialPrompt.isNotBlank()) {
            draft = initialPrompt
            prefs.edit().putString(draftKey, initialPrompt).apply()
            onInitialPromptConsumed()
        }
    }

    fun client(): AgentRuntimeClient = CybaraAgentClient(port, prefs.getString("gateway_api_key", "").orEmpty())

    LaunchedEffect(workspaceId, projectId, sessionId, configured) {
        if (configured && sessionId.isNotBlank()) {
            try {
                val history = withContext(Dispatchers.IO) { client().sessionMessages(client().getSession(sessionId)) }
                if (history.isNotEmpty()) messages = history.takeLast(30)
            } catch (e: Exception) {
                status = "Sesi tersimpan belum dapat dimuat: ${e.message ?: "gateway tidak tersedia"}"
            }
        }
    }

    fun setup() {
        scope.launch {
            busy = true
            error = ""
            status = "Menyiapkan gateway Agent lokal…"
            try {
                withContext(Dispatchers.IO) {
                    CybaraConfiguration.prepareGatewayCredentials(context, gatewayKey.trim(), port)
                    ensureCybaraGatewayReady(context, port, gatewayKey.trim())

                    CybaraConfiguration.registerProvider(
                        context, provider, model.trim(), providerKey.trim(),
                        "http://127.0.0.1:$port", gatewayKey.trim(), confirmFreeTier
                    ) { }
                    CybaraConfiguration.registerMcpServers(
                        context, "$workspaceId:$projectId", "http://127.0.0.1:$port",
                        gatewayKey.trim(), false
                    ) { }
                }
                prefs.edit().putBoolean(readyKey, true).putString(sessionKey, "").apply()
                sessionId = ""
                messages = emptyList()
                configured = true
                providerKey = ""
                showSettings = false
                status = "Agent siap. Konfigurasi provider dan akses MCP berhasil disimpan."
            } catch (e: Exception) {
                error = e.message ?: "Konfigurasi Agent gagal"
                status = "Agent belum siap."
            } finally {
                busy = false
            }
        }
    }

    fun send() {
        val text = draft.trim()
        if (text.isBlank() || busy || !configured) return
        scope.launch {
            busy = true
            error = ""
            streamStatus = "Menyiapkan sesi Agent…"
            streamingReply = ""
            prefs.edit().putString(draftKey, text).apply()
            messages = messages + ("user" to text)
            draft = ""
            val currentSession = sessionId.ifBlank { UUID.randomUUID().toString() }
            sessionId = currentSession
            prefs.edit().putString(sessionKey, currentSession).apply()
            val requestClient = client()
            try {
                withContext(Dispatchers.IO) {
                    val key = prefs.getString("gateway_api_key", "").orEmpty()
                    ensureCybaraGatewayReady(context, port, key)
                    val expectedScope = "$workspaceId:$projectId"
                    if (prefs.getString("mcp_scope", "") != expectedScope) {
                        CybaraConfiguration.registerMcpServers(
                            context, expectedScope, "http://127.0.0.1:$port", key, false
                        ) { }
                    }
                }
                activeStatusStream?.close()
                activeStatusStream = requestClient.observeSession(currentSession) { event ->
                    scope.launch {
                        when (event.optString("type")) {
                            "assistant_token" -> {
                                streamingReply += event.optString("delta")
                                streamStatus = "Agent sedang menyusun jawaban…"
                            }
                            "status" -> {
                                val detail = event.optString("detail")
                                streamStatus = detail.ifBlank { event.optString("status").replace('_', ' ') }
                            }
                            "session_message" -> if (event.optString("role") == "assistant") {
                                streamStatus = "Jawaban Agent diterima; menyinkronkan sesi…"
                            }
                        }
                    }
                }
                val response = withContext(Dispatchers.IO) {
                    requestClient.sendMessage(text, currentSession, prefs.getString("agent_id", "").orEmpty())
                }
                val newSession = response.optString("sessionId").ifBlank { sessionId }
                if (newSession.isNotBlank()) {
                    sessionId = newSession
                    prefs.edit().putString(sessionKey, newSession).apply()
                }
                val reply = response.optJSONObject("message")?.optString("content").orEmpty()
                check(reply.isNotBlank()) { "Gateway tidak mengembalikan isi jawaban Agent." }
                messages = messages + ("assistant" to reply)
                streamingReply = ""
                streamStatus = ""
                prefs.edit().remove(draftKey).apply()
                status = "Jawaban diterima dari Agent."
            } catch (e: Exception) {
                if (messages.lastOrNull() == ("user" to text)) messages = messages.dropLast(1)
                draft = text
                prefs.edit().putString(draftKey, text).apply()
                error = e.message ?: "Pesan gagal dikirim"
                status = "Pesan belum terkirim; instruksi dikembalikan agar dapat dicoba lagi."
                streamStatus = ""
            } finally {
                activeStatusStream?.close()
                activeStatusStream = null
                streamingReply = ""
                busy = false
            }
        }
    }

    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("AGENT WORKSPACE", fontSize = 10.sp, letterSpacing = 1.3.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                Text("Asisten Project", fontSize = 20.sp, color = Ink, fontWeight = FontWeight.SemiBold)
                Text("Konteks dibatasi ke Workspace dan Project aktif melalui MCP.", fontSize = 11.sp, color = Muted)
            }
            if (configured) TextButton(onClick = { showSettings = !showSettings }) { Text(if (showSettings) "Tutup setelan" else "Setelan") }
        }

        if (showSettings) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                color = Color.White,
                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Hubungkan runtime Agent", color = Ink, fontWeight = FontWeight.SemiBold)
                    Text("Cybara adalah mesin orkestrasi Agent, bukan model AI. CS-next menyiapkan Kilo Auto Free sebagai pilihan awal tanpa API key. Ketersediaan dan batas gratis mengikuti Kilo.", color = Muted, fontSize = 11.sp)
                    Text("Provider awal", color = Muted, fontSize = 11.sp)
                    Text("Kilo Auto Free · tanpa API key atau ID model manual", color = Ink, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                    TextButton(onClick = { showAdvancedProvider = !showAdvancedProvider }) {
                        Text(if (showAdvancedProvider) "Sembunyikan provider lain" else "Provider lain (opsional)")
                    }
                    if (showAdvancedProvider) {
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            listOf("kilo", "openrouter", "groq", "google", "z.ai").forEach { value ->
                                FilterChip(selected = provider == value, onClick = { provider = value }, label = { Text(value, fontSize = 10.sp) })
                            }
                        }
                    }
                    if (provider == "kilo") {
                        Text("Model awal: Kilo Auto Free (kilo-auto/free). Tidak perlu memasukkan ID model atau API key. Model gratis dapat berubah, dibatasi, dan tidak dijamin selalu tersedia.", color = Muted, fontSize = 11.sp)
                    } else {
                        OutlinedTextField(model, { model = it }, modifier = Modifier.fillMaxWidth(), label = { Text("ID model persis") }, singleLine = true)
                    }
                    if (provider != "kilo") {
                        OutlinedTextField(providerKey, { providerKey = it }, modifier = Modifier.fillMaxWidth(), label = { Text("API key provider") }, visualTransformation = PasswordVisualTransformation(), singleLine = true)
                    }
                    Text("Kunci gateway lokal dibuat otomatis dan disimpan di perangkat.", color = Muted, fontSize = 10.sp)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = confirmFreeTier, onCheckedChange = { confirmFreeTier = it })
                        Text(if (provider == "kilo") "Saya setuju prompt/hasil dapat diteruskan, dicatat, dan digunakan untuk peningkatan layanan oleh penyedia pihak ketiga. Saya tidak akan mengirim rahasia atau data sensitif." else "Saya sudah memeriksa syarat dan batas tier gratis provider.", color = Muted, fontSize = 10.sp)
                    }
                    Button(
                        onClick = { setup() },
                        enabled = !busy && model.isNotBlank() && gatewayKey.trim().length >= 32 && (if (provider == "kilo") confirmFreeTier else providerKey.isNotBlank()),
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.buttonColors(containerColor = Accent)
                    ) { Text(if (configured) "Simpan dan sambungkan ulang" else if (provider == "kilo") "Aktifkan Agent gratis" else "Siapkan Agent") }
                    Text("Gateway hanya mendengarkan loopback perangkat. API key provider tidak ditampilkan kembali setelah proses konfigurasi.", color = Muted, fontSize = 10.sp)
                }
            }
        } else {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                color = Color(0xFFF5F7F5),
                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
            ) {
                Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Agent terhubung ke Project ini", color = Ink, fontWeight = FontWeight.Medium, fontSize = 12.sp)
                    Text("Percakapan menggunakan provider yang dikonfigurasi di runtime Cybara. Biaya, kuota, dan ketersediaan mengikuti provider tersebut.", color = Muted, fontSize = 10.sp)
                }
            }
        }

        if (busy) {
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Accent)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(streamStatus.ifBlank { "Agent sedang bekerja…" }, Modifier.weight(1f), color = Muted, fontSize = 11.sp)
                TextButton(
                    onClick = {
                        scope.launch {
                            try {
                                val result = withContext(Dispatchers.IO) { client().stopSession(sessionId) }
                                status = if (result.optBoolean("stopped")) "Permintaan penghentian diterima oleh Cybara." else result.optString("error").ifBlank { "Tidak ada proses Agent aktif untuk dihentikan." }
                            } catch (e: Exception) {
                                error = e.message ?: "Gagal menghentikan Agent"
                            }
                        }
                    },
                    enabled = sessionId.isNotBlank()
                ) { Text("Hentikan Agent") }
            }
        }
        if (status.isNotBlank()) Text(status, color = Muted, fontSize = 11.sp)
        if (error.isNotBlank()) Text(error, color = Color(0xFF9B3838), fontSize = 11.sp)

        messages.takeLast(16).forEach { (role, text) ->
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(9.dp),
                color = if (role == "user") Color(0xFFEAF0EB) else Color.White,
                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
            ) {
                Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(if (role == "user") "ANDA" else "AGENT", color = Muted, fontSize = 9.sp, fontWeight = FontWeight.SemiBold)
                    Text(text, color = Ink, fontSize = 12.sp, lineHeight = 18.sp)
                }
            }
        }

        if (streamingReply.isNotBlank()) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(9.dp),
                color = Color.White,
                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
            ) {
                Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("AGENT · LANGSUNG", color = Muted, fontSize = 9.sp, fontWeight = FontWeight.SemiBold)
                    Text(streamingReply, color = Ink, fontSize = 12.sp, lineHeight = 18.sp)
                }
            }
        }

        if (configured) {
            OutlinedTextField(
                value = draft,
                onValueChange = {
                    draft = it
                    prefs.edit().putString(draftKey, it).apply()
                },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Instruksi untuk Agent") },
                minLines = 2,
                maxLines = 5
            )
            Button(
                onClick = { send() },
                enabled = !busy && draft.isNotBlank(),
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = Accent)
            ) { Text(if (busy) "Memproses…" else "Kirim ke Agent") }
            Text("Agent dapat membaca konteks Project dan menggunakan operasi CS yang terdaftar. Periksa hasil dan perubahan sebelum menyetujuinya.", color = Muted, fontSize = 10.sp)
        } else {
            Text("Konfigurasikan gateway dan provider untuk mengaktifkan percakapan Agent. Tanpa provider yang dapat diakses, CS tetap dapat digunakan untuk alur manual.", color = Muted, fontSize = 11.sp)
        }
    }
}

private fun newGatewayKey(): String {
    val bytes = ByteArray(32)
    SecureRandom().nextBytes(bytes)
    return bytes.joinToString("") { (it.toInt() and 0xff).toString(16).padStart(2, '0') }
}

private fun ensureCybaraGatewayReady(context: Context, port: Int, apiKey: String) {
    require(apiKey.length >= 32) { "Kunci gateway lokal belum valid" }
    val intent = Intent(context, CybaraGatewayService::class.java).setAction(CybaraGatewayService.ACTION_START)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent)
    else context.startService(intent)

    val gateway = CybaraAgentClient(port, apiKey)
    var healthy = false
    var attempts = 0
    while (!healthy && attempts < 300) {
        attempts += 1
        try {
            gateway.health()
            healthy = true
        } catch (_: Exception) {
            Thread.sleep(1_000)
        }
    }
    check(healthy) { "Gateway Cybara belum siap setelah 5 menit. Periksa log runtime, jaringan, dan ruang penyimpanan." }
}

