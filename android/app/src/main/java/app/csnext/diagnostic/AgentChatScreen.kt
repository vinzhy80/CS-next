package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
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
import java.security.SecureRandom
import java.util.UUID

@Composable
internal fun AgentChatScreen(
    workspaceId: String,
    projectId: String,
    initialPrompt: String = "",
    onInitialPromptConsumed: () -> Unit = {},
    modifier: Modifier = Modifier,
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

    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CsDot(if (configured) CsSuccess else CsWarning)
                    Spacer(Modifier.width(7.dp))
                    Text(
                        if (configured) "Agent terhubung ke Project ini" else "Agent belum aktif",
                        color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp,
                    )
                }
                Text(
                    "Akses dibatasi ke Workspace dan Project aktif melalui MCP.",
                    color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
                )
            }
            if (configured) CsGhostButton(if (showSettings) "Tutup" else "Setelan", onClick = { showSettings = !showSettings })
        }

        if (showSettings) {
            CsCard(containerColor = CsCard) {
                CsSectionLabel("Hubungkan runtime Agent")
                Text(
                    "Cybara adalah mesin orkestrasi Agent, bukan model AI. CS-next menyiapkan Kilo Auto Free sebagai pilihan awal tanpa API key.",
                    color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
                )
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = CsCardHigh,
                    border = BorderStroke(1.dp, CsStroke),
                ) {
                    Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text("Provider awal", color = CsMuted, fontSize = 10.sp)
                        Text("Kilo Auto Free · tanpa API key atau ID model manual", color = CsInk, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
                CsTextAction(if (showAdvancedProvider) "Sembunyikan provider lain" else "Provider lain (opsional)", onClick = { showAdvancedProvider = !showAdvancedProvider })
                if (showAdvancedProvider) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("kilo", "openrouter", "groq", "google", "z.ai").forEach { value ->
                            CsPill(value, selected = provider == value, onClick = { provider = value })
                        }
                    }
                }
                if (provider == "kilo") {
                    Text(
                        "Model awal: Kilo Auto Free (kilo-auto/free). Tidak perlu memasukkan ID model atau API key. Ketersediaan dan batas gratis mengikuti penyedia.",
                        color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
                    )
                } else {
                    CsField(model, { model = it }, "ID model persis", singleLine = true)
                }
                if (provider != "kilo") {
                    CsField(providerKey, { providerKey = it }, "API key provider", singleLine = true)
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(
                        checked = confirmFreeTier,
                        onCheckedChange = { confirmFreeTier = it },
                        colors = CheckboxDefaults.colors(checkedColor = CsAccent, uncheckedColor = CsMuted, checkmarkColor = CsAccentInk),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        if (provider == "kilo") "Saya setuju prompt/hasil dapat diteruskan, dicatat, dan digunakan untuk peningkatan layanan oleh penyedia pihak ketiga. Saya tidak akan mengirim rahasia atau data sensitif."
                        else "Saya sudah memeriksa syarat dan batas tier gratis provider.",
                        color = CsMuted, fontSize = 10.sp, lineHeight = 15.sp,
                    )
                }
                CsPrimaryButton(
                    text = if (configured) "Simpan dan sambungkan ulang" else if (provider == "kilo") "Aktifkan Agent gratis" else "Siapkan Agent",
                    onClick = { setup() },
                    enabled = !busy && model.isNotBlank() && gatewayKey.trim().length >= 32 && (if (provider == "kilo") confirmFreeTier else providerKey.isNotBlank()),
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    "Kunci gateway lokal dibuat otomatis dan disimpan di perangkat. Gateway hanya mendengarkan loopback.",
                    color = CsDim, fontSize = 10.sp, lineHeight = 15.sp,
                )
            }
        }

        if (busy) {
            CsCard(containerColor = CsCard) {
                LinearProgressIndicator(Modifier.fillMaxWidth(), color = CsAccent, trackColor = CsCardHigh)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(streamStatus.ifBlank { "Agent sedang bekerja…" }, Modifier.weight(1f), color = CsMuted, fontSize = 11.sp)
                    CsTextAction(
                        "Hentikan",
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
                        enabled = sessionId.isNotBlank(),
                    )
                }
            }
        }
        if (status.isNotBlank()) Text(status, color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        if (error.isNotBlank()) Text(error, color = CsDanger, fontSize = 11.sp, lineHeight = 16.sp)

        if (messages.isEmpty() && !streamingReply.isNotBlank() && configured) {
            CsCard(containerColor = CsCard) {
                Text("Mulai percakapan", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                Text(
                    "Tulis arahan, pertanyaan, atau minta Agent menjalankan riset, menyusun konsep, membuat naskah, dan merencanakan scene. Semua hasil tetap dapat ditinjau di tahap lain.",
                    color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp,
                )
            }
        }

        messages.takeLast(24).forEach { (role, text) ->
            val isUser = role == "user"
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = if (isUser) Arrangement.End else Arrangement.Start,
            ) {
                Surface(
                    modifier = Modifier.fillMaxWidth(if (isUser) 0.88f else 0.96f),
                    shape = RoundedCornerShape(
                        topStart = 18.dp, topEnd = 18.dp,
                        bottomStart = if (isUser) 18.dp else 5.dp,
                        bottomEnd = if (isUser) 5.dp else 18.dp,
                    ),
                    color = if (isUser) CsAccent else CsCard,
                    border = if (isUser) null else BorderStroke(1.dp, CsStrokeSoft),
                ) {
                    Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(
                            if (isUser) "ANDA" else "AGENT",
                            color = if (isUser) CsAccentInk.copy(alpha = 0.65f) else CsBlue,
                            fontSize = 9.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp,
                        )
                        Text(text, color = if (isUser) CsAccentInk else CsInk, fontSize = 13.sp, lineHeight = 19.sp)
                    }
                }
            }
        }

        if (streamingReply.isNotBlank()) {
            Surface(
                modifier = Modifier.fillMaxWidth(0.96f),
                shape = RoundedCornerShape(topStart = 18.dp, topEnd = 18.dp, bottomStart = 5.dp, bottomEnd = 18.dp),
                color = CsCard,
                border = BorderStroke(1.dp, CsStroke),
            ) {
                Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("AGENT · LANGSUNG", color = CsBlue, fontSize = 9.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp)
                    Text(streamingReply, color = CsInk, fontSize = 13.sp, lineHeight = 19.sp)
                }
            }
        }

        if (configured) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(22.dp),
                color = CsCardHigh,
                border = BorderStroke(1.dp, CsStroke),
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    CsField(
                        value = draft,
                        onValueChange = {
                            draft = it
                            prefs.edit().putString(draftKey, it).apply()
                        },
                        label = "Instruksi untuk Agent",
                        minLines = 2,
                        maxLines = 5,
                        singleLine = false,
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "Periksa hasil dan perubahan sebelum menyetujuinya.",
                            color = CsDim, fontSize = 10.sp, modifier = Modifier.weight(1f),
                        )
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(if (!busy && draft.isNotBlank()) CsAccent else CsStroke)
                                .clickable(enabled = !busy && draft.isNotBlank()) { send() }
                                .padding(horizontal = 18.dp, vertical = 10.dp),
                        ) {
                            Text(if (busy) "Memproses…" else "Kirim", color = if (!busy && draft.isNotBlank()) CsAccentInk else CsMuted, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                        }
                    }
                }
            }
        } else {
            Text(
                "Konfigurasikan gateway dan provider untuk mengaktifkan percakapan Agent. Tanpa provider, CS tetap dapat digunakan untuk alur manual.",
                color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
            )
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
