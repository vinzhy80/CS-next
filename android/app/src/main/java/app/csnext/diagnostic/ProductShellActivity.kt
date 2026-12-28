package app.csnext.diagnostic

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.security.SecureRandom

private data class InboxJob(val title: String, val meta: String, val workspaceName: String)

/** Reads a JSON object from an agent reply that may include a code fence or prose. */
private fun parseAgentJsonObject(reply: String): JSONObject? {
    val trimmed = reply.trim()
    val cleaned = if (trimmed.startsWith("```")) {
        trimmed.removePrefix("```json").removePrefix("```").substringBeforeLast("```").trim()
    } else trimmed
    try {
        if (cleaned.startsWith("{")) return JSONObject(cleaned)
    } catch (_: Exception) {
        // Fall through to a bounded slice around the first object.
    }
    val start = cleaned.indexOf('{')
    val end = cleaned.lastIndexOf('}')
    if (start >= 0 && end > start) {
        try {
            return JSONObject(cleaned.substring(start, end + 1))
        } catch (_: Exception) {
            return null
        }
    }
    return null
}

/**
 * Product entry screen for the CS-next Content Studio.
 *
 * The app owns its local runtime: on first launch it provisions the private
 * Debian/PRoot runtime and starts the authenticated loopback services without
 * asking the user for URLs, tokens, or shell commands. Later launches resume
 * the last Workspace and Project.
 */
class ProductShellActivity : ComponentActivity() {
    companion object {
        private const val DEFAULT_URL = "http://127.0.0.1:8765"
        private const val DEFAULT_PORT = 8765
        private const val STUDIO_PREFS = "studio-settings"
    }

    private var resumeTick by mutableIntStateOf(0)

