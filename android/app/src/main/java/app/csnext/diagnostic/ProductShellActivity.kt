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
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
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
                    ProductShell(url, token, savedWorkspaceId, savedProjectId)
                }
            }
        }
    }

    private data class NamedId(val id: String, val name: String)

    @Composable
    private fun ProductShell(
        url: String,
        token: String,
        savedWorkspaceId: String,
        savedProjectId: String,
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
            dnaIdentity = value.optString("identity")
            dnaDirection = value.optString("direction")
            dnaCharacter = value.optString("character")
            dnaRules = value.optString("rules")
            dnaStandards = value.optString("content_standards")
        }

        fun dnaObject() = JSONObject()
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
                            bootMessage = "Menyiapkan ruang kerja pertama kali"
                            runtimeDetail = "Pemasangan komponen lokal bisa memerlukan beberapa menit."
                            withContext(Dispatchers.IO) {
                                RuntimeSetup.ensureRuntime(this@ProductShellActivity) { line ->
                                    Log.i("CsNextRuntime", line)
                                    runtimeDetail = line
                                }
                            }
                        }
                        bootMessage = "Menyalakan layanan lokal…"
                        runtimeDetail = ""
                        startBridgeService()
                        var healthy = false
                        val deadline = System.currentTimeMillis() + 120_000
                        while (System.currentTimeMillis() < deadline && !healthy) {
                            healthy = bridgeHealthy()
                            if (!healthy) withContext(Dispatchers.IO) { Thread.sleep(1000) }
                        }
                        check(healthy) { "Layanan lokal belum merespons. Coba lagi." }
                    }
                    runtimeReady = true
                    loadAndResume()
                } catch (e: Exception) {
                    bootError = e.message ?: e.javaClass.simpleName
                    bootMessage = "Ruang kerja belum siap"
                }
            }
        }

        LaunchedEffect(bootAttempt) { provisionOrStartRuntime() }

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
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(
                            Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text("DNA Workspace", style = MaterialTheme.typography.titleMedium)
                            Text("Menjadi arah dan standar kerja agent. Bisa diperbarui kapan saja.")
                            OutlinedTextField(
                                dnaIdentity, { dnaIdentity = it },
                                label = { Text("Identitas") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_identity")
                            )
                            OutlinedTextField(
                                dnaDirection, { dnaDirection = it },
                                label = { Text("Arah dan tujuan") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_direction")
                            )
                            OutlinedTextField(
                                dnaCharacter, { dnaCharacter = it },
                                label = { Text("Karakter") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_character")
                            )
                            OutlinedTextField(
                                dnaRules, { dnaRules = it },
                                label = { Text("Aturan kerja") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_rules"),
                                minLines = 2
                            )
                            OutlinedTextField(
                                dnaStandards, { dnaStandards = it },
                                label = { Text("Standar konten") },
                                modifier = Modifier.fillMaxWidth().testTag("dna_standards"),
                                minLines = 2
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
                                        status = "DNA Workspace tersimpan."
                                    } catch (e: Exception) {
                                        status = "Gagal menyimpan DNA: ${e.message}"
                                    } finally {
                                        loading = false
                                    }
                                }
                            }, enabled = !loading) { Text("Simpan DNA") }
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
