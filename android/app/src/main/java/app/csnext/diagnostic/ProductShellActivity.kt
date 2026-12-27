package app.csnext.diagnostic

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.lightColorScheme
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
                colorScheme = lightColorScheme(
                    primary = Color(0xFF33493D),
                    secondary = Color(0xFF5B665F),
                    background = Color(0xFFFAFAF8),
                    surface = Color(0xFFFAFAF8)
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
            val payload = if (text.isBlank()) JSONObject() else JSONObject(text)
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
        var bootMessage by remember { mutableStateOf("Menyiapkan ruang kerja…") }
        var runtimeDetail by remember { mutableStateOf("") }
        var bootError by remember { mutableStateOf<String?>(null) }
        var status by remember { mutableStateOf("") }
        val workspaces = remember { mutableStateListOf<NamedId>() }
        val projects = remember { mutableStateListOf<NamedId>() }
        var selectedWorkspace by remember { mutableStateOf<NamedId?>(null) }
        var selectedProject by remember { mutableStateOf<NamedId?>(null) }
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

        suspend fun buildDnaWithAgent(workspaceName: String, userContext: String): JSONObject =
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
                val providerConfigured = !prefs.getString("provider", "").isNullOrBlank()
                val provider = prefs.getString("provider", "").orEmpty().ifBlank { "kilo" }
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
                check(healthy) { "AI lokal belum siap. Periksa status runtime dan provider." }

                if (!providerConfigured) {
                    CybaraConfiguration.registerProvider(
                        this@ProductShellActivity, "kilo", "kilo-auto/free", "",
                        gatewayUrl, gatewayKey, false
                    ) { Log.i("CsNextDNA", it) }
                }

                val agents = gatewayRequest("GET", "$gatewayUrl/api/agents", gatewayKey, null)
                val list = agents.optJSONArray("agents") ?: agents.optJSONArray("data")
                    ?: agents.optJSONArray("items") ?: JSONArray()
                val expectedName = "CS-next $provider agent"
                var agentId = ""
                for (i in 0 until list.length()) {
                    val item = list.optJSONObject(i) ?: continue
                    if (item.optString("name") == expectedName) {
                        agentId = item.optString("id")
                        break
                    }
                }
                if (agentId.isBlank() && list.length() > 0) agentId = list.optJSONObject(0)?.optString("id").orEmpty()
                check(agentId.isNotBlank()) { "Belum ada agent AI terdaftar. Selesaikan penyiapan AI satu kali terlebih dahulu." }

                val prompt = """
                    Susun rancangan DNA Workspace Content Studio berdasarkan informasi berikut.
                    Nama Workspace: $workspaceName
                    Keterangan pengguna: ${userContext.ifBlank { "(belum ada keterangan tambahan)" }}

                    Jangan mengarang fakta, target audiens, niche, gaya, platform, atau preferensi yang tidak diberikan.
                    Bila informasi yang hilang benar-benar menghalangi rancangan yang berguna, ajukan SATU pertanyaan klarifikasi dan keluarkan JSON:
                    {"needs_clarification":"pertanyaan singkat"}
                    Jika cukup, keluarkan JSON valid saja, tanpa Markdown, dengan bentuk:
                    {"dna":{"identity":"...","direction":"...","character":"...","rules":"...","content_standards":"..."}}
                    Isi dengan rumusan operasional yang spesifik dari konteks yang tersedia. Tandai bagian yang belum ditentukan sebagai fleksibel, jangan membuatnya menjadi aturan wajib. DNA adalah preferensi Workspace, bukan batas yang mengalahkan instruksi terbaru pengguna.
                """.trimIndent()
                val response = gatewayRequest(
                    "POST", "$gatewayUrl/api/chat", gatewayKey,
                    JSONObject().put("agentId", agentId).put("message", prompt)
                )
                val parts = mutableListOf<String>()
                collectAgentText(response, parts)
                val raw = parts.distinct().joinToString("\n").ifBlank { response.toString() }
                val start = raw.indexOf('{')
                val end = raw.lastIndexOf('}')
                check(start >= 0 && end > start) { "Agent tidak mengembalikan rancangan DNA terstruktur: " + raw.take(500) }
                val result = JSONObject(raw.substring(start, end + 1))
                if (result.has("needs_clarification")) {
                    throw IllegalStateException("AI perlu klarifikasi: " + result.optString("needs_clarification"))
                }
                result.optJSONObject("dna") ?: throw IllegalStateException("Respons AI tidak memiliki objek DNA")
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
                    withContext(Dispatchers.Main) { runtimeDetail = snapshot.message }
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
                bootMessage = "Menyiapkan ruang kerja…"
                runtimeDetail = ""
                try {
                    if (!bridgeHealthy()) {
                        val ready = withContext(Dispatchers.IO) {
                            RuntimeSetup.isRuntimeReady(this@ProductShellActivity)
                        }
                        if (!ready) {
                            bootMessage = "Menyiapkan ruang kerja"
                            runtimeDetail = "Komponen lokal dipasang sekali pada pemakaian pertama. Penyiapan tetap berjalan bila layar ini ditinggalkan."
                            provisionWithService()
                        }
                        bootMessage = "Menyalakan layanan lokal…"
                        runtimeDetail = ""
                        startBridgeService()
                        val healthy = awaitBridgeHealth(120_000)
                        if (!healthy) throw IllegalStateException(bridgeFailure())
                    }
                    runtimeReady = true
                    loadAndResume()
                } catch (e: Exception) {
                    bootError = e.message ?: e.javaClass.simpleName
                    bootMessage = "Ruang kerja belum siap"
                    runtimeDetail = ""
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
                Spacer(Modifier.height(20.dp))
                if (bootError != null) {
                    Text("Ruang kerja belum siap", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(6.dp))
                    Text(bootError ?: "", style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(14.dp))
                    Button(onClick = { bootAttempt++ }) { Text("Coba lagi") }
                } else {
                    CircularProgressIndicator()
                    Spacer(Modifier.height(14.dp))
                    Text(bootMessage, style = MaterialTheme.typography.titleMedium)
                    if (runtimeDetail.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            runtimeDetail,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.secondary
                        )
                    }
                }
            }
            return
        }

        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Column {
                    Text(
                        "CONTENT STUDIO",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                    Text("CS-next", style = MaterialTheme.typography.headlineMedium)
                }
            }
            if (selectedWorkspace == null) {
                Text("Workspace", style = MaterialTheme.typography.titleLarge)
                Text("Pilih ruang kerja. DNA, Project, riset, dan media tersimpan di dalam Workspace.")
                Button(
                    onClick = { showWorkspaceForm = !showWorkspaceForm },
                    enabled = !loading
                ) { Text("Workspace baru") }
                if (showWorkspaceForm) {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(
                            Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text("Buat Workspace", style = MaterialTheme.typography.titleMedium)
                            OutlinedTextField(
                                workspaceName, { workspaceName = it },
                                label = { Text("Nama") },
                                modifier = Modifier.fillMaxWidth().testTag("workspace_name"),
                                singleLine = true
                            )
                            OutlinedTextField(
                                workspaceDescription, { workspaceDescription = it },
                                label = { Text("Deskripsi") },
                                modifier = Modifier.fillMaxWidth().testTag("workspace_description")
                            )
                            Button(onClick = {
                                scope.launch {
                                    loading = true
                                    try {
                                        val payload = JSONObject().put("name", workspaceName.trim())
                                            .put("description", workspaceDescription.trim())
                                            .put("dna", JSONObject())
                                        val created = withContext(Dispatchers.IO) {
                                            client().execute("workspace.create", payload)
                                        }
                                        showWorkspaceForm = false
                                        workspaceName = ""
                                        workspaceDescription = ""
                                        status = "Workspace dibuat: ${created.optString("name")}"
                                        val data = withContext(Dispatchers.IO) {
                                            client().execute("workspace.list", JSONObject())
                                        }
                                        workspaces.clear()
                                        val arr = data.optJSONArray("workspaces")
                                        if (arr != null) for (i in 0 until arr.length()) {
                                            val o = arr.optJSONObject(i) ?: continue
                                            workspaces.add(
                                                NamedId(o.optString("id"), o.optString("name").ifBlank { "Workspace" })
                                            )
                                        }
                                        status = if (workspaces.isEmpty()) "Belum ada Workspace."
                                        else "${workspaces.size} Workspace tersedia."
                                    } catch (e: Exception) {
                                        status = "Gagal membuat Workspace: ${e.message}"
                                    } finally {
                                        loading = false
                                    }
                                }
                            }, enabled = workspaceName.trim().length >= 2 && !loading) { Text("Buat Workspace") }
                        }
                    }
                }
                if (workspaces.isEmpty() && !loading) Text("Belum ada Workspace.")
                workspaces.forEach { ws ->
                    Card(modifier = Modifier.fillMaxWidth().clickable(enabled = !loading) {
                        scope.launch { openWorkspaceInternal(ws) }
                    }) {
                        Column(
                            Modifier.padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            Text(ws.name, style = MaterialTheme.typography.titleMedium)
                            Text(
                                "Buka Workspace",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.secondary
                            )
                        }
                    }
                }
            } else {
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f)) {
                        Text(selectedWorkspace!!.name, style = MaterialTheme.typography.titleLarge)
                        Text("Workspace")
                    }
                    TextButton(onClick = {
                        selectedWorkspace = null
                        selectedProject = null
                        scope.launch { loadAndResume() }
                    }, enabled = !loading) { Text("Semua") }
                }
                if (selectedProject == null) {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(18.dp),
                        colors = CardDefaults.cardColors(containerColor = Color.White)
                    ) {
                        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text("DNA Workspace", style = MaterialTheme.typography.titleLarge)
                            Text(
                                "AI membantu merumuskan identitas dan standar Workspace. Kamu cukup jelaskan kebutuhan; hasilnya bisa ditinjau sebelum disimpan.",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            OutlinedTextField(
                                dnaPrompt, { dnaPrompt = it },
                                label = { Text("Ceritakan Workspace ini (opsional)") },
                                placeholder = { Text("Contoh: studio untuk mengembangkan konten edukasi dan dokumenter...") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_prompt"),
                                minLines = 2
                            )
                            Button(
                                onClick = {
                                    val ws = selectedWorkspace ?: return@Button
                                    scope.launch {
                                        dnaGenerating = true
                                        dnaAssistStatus = "AI sedang menyusun rancangan DNA…"
                                        try {
                                            val draft = buildDnaWithAgent(ws.name, dnaPrompt)
                                            val merged = JSONObject(dnaExtra.toString())
                                            val keys = draft.keys()
                                            while (keys.hasNext()) {
                                                val key = keys.next()
                                                merged.put(key, draft.get(key))
                                            }
                                            setDna(merged)
                                            showDnaEditor = true
                                            dnaAssistStatus = "Rancangan siap ditinjau. Periksa dan simpan jika sudah sesuai."
                                        } catch (e: Exception) {
                                            dnaAssistStatus = e.message ?: "Gagal menyusun DNA dengan AI."
                                        } finally {
                                            dnaGenerating = false
                                        }
                                    }
                                },
                                enabled = !loading && !dnaGenerating
                            ) {
                                if (dnaGenerating) CircularProgressIndicator() else Text("Susun DNA dengan AI")
                            }
                            if (dnaAssistStatus.isNotBlank()) {
                                Text(dnaAssistStatus, style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.secondary)
                            }
                            if (!showDnaEditor) {
                                OutlinedButton(
                                    onClick = { showDnaEditor = true },
                                    enabled = !loading
                                ) { Text("Edit DNA manual") }
                            } else {
                                Text("Tinjau dan sesuaikan", style = MaterialTheme.typography.titleMedium)
                                OutlinedTextField(
                                    dnaIdentity, { dnaIdentity = it }, label = { Text("Identitas") },
                                    modifier = Modifier.fillMaxWidth().testTag("dna_identity")
                                )
                                OutlinedTextField(
                                    dnaDirection, { dnaDirection = it }, label = { Text("Arah dan tujuan") },
                                    modifier = Modifier.fillMaxWidth().testTag("dna_direction")
                                )
                                OutlinedTextField(
                                    dnaCharacter, { dnaCharacter = it }, label = { Text("Karakter") },
                                    modifier = Modifier.fillMaxWidth().testTag("dna_character")
                                )
                                OutlinedTextField(
                                    dnaRules, { dnaRules = it }, label = { Text("Aturan kerja") },
                                    modifier = Modifier.fillMaxWidth().testTag("dna_rules"), minLines = 2
                                )
                                OutlinedTextField(
                                    dnaStandards, { dnaStandards = it }, label = { Text("Standar konten") },
                                    modifier = Modifier.fillMaxWidth().testTag("dna_standards"), minLines = 2
                                )
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val ws = selectedWorkspace!!
                                            withContext(Dispatchers.IO) {
                                                client().execute(
                                                    "workspace.update_dna",
                                                    JSONObject().put("workspace_id", ws.id).put("dna", dnaObject())
                                                )
                                            }
                                            dnaAssistStatus = "DNA Workspace tersimpan."
                                            status = "DNA Workspace tersimpan."
                                        } catch (e: Exception) {
                                            dnaAssistStatus = "Gagal menyimpan DNA: " + (e.message ?: "unknown error")
                                        } finally {
                                            loading = false
                                        }
                                    }
                                }, enabled = !loading && !dnaGenerating) { Text("Simpan DNA") }
                                TextButton(onClick = { showDnaEditor = false }) { Text("Tutup editor") }
                            }
                        }
                    }
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("Project", style = MaterialTheme.typography.titleLarge)
                        Button(onClick = { showProjectForm = !showProjectForm }) { Text("Project baru") }
                    }
                    if (showProjectForm) {
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Column(
                                Modifier.padding(14.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                OutlinedTextField(
                                    newProjectTitle, { newProjectTitle = it },
                                    label = { Text("Nama Project") },
                                    modifier = Modifier.fillMaxWidth().testTag("new_project_title")
                                )
                                OutlinedTextField(
                                    newProjectBrief, { newProjectBrief = it },
                                    label = { Text("Brief / ide konten") },
                                    modifier = Modifier.fillMaxWidth().testTag("new_project_brief"),
                                    minLines = 3
                                )
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val ws = selectedWorkspace!!
                                            val data = withContext(Dispatchers.IO) {
                                                client().execute(
                                                    "project.create",
                                                    JSONObject().put("workspace_id", ws.id)
                                                        .put("title", newProjectTitle.trim())
                                                        .put("brief", newProjectBrief.trim())
                                                )
                                            }
                                            projects.add(
                                                0,
                                                NamedId(data.optString("id"), data.optString("title"))
                                            )
                                            newProjectTitle = ""
                                            newProjectBrief = ""
                                            showProjectForm = false
                                            status = "Project dibuat."
                                        } catch (e: Exception) {
                                            status = "Gagal membuat Project: ${e.message}"
                                        } finally {
                                            loading = false
                                        }
                                    }
                                }, enabled = newProjectTitle.isNotBlank() && !loading) { Text("Simpan Project") }
                            }
                        }
                    }
                    if (projects.isEmpty()) {
                        Text("Belum ada Project. Buat Project dari ide atau brief konten.")
                    }
                    projects.forEach { project ->
                        Card(modifier = Modifier.fillMaxWidth().clickable(enabled = !loading) {
                            scope.launch { openProjectInternal(project) }
                        }) {
                            Column(
                                Modifier.padding(14.dp),
                                verticalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Text(project.name, style = MaterialTheme.typography.titleMedium)
                                Text(
                                    "Draft · Buka detail",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.secondary
                                )
                            }
                        }
                    }
                } else {
                    TextButton(onClick = { selectedProject = null }) { Text("← Kembali ke Project") }
                    Text("Detail Project", style = MaterialTheme.typography.titleLarge)
                    OutlinedTextField(
                        projectTitle, { projectTitle = it },
                        label = { Text("Judul") },
                        modifier = Modifier.fillMaxWidth().testTag("project_title")
                    )
                    OutlinedTextField(
                        projectBrief, { projectBrief = it },
                        label = { Text("Brief konten") },
                        modifier = Modifier.fillMaxWidth().testTag("project_brief"),
                        minLines = 5
                    )
                    Button(onClick = {
                        scope.launch {
                            loading = true
                            try {
                                val ws = selectedWorkspace!!
                                val pr = selectedProject!!
                                withContext(Dispatchers.IO) {
                                    client().execute(
                                        "project.update",
                                        JSONObject().put("workspace_id", ws.id)
                                            .put("project_id", pr.id)
                                            .put("title", projectTitle.trim())
                                            .put("brief", projectBrief)
                                    )
                                }
                                status = "Project tersimpan."
                            } catch (e: Exception) {
                                status = "Gagal menyimpan Project: ${e.message}"
                            } finally {
                                loading = false
                            }
                        }
                    }, enabled = projectTitle.isNotBlank() && !loading) { Text("Simpan perubahan") }
                    Button(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(
                            Intent(this@ProductShellActivity, StudioActivity::class.java)
                                .putExtra("workspace_id", ws.id)
                                .putExtra("project_id", pr.id)
                        )
                    }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text("Buka Studio") }
                    Text("Bagian lain Project", style = MaterialTheme.typography.titleMedium)
                    OutlinedButton(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(
                            Intent(this@ProductShellActivity, ResearchActivity::class.java)
                                .putExtra("workspace_id", ws.id)
                                .putExtra("project_id", pr.id)
                        )
                    }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text("Riset & Sumber") }
                    OutlinedButton(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(
                            Intent(this@ProductShellActivity, LibraryActivity::class.java)
                                .putExtra("workspace_id", ws.id)
                                .putExtra("project_id", pr.id)
                        )
                    }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text("Gallery & Media") }
                }
            }
            if (status.isNotBlank()) {
                Text(
                    status,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.secondary
                )
            }
        }
    }
}