    override fun onResume() {
        super.onResume()
        resumeTick++
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val url = prefs.getString("bridge_url", DEFAULT_URL)?.trim().orEmpty()
            .ifBlank { DEFAULT_URL }
        var token = prefs.getString("bridge_token", "").orEmpty().trim()
        val editor = prefs.edit()
        if (token.length < 32) {
            val bytes = ByteArray(32)
            SecureRandom().nextBytes(bytes)
            token = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
            editor.putString("bridge_token", token)
        }
        if (!prefs.contains("bridge_url")) editor.putString("bridge_url", url)
        if (!prefs.contains("bridge_port")) {
            val port = Uri.parse(url).port.takeIf { it in 1024..65535 } ?: DEFAULT_PORT
            editor.putInt("bridge_port", port)
        }
        check(editor.commit()) { "Tidak dapat menyimpan pengaturan layanan lokal" }

        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val savedWorkspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val savedProjectId = studioPrefs.getString("project_id", "").orEmpty()
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = Color(0xFFE7EAF0),
                    onPrimary = Color(0xFF171C24),
                    secondary = Color(0xFFA2AAB6),
                    background = Color(0xFF0D1117),
                    surface = Color(0xFF171C24)
                )
            ) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    ProductShell(url, token, savedWorkspaceId, savedProjectId, resumeTick)
                }
            }
        }
    }

    private fun gatewayRequest(method: String, url: String, key: String, body: JSONObject?): JSONObject {
        val connection = (URL(url).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 5_000
            readTimeout = 180_000
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $key")
            setRequestProperty("Accept", "application/json")
        }
        try {
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) }.orEmpty()
            val payload = if (text.isBlank()) JSONObject() else {
                val trimmed = text.trim()
                when (trimmed.firstOrNull()) {
                    '[' -> JSONObject().put("data", JSONArray(trimmed))
                    '{' -> JSONObject(trimmed)
                    else -> JSONObject().put("data", trimmed)
                }
            }
            check(code in 200..299) { payload.optString("error", "Gateway AI HTTP $code") }
            return payload
        } finally {
            connection.disconnect()
        }
    }

    private fun collectAgentText(value: Any?, out: MutableList<String>) {
        when (value) {
            is JSONObject -> {
                for (key in value.keys()) {
                    val item = value.opt(key)
                    if (key.lowercase() in setOf("content", "text", "response", "reply", "message", "answer") &&
                        item is String && item.isNotBlank()
                    ) out.add(item) else collectAgentText(item, out)
                }
            }
            is JSONArray -> for (i in 0 until value.length()) collectAgentText(value.opt(i), out)
        }
    }

    private data class NamedId(val id: String, val name: String)

    @Composable
    private fun ProductShell(
        url: String,
        token: String,
        savedWorkspaceId: String,
        savedProjectId: String,
        resumeTick: Int,
    ) {
        var runtimeReady by remember { mutableStateOf(false) }
        var bootAttempt by remember { mutableIntStateOf(0) }
        var runtimeStep by remember { mutableIntStateOf(1) }
        var runtimeStepTitle by remember { mutableStateOf("Menyiapkan fondasi Linux") }
        var runtimeStepDetail by remember { mutableStateOf("Mempersiapkan komponen lokal untuk pertama kali.") }
        var runtimeDownloadPercent by remember { mutableStateOf<Int?>(null) }
        var bootError by remember { mutableStateOf<String?>(null) }
        var status by remember { mutableStateOf("") }
        var selectedTab by remember { mutableStateOf("Home") }
        val inboxJobs = remember { mutableStateListOf<InboxJob>() }
        var inboxWorkspaceId by remember { mutableStateOf("") }
        var inboxLoaded by remember { mutableStateOf(false) }
        var workspaceOverviewDescription by remember { mutableStateOf("") }
        val workspaces = remember { mutableStateListOf<NamedId>() }
        val projects = remember { mutableStateListOf<NamedId>() }
        var selectedWorkspace by remember { mutableStateOf<NamedId?>(null) }
        var selectedProject by remember { mutableStateOf<NamedId?>(null) }
        var activeProjectId by remember { mutableStateOf(savedProjectId.trim()) }
        var workspaceName by remember { mutableStateOf("") }
        var workspaceDescription by remember { mutableStateOf("") }
        var dnaIdentity by remember { mutableStateOf("") }
        var dnaDirection by remember { mutableStateOf("") }
        var dnaCharacter by remember { mutableStateOf("") }
        var dnaRules by remember { mutableStateOf("") }
        var dnaStandards by remember { mutableStateOf("") }
        var dnaExtra by remember { mutableStateOf(JSONObject()) }
        var dnaPrompt by remember { mutableStateOf("") }
        var dnaAssistStatus by remember { mutableStateOf("") }
        var dnaAssistIsError by remember { mutableStateOf(false) }
        var dnaGenerating by remember { mutableStateOf(false) }
        var showDnaEditor by remember { mutableStateOf(false) }
        var projectTitle by remember { mutableStateOf("") }
        var projectBrief by remember { mutableStateOf("") }
        var newProjectTitle by remember { mutableStateOf("") }
        var newProjectBrief by remember { mutableStateOf("") }
        var showWorkspaceForm by remember { mutableStateOf(false) }
        var showProjectForm by remember { mutableStateOf(false) }
        var loading by remember { mutableStateOf(false) }
        val scope = rememberCoroutineScope()

        fun client(): CsBridgeClient = CsBridgeClient(url, token)
        fun studioPrefs() = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        fun openStudio(ws: NamedId, pr: NamedId) {
            startActivity(
                Intent(this@ProductShellActivity, StudioActivity::class.java)
                    .putExtra("workspace_id", ws.id)
                    .putExtra("project_id", pr.id)
                    .putExtra("workspace_name", ws.name)
                    .putExtra("project_title", projectTitle.ifBlank { pr.name })
            )
        }

        fun navigateHome() {
            selectedProject = null
            selectedWorkspace = null
            activeProjectId = ""
            showWorkspaceForm = false
            showProjectForm = false
            showDnaEditor = false
            workspaceOverviewDescription = ""
            dnaAssistStatus = ""
            dnaAssistIsError = false
            inboxLoaded = false
            inboxJobs.clear()
            studioPrefs().edit()
                .remove("workspace_id")
                .remove("project_id")
                .remove("reference_id")
                .remove("research_id")
                .commit()
            status = "Pilih Workspace untuk melanjutkan."
        }

        BackHandler(enabled = selectedWorkspace != null) {
            if (selectedProject != null) {
                selectedProject = null
            } else {
                navigateHome()
            }
        }

        suspend fun buildDnaWithAgent(workspaceName: String, workspaceDescription: String, existingDna: JSONObject, userContext: String): JSONObject =
            withContext(Dispatchers.IO) {
                val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
                var gatewayKey = prefs.getString("gateway_api_key", "").orEmpty().trim()
                if (gatewayKey.isBlank()) {
                    val bytes = ByteArray(32)
                    SecureRandom().nextBytes(bytes)
                    gatewayKey = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
                    check(prefs.edit().putString("gateway_api_key", gatewayKey).commit()) {
                        "Tidak dapat menyiapkan kunci lokal AI"
                    }
                }
                val gatewayUrl = prefs.getString("gateway_url", "http://127.0.0.1:4269")
                    .orEmpty().trim().trimEnd('/')
                require(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$").matches(gatewayUrl)) {
                    "Alamat gateway AI lokal tidak valid"
                }
                val port = Uri.parse(gatewayUrl).port
                check(port in 1024..65535) { "Port gateway AI tidak valid" }
                prefs.edit().putString("gateway_url", gatewayUrl).putInt("gateway_port", port).commit()
                val intent = Intent(this@ProductShellActivity, CybaraGatewayService::class.java)
                    .setAction(CybaraGatewayService.ACTION_START)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(intent) else startService(intent)

                var healthy = false
                val deadline = System.currentTimeMillis() + 90_000
                while (System.currentTimeMillis() < deadline && !healthy) {
                    try {
                        gatewayRequest("GET", "$gatewayUrl/api/health", gatewayKey, null)
                        healthy = true
                    } catch (_: Exception) {
                        Thread.sleep(700)
                    }
                }
                check(healthy) { "AI lokal belum siap. Periksa koneksi dan status runtime, lalu coba lagi." }

                fun fetchAgents(): List<Pair<String, String>> {
                    val agents = gatewayRequest("GET", "$gatewayUrl/api/agents", gatewayKey, null)
                    val list = agents.optJSONArray("agents") ?: agents.optJSONArray("data")
                        ?: agents.optJSONArray("items") ?: JSONArray()
                    val result = mutableListOf<Pair<String, String>>()
                    for (i in 0 until list.length()) {
                        val item = list.optJSONObject(i) ?: continue
                        val id = item.optString("id")
                        if (id.isNotBlank()) result.add(id to item.optString("name"))
                    }
                    return result
                }

                val provider = prefs.getString("provider", "").orEmpty().trim().ifBlank { "kilo" }
                val model = prefs.getString("model", "").orEmpty().trim()
                    .ifBlank { if (provider == "kilo") "kilo-auto/free" else "" }
                val expectedName = "CS-next $provider agent"
                fun pickAgent(agents: List<Pair<String, String>>): String =
                    agents.firstOrNull { it.second == expectedName }?.first
                        ?: agents.firstOrNull()?.first.orEmpty()

                var agentId = pickAgent(fetchAgents())
                if (agentId.isBlank()) {
                    // Register the default free Kilo provider only when no agent
                    // exists. Existing agents are reused without re-registering.
                    if (provider != "kilo") {
                        throw IllegalStateException(
                            "Provider $provider belum siap. Buka Studio, lalu Pengaturan AI & integrasi untuk menyimpan provider."
                        )
                    }
                    try {
                        CybaraConfiguration.registerProvider(
                            this@ProductShellActivity, "kilo", model.ifBlank { "kilo-auto/free" }, "",
                            gatewayUrl, gatewayKey, false
                        ) { Log.i("CsNextDNA", it) }
                    } catch (e: Exception) {
                        val detail = e.message?.trim().orEmpty().takeIf { it.isNotBlank() }
                        throw IllegalStateException(
                            "Penyiapan otomatis provider Kilo gagal" +
                                (if (detail != null) ": $detail" else "") +
                                ". Periksa koneksi internet, lalu coba lagi atau simpan provider di Studio."
                        )
                    }
                    agentId = pickAgent(fetchAgents())
                    check(agentId.isNotBlank()) {
                        "Agent AI belum terdaftar setelah penyiapan provider. Buka Studio untuk menyimpan provider."
                    }
                }

                val prompt = """
CSNEXT_WORKSPACE_DNA_JSON_V1

Susun atau perbaiki draf Creative DNA untuk Workspace CS-next berikut.
Kembalikan HANYA satu objek JSON valid, tanpa markdown fence, tanpa pembuka/penutup.

Konteks Workspace:
Nama: $workspaceName
Deskripsi: ${workspaceDescription.ifBlank { "(belum ada deskripsi)" }}
Arahan pengguna: ${userContext.ifBlank { "(belum ada keterangan tambahan)" }}

DNA yang sudah ada:
${existingDna.toString(2)}

Tujuan:
- Rumuskan identitas kreatif yang dapat dipakai ulang lintas Project.
- Isi hanya field yang didukung konteks, misalnya identity, audience, voice, direction, visual_language, content_standards, preferences, dan open_questions.
- Pertahankan field khusus yang sudah ada; jangan hapus atau ubah makna field yang tidak terkait.
- Jangan mengarang fakta, demografi, preferensi, sumber, atau aturan yang tidak diberikan.
- Tandai bagian yang belum ditentukan sebagai fleksibel; jangan jadikan aturan wajib.
- Jangan mengunci Workspace ke satu genre, topik, format, durasi, platform, atau gaya produksi.
- Jika konteks belum cukup, isi open_questions dengan pertanyaan singkat dan tetap hasilkan draf berguna.
""".trimIndent()
                val response = gatewayRequest(
                    "POST", "$gatewayUrl/api/chat", gatewayKey,
                    JSONObject().put("agentId", agentId).put("message", prompt)
                )
                val parts = mutableListOf<String>()
                collectAgentText(response, parts)
                val raw = parts.distinct().joinToString("\n").ifBlank { response.toString() }
                val result = parseAgentJsonObject(raw)
                    ?: throw IllegalStateException(
                        "Respons AI bukan JSON DNA yang valid: " + raw.replace(Regex("\\s+"), " ").take(160)
                    )
                if (result.has("needs_clarification")) {
                    val question = result.optString("needs_clarification").trim()
                    if (question.isNotBlank()) throw IllegalStateException("AI perlu klarifikasi: $question")
                }
                val draft = result.optJSONObject("dna")
                    ?: result.optJSONObject("workspace_dna")
                    ?: result
                check(draft.length() > 0) { "AI mengembalikan DNA kosong." }
                draft
            }

        suspend fun bridgeHealthy(): Boolean = withContext(Dispatchers.IO) {
            try {
                client().health().optBoolean("bridge_ready")
            } catch (_: Exception) {
                false
            }
        }

        fun startBridgeService() {
            val intent = Intent(this@ProductShellActivity, CsBridgeService::class.java)
                .setAction(CsBridgeService.ACTION_START)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent)
            } else {
                startService(intent)
            }
        }

        fun setDna(dna: JSONObject?) {
            val value = dna ?: JSONObject()
            dnaExtra = JSONObject(value.toString())
            dnaIdentity = value.optString("identity")
            dnaDirection = value.optString("direction")
            dnaCharacter = value.optString("character")
            dnaRules = value.optString("rules")
            dnaStandards = value.optString("content_standards")
        }

        fun dnaObject() = JSONObject(dnaExtra.toString())
            .put("identity", dnaIdentity.trim())
            .put("direction", dnaDirection.trim())
            .put("character", dnaCharacter.trim())
            .put("rules", dnaRules.trim())
            .put("content_standards", dnaStandards.trim())

        suspend fun readProjects(workspaceId: String) {
            projects.clear()
            val data = withContext(Dispatchers.IO) {
                client().execute("project.list", JSONObject().put("workspace_id", workspaceId))
            }
            val arr = data.optJSONArray("projects")
            if (arr != null) for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                projects.add(NamedId(o.optString("id"), o.optString("title").ifBlank { "Project" }))
            }
        }

        fun statusLabel(raw: String): String = when (raw.trim().lowercase()) {
            "queued", "pending" -> "Menunggu"
            "running", "in_progress" -> "Berjalan"
            "completed", "done", "succeeded" -> "Selesai"
            "failed", "error" -> "Gagal"
            "cancelled", "canceled" -> "Dibatalkan"
            else -> raw.trim().ifBlank { "Status belum tersedia" }
        }

        suspend fun loadInboxJobs() {
            val targets = if (selectedWorkspace != null) listOf(selectedWorkspace!!) else workspaces.toList()
            val rows = mutableListOf<InboxJob>()
            for (workspace in targets) {
                val payload = JSONObject().put("workspace_id", workspace.id)
                val project = selectedProject
                if (project != null && workspace.id == selectedWorkspace?.id) payload.put("project_id", project.id)
                val data = withContext(Dispatchers.IO) { client().execute("job.list", payload) }
                val jobs = data.optJSONArray("jobs")
                if (jobs != null) for (i in 0 until jobs.length()) {
                    val item = jobs.optJSONObject(i) ?: continue
                    val title = item.optString("title").ifBlank { item.optString("type").ifBlank { "Pekerjaan" } }
                    val meta = listOf(item.optString("type"), statusLabel(item.optString("status")))
                        .filter { it.isNotBlank() }.joinToString(" · ")
                    rows.add(InboxJob(title, meta, workspace.name))
                }
            }
            inboxJobs.clear()
            inboxJobs.addAll(rows)
            inboxLoaded = true
            inboxWorkspaceId = selectedWorkspace?.id.orEmpty()
        }

        suspend fun openWorkspaceInternal(workspace: NamedId) {
            loading = true
            status = "Membuka Workspace…"
            try {
                studioPrefs().edit()
                    .putString("workspace_id", workspace.id)
                    .remove("project_id")
                    .remove("reference_id")
                    .remove("research_id")
                    .apply()
                val detail = withContext(Dispatchers.IO) {
                    client().execute("workspace.get", JSONObject().put("workspace_id", workspace.id))
                }
                selectedWorkspace = workspace
                selectedProject = null
                activeProjectId = ""
                workspaceOverviewDescription = detail.optString("description")
                inboxLoaded = false
                setDna(detail.optJSONObject("dna"))
                readProjects(workspace.id)
                status = "Workspace: ${workspace.name}"
            } catch (e: Exception) {
                status = "Gagal membuka Workspace: ${e.message}"
            } finally {
                loading = false
            }
        }

        suspend fun openProjectInternal(project: NamedId) {
            val ws = selectedWorkspace ?: return
            loading = true
            status = "Memuat Project…"
            try {
                studioPrefs().edit()
                    .putString("workspace_id", ws.id)
                    .putString("project_id", project.id)
                    .apply()
                val data = withContext(Dispatchers.IO) {
                    client().execute(
                        "project.get",
                        JSONObject().put("workspace_id", ws.id).put("project_id", project.id)
                    )
                }
                selectedProject = project
                activeProjectId = project.id
                projectTitle = data.optString("title")
                projectBrief = data.optString("brief")
                status = "Project siap diedit."
            } catch (e: Exception) {
                status = "Gagal membuka Project: ${e.message}"
            } finally {
                loading = false
            }
        }

        suspend fun loadAndResume() {
            loading = true
            status = "Memuat Workspace…"
            try {
                val data = withContext(Dispatchers.IO) { client().execute("workspace.list", JSONObject()) }
                workspaces.clear()
                val arr = data.optJSONArray("workspaces")
                if (arr != null) for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    workspaces.add(NamedId(o.optString("id"), o.optString("name").ifBlank { "Workspace" }))
                }
                if (workspaces.isEmpty()) {
                    status = "Belum ada Workspace."
                } else {
                    status = "${workspaces.size} Workspace tersedia."
                    val savedWorkspace = workspaces.firstOrNull { it.id == savedWorkspaceId.trim() }
                    if (savedWorkspace != null) {
                        openWorkspaceInternal(savedWorkspace)
                        val savedProject = projects.firstOrNull { it.id == savedProjectId.trim() }
                        if (savedProject != null) {
                            openProjectInternal(savedProject)
                        }
                    }
                }
            } catch (e: Exception) {
                status = "Gagal memuat Workspace: ${e.message}"
            } finally {
                loading = false
            }
        }

        suspend fun awaitBridgeHealth(timeoutMs: Long): Boolean = withContext(Dispatchers.IO) {
            val deadline = System.currentTimeMillis() + timeoutMs
            var healthy = false
            while (System.currentTimeMillis() < deadline && !healthy) {
                healthy = try {
                    client().health().optBoolean("bridge_ready")
                } catch (_: Exception) {
                    false
                }
                if (!healthy) Thread.sleep(1000)
            }
            healthy
        }

        fun bridgeFailure(): String {
            val bridgePrefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
            val port = bridgePrefs.getInt("bridge_port", DEFAULT_PORT)
            return RuntimeRecovery.bridgeFailureText(this@ProductShellActivity, url, port, token)
        }

        /**
         * Runs provisioning in a foreground service so it survives leaving the
         * screen, then follows the durable progress state written by that service.
         */
        suspend fun provisionWithService() = withContext(Dispatchers.IO) {
            val context = this@ProductShellActivity
            RuntimeProvisioningService.requestStart(context)
            val started = System.currentTimeMillis()
            var sawService = false
            while (true) {
                val snapshot = RuntimeStatusStore.read(context)
                val serviceRunning = RuntimeProvisioningService.isRunning
                if (serviceRunning) sawService = true
                if (snapshot.message.isNotBlank()) {
                    val progress = RuntimeSetupProgressMapper.fromMessage(snapshot.message)
                    if (progress != null) {
                        withContext(Dispatchers.Main) {
                            runtimeStep = progress.step
                            runtimeStepTitle = progress.title
                            runtimeStepDetail = progress.detail
                            runtimeDownloadPercent = progress.downloadPercent
                        }
                    }
                }
                when (snapshot.phase) {
                    RuntimeStatusStore.Phase.READY -> {
                        if (!RuntimeSetup.isRuntimeReady(context)) {
                            throw IllegalStateException(
                                RuntimeRecovery.provisioningFailureText(
                                    context, "Runtime lokal belum lengkap setelah penyiapan."
                                )
                            )
                        }
                        return@withContext
                    }
                    RuntimeStatusStore.Phase.FAILED -> throw IllegalStateException(
                        RuntimeRecovery.provisioningFailureText(
                            context, snapshot.error.ifBlank { snapshot.message }
                        )
                    )
                    RuntimeStatusStore.Phase.RUNNING -> {
                        if (!serviceRunning && (sawService || System.currentTimeMillis() - started > 3000)) {
                            throw IllegalStateException(RuntimeRecovery.interruptedProvisioningText(context))
                        }
                    }
                    null -> {
                        if (!serviceRunning && System.currentTimeMillis() - started > 5000) {
                            throw IllegalStateException(RuntimeRecovery.interruptedProvisioningText(context))
                        }
                    }
                }
                if (RuntimeSetup.isRuntimeReady(context)) return@withContext
                delay(400)
            }
        }

        fun provisionOrStartRuntime() {
            scope.launch {
                runtimeReady = false
                bootError = null
                try {
                    if (!bridgeHealthy()) {
                        val ready = withContext(Dispatchers.IO) {
                            RuntimeSetup.isRuntimeReady(this@ProductShellActivity)
                        }
                        if (!ready) {
                            provisionWithService()
                        }
                        startBridgeService()
                        val healthy = awaitBridgeHealth(120_000)
                        if (!healthy) throw IllegalStateException(bridgeFailure())
                    }
                    runtimeReady = true
                    loadAndResume()
                } catch (e: Exception) {
                    bootError = e.message ?: e.javaClass.simpleName
                }
            }
        }

        var bootStarted by remember { mutableStateOf(false) }
        var lastHandledResume by remember { mutableIntStateOf(resumeTick) }
        LaunchedEffect(bootAttempt) {
            bootStarted = true
            provisionOrStartRuntime()
        }

        // Returning to the screen picks up provisioning or Bridge state again.
        LaunchedEffect(resumeTick) {
            if (resumeTick == lastHandledResume) return@LaunchedEffect
            lastHandledResume = resumeTick
            if (!bootStarted) return@LaunchedEffect
            if (!runtimeReady) {
                if (bootError == null) bootAttempt++
                return@LaunchedEffect
            }
            if (!bridgeHealthy()) {
                status = "Menghubungkan ulang layanan lokal…"
                startBridgeService()
                val recovered = awaitBridgeHealth(60_000)
                if (recovered) {
                    status = "Layanan lokal tersambung kembali."
                    loadAndResume()
                } else {
                    status = bridgeFailure()
                }
            }
        }

        if (!runtimeReady) {
            Column(
                modifier = Modifier.fillMaxSize().padding(28.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    "CONTENT STUDIO",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
                Text("CS-next", style = MaterialTheme.typography.headlineLarge)
                Spacer(Modifier.height(18.dp))
                if (bootError != null) {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = Color(0xFF171C24))
                    ) {
                        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            Text("Ruang kerja belum siap", style = MaterialTheme.typography.titleMedium)
                            Text(bootError ?: "", style = MaterialTheme.typography.bodyMedium, color = Color(0xFFA2AAB6))
                            Button(onClick = { bootAttempt++ }, modifier = Modifier.fillMaxWidth()) { Text("Lanjutkan penyiapan") }
                        }
                    }
                } else {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = Color(0xFF171C24))
                    ) {
                        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text("Menyiapkan ruang kerja pertama kali", style = MaterialTheme.typography.titleMedium)
                            Text(
                                "Komponen Linux dan mesin lokal dipasang satu kali. Saat APK diperbarui, data dan komponen yang sudah terpasang akan tetap digunakan.",
                                style = MaterialTheme.typography.bodySmall,
                                color = Color(0xFFA2AAB6)
                            )
                            LinearProgressIndicator(
                                progress = {
                                    val completedStages = (runtimeStep - 1).coerceAtLeast(0).toFloat()
                                    val measuredDownload = if (runtimeStep == RuntimeSetupProgressMapper.TOTAL_STEPS) {
                                        (runtimeDownloadPercent ?: 0).coerceIn(0, 100) / 100f
                                    } else {
                                        0f
                                    }
                                    ((completedStages + measuredDownload) / RuntimeSetupProgressMapper.TOTAL_STEPS)
                                        .coerceIn(0f, 1f)
                                },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Text("Tahap $runtimeStep dari ${RuntimeSetupProgressMapper.TOTAL_STEPS}", style = MaterialTheme.typography.labelMedium, color = Color(0xFF8993A2))
                            Text(runtimeStepTitle, style = MaterialTheme.typography.titleMedium)
                            Text(runtimeStepDetail, style = MaterialTheme.typography.bodyMedium, color = Color(0xFFA2AAB6))
                            if (runtimeDownloadPercent != null) {
                                Text("Unduhan komponen Agent: ${runtimeDownloadPercent}%", style = MaterialTheme.typography.labelMedium)
                            }
                            Text(
                                "Proses tetap berjalan di latar belakang. Anda boleh meninggalkan layar ini.",
                                style = MaterialTheme.typography.bodySmall,
                                color = Color(0xFF8993A2)
                            )
                        }
                    }
                }
            }
            return
        }

        Surface(Modifier.fillMaxSize(), color = Color(0xFF0D1117)) {
            Column(Modifier.fillMaxSize()) {
                Column(
                Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(18.dp)
            ) {
                Row(
                    Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text("CS / CONTENT STUDIO", style = MaterialTheme.typography.labelSmall, color = Color(0xFF8993A2))
                        Text(selectedWorkspace?.name ?: "Ruang kreatif", style = MaterialTheme.typography.titleLarge, color = Color(0xFFF1F3F6))
                        if (selectedWorkspace != null) {
                            Text(
                                selectedProject?.let { "Project: ${it.name}" } ?: "Workspace aktif",
                                style = MaterialTheme.typography.labelSmall,
                                color = Color(0xFF8993A2)
                            )
                        }
                    }
                    if (selectedWorkspace != null) {
                        TextButton(
                            onClick = { navigateHome() },
                            enabled = !loading,
                            modifier = Modifier.testTag("navigate_home")
                        ) { Text("‹ Home") }
                    }
                }

                if (selectedTab == "Explore" && selectedProject == null) {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("Jelajahi", style = MaterialTheme.typography.headlineMedium, color = Color(0xFFF1F3F6))
                        Text("Pilih Workspace, lihat DNA, dan buka Project.", color = Color(0xFFA2AAB6))
                        if (selectedWorkspace != null) {
                            Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text("Workspace aktif", style = MaterialTheme.typography.labelSmall, color = Color(0xFF8993A2))
                                    Text(selectedWorkspace!!.name, style = MaterialTheme.typography.titleLarge, color = Color(0xFFF1F3F6))
                                    if (workspaceOverviewDescription.isNotBlank()) {
                                        Text(workspaceOverviewDescription, style = MaterialTheme.typography.bodySmall, color = Color(0xFFA2AAB6))
                                    }
                                    val dnaSummary = when {
                                        dnaIdentity.isNotBlank() -> dnaIdentity.trim().take(120)
                                        dnaExtra.length() > 0 -> "Sudah diisi"
                                        else -> "Belum diisi"
                                    }
                                    Text("DNA Workspace: $dnaSummary", style = MaterialTheme.typography.bodySmall, color = Color(0xFFA2AAB6))
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                        OutlinedButton(onClick = { selectedTab = "Home"; status = "DNA Workspace dibuka di Home." }) { Text("Kelola DNA") }
                                        OutlinedButton(onClick = { navigateHome() }) { Text("Ganti Workspace") }
                                    }
                                }
                            }
                        }
                        Text("Workspace", style = MaterialTheme.typography.titleLarge, color = Color(0xFFE7EAF0))
                        if (workspaces.isEmpty() && !loading) {
                            Text("Belum ada Workspace. Buat Workspace dari Home.", color = Color(0xFF8993A2))
                        }
                        workspaces.forEach { ws ->
                            val active = selectedWorkspace?.id == ws.id
                            Surface(
                                Modifier.fillMaxWidth().clickable(enabled = !loading) { scope.launch { openWorkspaceInternal(ws) } },
                                color = if (active) Color(0xFF232A35) else Color(0xFF1A2029),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Row(Modifier.padding(horizontal = 15.dp, vertical = 15.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                        Text(ws.name, style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                        Text(if (active) "Workspace aktif" else "Workspace · Ketuk untuk membuka", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                    }
                                    Text("›", style = MaterialTheme.typography.headlineMedium, color = Color(0xFF8993A2))
                                }
                            }
                        }
                        if (selectedWorkspace != null) {
                            Text("Project", style = MaterialTheme.typography.titleLarge, color = Color(0xFFE7EAF0))
                            if (projects.isEmpty()) Text("Belum ada Project di Workspace ini.", color = Color(0xFF8993A2))
                            projects.forEach { project ->
                                Surface(Modifier.fillMaxWidth().clickable(enabled = !loading) { scope.launch { openProjectInternal(project) } }, color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp)) {
                                    Row(Modifier.padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                            Text(project.name, style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                            Text("Project · Buka detail", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                        }
                                        Text("›", style = MaterialTheme.typography.headlineMedium, color = Color(0xFF8993A2))
                                    }
                                }
                            }
                        }
                    }
                } else if (selectedTab == "Inbox") {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("Inbox", style = MaterialTheme.typography.headlineMedium, color = Color(0xFFF1F3F6))
                        Text("Aktivitas dan pekerjaan yang perlu ditindaklanjuti.", color = Color(0xFFA2AAB6))
                        if (workspaces.isEmpty()) {
                            Text("Belum ada Workspace. Buat Workspace untuk melihat aktivitas.", color = Color(0xFF8993A2))
                        } else {
                            Text(
                                selectedWorkspace?.let { "Workspace: ${it.name}" } ?: "Semua Workspace",
                                style = MaterialTheme.typography.titleSmall,
                                color = Color(0xFF8993A2)
                            )
                            OutlinedButton(onClick = {
                                scope.launch {
                                    loading = true
                                    try { loadInboxJobs(); status = "Aktivitas dimuat." }
                                    catch (e: Exception) { status = "Inbox gagal dimuat: " + (e.message ?: e.javaClass.simpleName) }
                                    finally { loading = false }
                                }
                            }, enabled = !loading) { Text(if (inboxLoaded) "Muat ulang" else "Muat aktivitas") }
                            if (inboxLoaded && inboxJobs.isEmpty()) {
                                Text("Belum ada pekerjaan tercatat.", color = Color(0xFF8993A2))
                            }
                            inboxJobs.forEach { job ->
                                Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Text(job.title, style = MaterialTheme.typography.titleSmall, color = Color(0xFFE7EAF0))
                                        Text(
                                            listOf(job.workspaceName, job.meta).filter { it.isNotBlank() }.joinToString(" · "),
                                            style = MaterialTheme.typography.bodySmall,
                                            color = Color(0xFF8993A2)
                                        )
                                    }
                                }
                            }
                        }
                    }
                } else if (selectedTab == "Copilot") {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("Copilot", style = MaterialTheme.typography.headlineMedium, color = Color(0xFFF1F3F6))
                        Text("Ruang percakapan kontekstual untuk Workspace dan Project aktif.", color = Color(0xFFA2AAB6))
                        val ws = selectedWorkspace
                        val pr = selectedProject
                        if (ws == null) {
                            Text("Pilih Workspace dan Project terlebih dahulu.", color = Color(0xFF8993A2))
                            Button(onClick = { selectedTab = "Explore" }) { Text("Ke Explore") }
                        } else if (pr == null) {
                            Text("Workspace: ${ws.name}", style = MaterialTheme.typography.titleSmall, color = Color(0xFF8993A2))
                            Text("Pilih Project untuk membuka Copilot.", color = Color(0xFFA2AAB6))
                            if (projects.isEmpty()) Text("Belum ada Project. Buat Project di Home.", color = Color(0xFF8993A2))
                            projects.forEach { project ->
                                OutlinedButton(onClick = {
                                    scope.launch { openProjectInternal(project) }
                                    selectedTab = "Copilot"
                                }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text(project.name) }
                            }
                            OutlinedButton(onClick = { selectedTab = "Home" }, enabled = !loading) { Text("Ke Home") }
                        } else {
                            Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text("Konteks aktif", style = MaterialTheme.typography.labelSmall, color = Color(0xFF8993A2))
                                    Text(ws.name, style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                    Text(pr.name, style = MaterialTheme.typography.bodyMedium, color = Color(0xFFA2AAB6))
                                    Text("Instruksi, pertanyaan, dan langkah kerja agent dijalankan di Studio.", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                    Button(onClick = { openStudio(ws, pr) }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text("Buka Copilot di Studio") }
                                    OutlinedButton(onClick = { selectedProject = null }, enabled = !loading) { Text("Ganti Project") }
                                }
                            }
                        }
                    }
                } else if (selectedWorkspace == null) {
                    Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                        Text("Mulai dari ide.", style = MaterialTheme.typography.headlineLarge, color = Color(0xFFF1F3F6))
                        Text("Pilih ruang kreatif untuk melanjutkan identitas, project, riset, dan media konten.", color = Color(0xFFA2AAB6))
                    }
                    Button(onClick = { showWorkspaceForm = !showWorkspaceForm }, enabled = !loading) {
                        Text(if (showWorkspaceForm) "Tutup form" else "Workspace baru")
                    }
                    if (showWorkspaceForm) {
                        Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                                Text("Workspace baru", style = MaterialTheme.typography.titleMedium)
                                OutlinedTextField(workspaceName, { workspaceName = it }, label = { Text("Nama Workspace") }, modifier = Modifier.fillMaxWidth().testTag("workspace_name"), singleLine = true)
                                OutlinedTextField(workspaceDescription, { workspaceDescription = it }, label = { Text("Arah singkat (opsional)") }, modifier = Modifier.fillMaxWidth().testTag("workspace_description"), minLines = 2)
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val createdName = workspaceName.trim()
                                            val payload = JSONObject().put("name", createdName).put("description", workspaceDescription.trim()).put("dna", JSONObject())
                                            val createdWorkspace = withContext(Dispatchers.IO) { client().execute("workspace.create", payload) }
                                            val createdId = createdWorkspace.optString("id")
                                            check(createdId.isNotBlank()) { "Server tidak mengembalikan ID Workspace." }
                                            showWorkspaceForm = false
                                            workspaceName = ""
                                            workspaceDescription = ""
                                            val data = withContext(Dispatchers.IO) { client().execute("workspace.list", JSONObject()) }
                                            workspaces.clear()
                                            val arr = data.optJSONArray("workspaces")
                                            if (arr != null) for (i in 0 until arr.length()) {
                                                val item = arr.optJSONObject(i) ?: continue
                                                workspaces.add(NamedId(item.optString("id"), item.optString("name").ifBlank { "Workspace" }))
                                            }
                                            val createdEntry = workspaces.firstOrNull { it.id == createdId }
                                                ?: NamedId(createdId, createdWorkspace.optString("name").ifBlank { createdName })
                                            if (workspaces.none { it.id == createdId }) workspaces.add(0, createdEntry)
                                            openWorkspaceInternal(createdEntry)
                                            status = "${workspaces.size} Workspace tersedia."
                                        } catch (e: Exception) {
                                            status = "Workspace gagal dibuat: ${e.message ?: e.javaClass.simpleName}"
                                        } finally { loading = false }
                                    }
                                }, enabled = workspaceName.trim().length >= 2 && !loading) { Text("Buat Workspace") }
                            }
                        }
                    }
                    Text("Workspace Anda", style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                    if (workspaces.isEmpty() && !loading) Text("Belum ada Workspace.", color = Color(0xFF8993A2))
                    workspaces.forEach { ws ->
                        Surface(
                            Modifier.fillMaxWidth().clickable(enabled = !loading) { scope.launch { openWorkspaceInternal(ws) } },
                            color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp)
                        ) {
                            Row(Modifier.padding(horizontal = 15.dp, vertical = 15.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(ws.name, style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                    Text("Workspace · Buka ruang kreatif", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                }
                                Text("›", style = MaterialTheme.typography.headlineMedium, color = Color(0xFF8993A2))
                            }
                        }
                    }
                } else if (selectedProject == null) {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Apa yang ingin dibuat?", style = MaterialTheme.typography.headlineMedium, color = Color(0xFFF1F3F6))
                        Text("Mulai dari ide atau brief. CS membantu mengembangkan konten sesuai konteks Workspace.", color = Color(0xFFA2AAB6))
                    }
                    val resumeProject = projects.firstOrNull { it.id == activeProjectId } ?: projects.firstOrNull()
                    if (resumeProject != null) {
                        Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("Lanjutkan pekerjaan", style = MaterialTheme.typography.labelSmall, color = Color(0xFF8993A2))
                                Text("Project aktif siap dilanjutkan.", style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                Text("Pilih Lanjutkan Project untuk detail, atau Buka Studio.", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                Button(
                                    onClick = { scope.launch { openProjectInternal(resumeProject) } },
                                    enabled = !loading,
                                    modifier = Modifier.fillMaxWidth()
                                ) { Text("Lanjutkan Project") }
                                OutlinedButton(
                                    onClick = { selectedWorkspace?.let { ws -> openStudio(ws, resumeProject) } },
                                    enabled = !loading,
                                    modifier = Modifier.fillMaxWidth()
                                ) { Text("Buka Studio") }
                            }
                        }
                    }
                    Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                            OutlinedTextField(newProjectTitle, { newProjectTitle = it }, label = { Text("Judul atau ide konten") }, placeholder = { Text("Apa yang ingin dikembangkan?") }, modifier = Modifier.fillMaxWidth().testTag("new_project_title"), singleLine = true)
                            OutlinedTextField(newProjectBrief, { newProjectBrief = it }, label = { Text("Arahan tambahan (opsional)") }, placeholder = { Text("Tujuan, audiens, format, referensi, batasan…") }, modifier = Modifier.fillMaxWidth().testTag("new_project_brief"), minLines = 3)
                            Button(onClick = {
                                scope.launch {
                                    loading = true
                                    try {
                                        val ws = selectedWorkspace!!
                                        val data = withContext(Dispatchers.IO) {
                                            client().execute("project.create", JSONObject().put("workspace_id", ws.id).put("title", newProjectTitle.trim()).put("brief", newProjectBrief.trim()))
                                        }
                                        val createdProject = NamedId(data.optString("id"), data.optString("title").ifBlank { newProjectTitle.trim() })
                                        projects.add(0, createdProject)
                                        newProjectTitle = ""
                                        newProjectBrief = ""
                                        openProjectInternal(createdProject)
                                    } catch (e: Exception) { status = "Project gagal dibuat: ${e.message ?: e.javaClass.simpleName}" }
                                    finally { loading = false }
                                }
                            }, enabled = newProjectTitle.isNotBlank() && !loading, modifier = Modifier.fillMaxWidth()) { Text("Mulai Project") }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("Project", style = MaterialTheme.typography.titleLarge, color = Color(0xFFE7EAF0))
                        TextButton(onClick = { showProjectForm = !showProjectForm }) { Text("Project baru") }
                    }
                    if (showProjectForm) {
                        Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedTextField(newProjectTitle, { newProjectTitle = it }, label = { Text("Nama Project") }, modifier = Modifier.fillMaxWidth())
                                OutlinedTextField(newProjectBrief, { newProjectBrief = it }, label = { Text("Brief konten") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val ws = selectedWorkspace!!
                                            val data = withContext(Dispatchers.IO) { client().execute("project.create", JSONObject().put("workspace_id", ws.id).put("title", newProjectTitle.trim()).put("brief", newProjectBrief.trim())) }
                                            val createdProject = NamedId(data.optString("id"), data.optString("title").ifBlank { newProjectTitle.trim() })
                                            projects.add(0, createdProject)
                                            newProjectTitle = ""
                                            newProjectBrief = ""
                                            showProjectForm = false
                                            openProjectInternal(createdProject)
                                            status = "Project dibuat."
                                        } catch (e: Exception) { status = "Project gagal dibuat." }
                                        finally { loading = false }
                                    }
                                }, enabled = newProjectTitle.isNotBlank() && !loading) { Text("Simpan Project") }
                            }
                        }
                    }
                    if (projects.isEmpty()) Text("Project yang dibuat akan muncul di sini.", color = Color(0xFF8993A2))
                    projects.forEach { project ->
                        Surface(Modifier.fillMaxWidth().clickable(enabled = !loading) { scope.launch { openProjectInternal(project) } }, color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp)) {
                            Row(Modifier.padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(project.name, style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                                    Text("Project · Lanjutkan pekerjaan", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                }
                                Text("›", style = MaterialTheme.typography.headlineMedium, color = Color(0xFF8993A2))
                            }
                        }
                    }
                    HorizontalDivider(color = Color(0xFF2B313B))
                    Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                                Column(Modifier.weight(1f)) {
                                    Text("DNA Workspace", style = MaterialTheme.typography.titleMedium)
                                    Text("Identitas, arah, karakter, dan standar konten", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                }
                                TextButton(onClick = { showDnaEditor = !showDnaEditor }) { Text(if (showDnaEditor) "Tutup" else "Edit DNA manual") }
                            }
                            OutlinedTextField(dnaPrompt, { dnaPrompt = it }, label = { Text("Susun DNA dengan AI (opsional)") }, placeholder = { Text("Ceritakan identitas, audiens, atau arah kreatif Workspace…") }, modifier = Modifier.fillMaxWidth().testTag("dna_prompt"), minLines = 2, enabled = !dnaGenerating)
                            OutlinedButton(onClick = {
                                val ws = selectedWorkspace ?: return@OutlinedButton
                                scope.launch {
                                    dnaGenerating = true
                                    dnaAssistIsError = false
                                    dnaAssistStatus = "AI sedang menyusun draf DNA dari konteks Workspace…"
                                    try {
                                        val draft = buildDnaWithAgent(ws.name, workspaceOverviewDescription, dnaObject(), dnaPrompt)
                                        val merged = JSONObject(dnaExtra.toString())
                                        val keys = draft.keys()
                                        while (keys.hasNext()) {
                                            val key = keys.next()
                                            if (!draft.isNull(key)) merged.put(key, draft.get(key))
                                        }
                                        setDna(merged)
                                        showDnaEditor = true
                                        dnaAssistStatus = "Draf DNA dari AI siap ditinjau. Belum disimpan; periksa isinya lalu tekan Simpan DNA."
                                    } catch (e: Exception) {
                                        val reason = e.message?.trim()?.takeIf { it.isNotBlank() } ?: e.javaClass.simpleName
                                        if (reason.startsWith("AI perlu klarifikasi")) {
                                            dnaAssistStatus = reason
                                        } else {
                                            dnaAssistIsError = true
                                            dnaAssistStatus = "Gagal menyusun DNA: $reason"
                                        }
                                    } finally { dnaGenerating = false }
                                }
                            }, enabled = !loading && !dnaGenerating) {
                                if (dnaGenerating) CircularProgressIndicator(modifier = Modifier.height(18.dp)) else Text("Susun DNA dengan AI")
                            }
                            if (dnaAssistStatus.isNotBlank()) {
                                Text(
                                    dnaAssistStatus,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = when {
                                        dnaAssistIsError -> Color(0xFFE5484D)
                                        dnaAssistStatus.contains("siap ditinjau") || dnaAssistStatus.contains("tersimpan") -> Color(0xFF7DD3A8)
                                        else -> Color(0xFFA2AAB6)
                                    }
                                )
                            }
                            if (showDnaEditor) {
                                OutlinedTextField(dnaIdentity, { dnaIdentity = it }, label = { Text("Identitas") }, modifier = Modifier.fillMaxWidth().testTag("dna_identity"))
                                OutlinedTextField(dnaDirection, { dnaDirection = it }, label = { Text("Arah dan tujuan") }, modifier = Modifier.fillMaxWidth().testTag("dna_direction"))
                                OutlinedTextField(dnaCharacter, { dnaCharacter = it }, label = { Text("Karakter") }, modifier = Modifier.fillMaxWidth().testTag("dna_character"))
                                OutlinedTextField(dnaRules, { dnaRules = it }, label = { Text("Aturan kerja") }, modifier = Modifier.fillMaxWidth().testTag("dna_rules"), minLines = 2)
                                OutlinedTextField(dnaStandards, { dnaStandards = it }, label = { Text("Standar konten") }, modifier = Modifier.fillMaxWidth().testTag("dna_standards"), minLines = 2)
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val ws = selectedWorkspace!!
                                            withContext(Dispatchers.IO) { client().execute("workspace.update_dna", JSONObject().put("workspace_id", ws.id).put("dna", dnaObject())) }
                                            dnaAssistIsError = false
                                            dnaAssistStatus = "DNA Workspace tersimpan."
                                        } catch (e: Exception) {
                                            dnaAssistIsError = true
                                            dnaAssistStatus = "DNA gagal disimpan: ${e.message ?: e.javaClass.simpleName}"
                                        }
                                        finally { loading = false }
                                    }
                                }, enabled = !loading && !dnaGenerating) { Text("Simpan DNA") }
                            }
                        }
                    }
                } else {
                    TextButton(onClick = { selectedProject = null }) { Text("‹ Semua Project") }
                    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text("Detail Project", style = MaterialTheme.typography.labelSmall, color = Color(0xFF8993A2))
                        Text(projectTitle.ifBlank { selectedProject!!.name }, style = MaterialTheme.typography.headlineMedium, color = Color(0xFFF1F3F6))
                        Text("Brief, riset, media, dan produksi dalam satu ruang kerja.", color = Color(0xFFA2AAB6))
                    }
                    Surface(color = Color(0xFF171C24), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                            OutlinedTextField(projectTitle, { projectTitle = it }, label = { Text("Judul Project") }, modifier = Modifier.fillMaxWidth().testTag("project_title"))
                            OutlinedTextField(projectBrief, { projectBrief = it }, label = { Text("Brief dan arahan konten") }, modifier = Modifier.fillMaxWidth().testTag("project_brief"), minLines = 4)
                            Button(onClick = {
                                scope.launch {
                                    loading = true
                                    try {
                                        val ws = selectedWorkspace!!
                                        val pr = selectedProject!!
                                        withContext(Dispatchers.IO) { client().execute("project.update", JSONObject().put("workspace_id", ws.id).put("project_id", pr.id).put("title", projectTitle.trim()).put("brief", projectBrief)) }
                                        status = "Project tersimpan."
                                    } catch (e: Exception) { status = "Project gagal disimpan: ${e.message ?: e.javaClass.simpleName}" }
                                    finally { loading = false }
                                }
                            }, enabled = projectTitle.isNotBlank() && !loading) { Text("Simpan perubahan") }
                        }
                    }
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = Color(0xFF171C24)),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            Text("Lanjutkan pekerjaan", style = MaterialTheme.typography.titleMedium, color = Color(0xFFE7EAF0))
                            Text("Semua alat kerja Project tersedia dari sini.", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                            Button(
                                onClick = {
                                    val ws = selectedWorkspace!!
                                    val pr = selectedProject!!
                                    startActivity(Intent(this@ProductShellActivity, StudioActivity::class.java).putExtra("workspace_id", ws.id).putExtra("project_id", pr.id).putExtra("workspace_name", ws.name).putExtra("project_title", projectTitle.ifBlank { pr.name }))
                                },
                                enabled = !loading,
                                modifier = Modifier.fillMaxWidth()
                            ) { Text("Buka Studio") }
                            HorizontalDivider(color = Color(0xFF2B313B))
                            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text("Research & referensi", style = MaterialTheme.typography.titleSmall, color = Color(0xFFE7EAF0))
                                Text("Kumpulkan sumber, analisis referensi, dan verifikasi klaim.", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                OutlinedButton(
                                    onClick = {
                                        val ws = selectedWorkspace!!
                                        val pr = selectedProject!!
                                        startActivity(Intent(this@ProductShellActivity, ResearchActivity::class.java).putExtra("workspace_id", ws.id).putExtra("project_id", pr.id).putExtra("workspace_name", ws.name).putExtra("project_title", projectTitle.ifBlank { pr.name }))
                                    },
                                    enabled = !loading,
                                    modifier = Modifier.fillMaxWidth()
                                ) { Text("Riset & Sumber") }
                            }
                            HorizontalDivider(color = Color(0xFF2B313B))
                            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text("Library, Editing & Output", style = MaterialTheme.typography.titleSmall, color = Color(0xFFE7EAF0))
                                Text("Kelola media, timeline, hasil render, QC, dan paket publikasi.", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                                OutlinedButton(
                                    onClick = {
                                        val ws = selectedWorkspace!!
                                        val pr = selectedProject!!
                                        startActivity(Intent(this@ProductShellActivity, LibraryActivity::class.java).putExtra("workspace_id", ws.id).putExtra("project_id", pr.id).putExtra("workspace_name", ws.name).putExtra("project_title", projectTitle.ifBlank { pr.name }))
                                    },
                                    enabled = !loading,
                                    modifier = Modifier.fillMaxWidth()
                                ) { Text("Gallery & Media") }
                            }
                        }
                    }
                }

                if (loading) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CircularProgressIndicator(modifier = Modifier.height(16.dp))
                    Text("Memproses…", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8993A2))
                }
                if (status.isNotBlank()) Text(
                    status,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (status.contains("gagal", ignoreCase = true)) Color(0xFFE5484D) else Color(0xFFA2AAB6)
                )
                Spacer(Modifier.height(24.dp))
                }
                Surface(
                    color = Color(0xFF171C24),
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)
                ) {
                    Row(
                        Modifier.fillMaxWidth().padding(5.dp),
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        listOf("Home", "Inbox", "Explore", "Copilot").forEach { tab ->
                            val active = selectedTab == tab
                            Surface(
                                color = if (active) Color(0xFF303846) else Color.Transparent,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.weight(1f).testTag("tab_${tab.lowercase()}")
                                    .clickable(enabled = !loading) {
                                        selectedTab = tab
                                        when (tab) {
                                            "Home" -> {
                                                if (selectedProject != null) selectedProject = null
                                                status = if (selectedWorkspace != null) "Workspace aktif: ${selectedWorkspace!!.name}" else "Pilih Workspace untuk melanjutkan."
                                            }
                                            "Inbox" -> {
                                                if (workspaces.isEmpty()) {
                                                    status = "Belum ada Workspace untuk melihat aktivitas."
                                                } else scope.launch {
                                                    loading = true
                                                    try {
                                                        loadInboxJobs()
                                                        status = if (selectedWorkspace != null) "Aktivitas Workspace dimuat." else "Aktivitas semua Workspace dimuat."
                                                    } catch (e: Exception) {
                                                        status = "Inbox gagal dimuat: " + (e.message ?: e.javaClass.simpleName)
                                                    } finally { loading = false }
                                                }
                                            }
                                            "Explore" -> {
                                                selectedProject = null
                                                status = if (selectedWorkspace != null) "Jelajahi Workspace, DNA, dan Project." else "Pilih Workspace untuk menjelajahi konten."
                                            }
                                            "Copilot" -> {
                                                val ws = selectedWorkspace
                                                val pr = selectedProject
                                                if (ws != null && pr != null) {
                                                    openStudio(ws, pr)
                                                    status = "Copilot dibuka untuk ${pr.name}."
                                                } else {
                                                    status = "Pilih Project untuk memulai Copilot."
                                                }
                                            }
                                        }
                                    }
                            ) {
                                Column(
                                    Modifier.fillMaxWidth().padding(vertical = 10.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                    verticalArrangement = Arrangement.spacedBy(2.dp)
                                ) {
                                    Text(
                                        tab,
                                        color = if (active) Color(0xFFF1F3F6) else Color(0xFF8993A2),
                                        style = if (active) MaterialTheme.typography.labelLarge else MaterialTheme.typography.labelMedium
                                    )
                                    if (active) Surface(
                                        color = Color(0xFFE7EAF0),
                                        shape = RoundedCornerShape(4.dp),
                                        modifier = Modifier.height(3.dp).fillMaxWidth(0.32f)
                                    ) {}
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
