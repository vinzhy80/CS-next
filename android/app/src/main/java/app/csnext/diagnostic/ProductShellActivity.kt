package app.csnext.diagnostic

import android.content.Intent
import android.os.Bundle
import android.net.Uri
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.security.SecureRandom

/**
 * First usable Workspace/Project slice on the authenticated local Bridge.
 * Workspace DNA and Project brief are editable and persisted through domain
 * operations; this screen does not duplicate or replace domain storage.
 */
class ProductShellActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val initialUrl = prefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        var initialToken = prefs.getString("bridge_token", "").orEmpty()
        if (initialToken.length < 32) {
            val bytes = ByteArray(32)
            SecureRandom().nextBytes(bytes)
            initialToken = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
            check(prefs.edit().putString("bridge_token", initialToken).commit()) {
                "Tidak dapat menyimpan token Bridge"
            }
        }
        val studioPrefs = getSharedPreferences("studio-settings", MODE_PRIVATE)
        val savedWorkspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val savedProjectId = studioPrefs.getString("project_id", "").orEmpty()
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    ProductShell(initialUrl, initialToken, savedWorkspaceId, savedProjectId)
                }
            }
        }
    }

    private data class NamedId(val id: String, val name: String)

    @Composable
    private fun ProductShell(
        initialUrl: String,
        initialToken: String,
        savedWorkspaceId: String,
        savedProjectId: String,
    ) {
        var url by remember { mutableStateOf(initialUrl) }
        var token by remember { mutableStateOf(initialToken) }
        var status by remember { mutableStateOf("Hubungkan ke runtime CS-next.") }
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
        var provisioning by remember { mutableStateOf(false) }
        val scope = rememberCoroutineScope()

        fun client(): CsBridgeClient = CsBridgeClient(url.trim(), token.trim())
        fun saveBridgeSettings() {
            val normalized = url.trim()
            val uri = Uri.parse(normalized)
            check(normalized.matches(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$"))) {
                "Gunakan URL loopback seperti http://127.0.0.1:8765"
            }
            check(uri.port in 1024..65535) { "Port Bridge harus berada di antara 1024 dan 65535" }
            check(getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE).edit()
                .putString("bridge_url", normalized)
                .putString("bridge_token", token.trim())
                .putInt("bridge_port", uri.port)
                .commit()) { "Tidak dapat menyimpan pengaturan Bridge" }
        }
        fun startBridgeRuntime() {
            try {
                saveBridgeSettings()
                val intent = Intent(this@ProductShellActivity, CsBridgeService::class.java)
                    .setAction(CsBridgeService.ACTION_START)
                if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
                    startForegroundService(intent)
                } else {
                    startService(intent)
                }
                status = "Runtime Bridge sedang dimulai…"
            } catch (e: Exception) {
                status = "Gagal memulai runtime: ${e.message}"
            }
        }
        fun checkBridgeHealth() {
            scope.launch {
                loading = true
                status = "Memeriksa Bridge…"
                try {
                    saveBridgeSettings()
                    val health = withContext(Dispatchers.IO) { client().health() }
                    status = if (health.optBoolean("bridge_ready")) {
                        "Bridge siap. Penyimpanan lokal aktif."
                    } else {
                        "Bridge aktif, tetapi runtime belum siap."
                    }
                } catch (e: Exception) {
                    status = "Bridge belum tersedia: ${e.message}"
                } finally { loading = false }
            }
        }
        fun provisionRuntime() {
            scope.launch {
                provisioning = true
                status = "Menyiapkan runtime lokal (Debian ARM64 + CS engine + Cybara). Proses ini bisa memerlukan beberapa menit…"
                try {
                    withContext(Dispatchers.IO) {
                        RuntimeSetup.provision(this@ProductShellActivity) { line ->
                            Log.i("CsNextRuntime", line)
                        }
                    }
                    status = "Runtime lokal siap. Menyalakan Bridge…"
                    startBridgeRuntime()
                } catch (e: Exception) {
                    status = "Gagal menyiapkan runtime: ${e.message ?: e.javaClass.simpleName}"
                } finally { provisioning = false }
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

        fun loadWorkspaces() {
            scope.launch {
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
                    status = if (workspaces.isEmpty()) "Belum ada Workspace." else "${workspaces.size} Workspace tersedia."
                } catch (e: Exception) {
                    status = "Gagal memuat Workspace: ${e.message}"
                } finally { loading = false }
            }
        }

        fun openWorkspace(workspace: NamedId) {
            scope.launch {
                loading = true
                status = "Membuka Workspace…"
                try {
                    val c = client()
                    getSharedPreferences("studio-settings", MODE_PRIVATE).edit()
                        .putString("workspace_id", workspace.id)
                        .remove("project_id")
                        .remove("reference_id")
                        .remove("research_id")
                        .apply()
                    val detail = withContext(Dispatchers.IO) {
                        c.execute("workspace.get", JSONObject().put("workspace_id", workspace.id))
                    }
                    selectedWorkspace = workspace
                    setDna(detail.optJSONObject("dna"))
                    projects.clear()
                    selectedProject = null
                    val data = withContext(Dispatchers.IO) {
                        c.execute("project.list", JSONObject().put("workspace_id", workspace.id))
                    }
                    val arr = data.optJSONArray("projects")
                    if (arr != null) for (i in 0 until arr.length()) {
                        val o = arr.optJSONObject(i) ?: continue
                        projects.add(NamedId(o.optString("id"), o.optString("title").ifBlank { "Project" }))
                    }
                    status = "Workspace: ${workspace.name}"
                } catch (e: Exception) {
                    status = "Gagal membuka Workspace: ${e.message}"
                } finally { loading = false }
            }
        }

        fun openProject(project: NamedId) {
            scope.launch {
                loading = true
                status = "Memuat Project…"
                try {
                    val ws = selectedWorkspace ?: return@launch
                    getSharedPreferences("studio-settings", MODE_PRIVATE).edit()
                        .putString("workspace_id", ws.id)
                        .putString("project_id", project.id)
                        .apply()
                    val data = withContext(Dispatchers.IO) {
                        client().execute("project.get", JSONObject().put("workspace_id", ws.id).put("project_id", project.id))
                    }
                    selectedProject = project
                    projectTitle = data.optString("title")
                    projectBrief = data.optString("brief")
                    status = "Project siap diedit."
                } catch (e: Exception) {
                    status = "Gagal membuka Project: ${e.message}"
                } finally { loading = false }
            }
        }

        LaunchedEffect(savedWorkspaceId) {
            if (savedWorkspaceId.isNotBlank()) {
                loadWorkspaces()
            }
        }

        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Column {
                    Text("CONTENT STUDIO", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                    Text("CS-next", style = MaterialTheme.typography.headlineMedium)
                }
                TextButton(onClick = {
                    startActivity(Intent(this@ProductShellActivity, StudioActivity::class.java))
                }) {
                    Text("Studio")
                }
            }
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Runtime lokal", style = MaterialTheme.typography.titleMedium)
                    Text("Siapkan runtime lokal sekali, lalu nyalakan Bridge dan periksa koneksi.")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { provisionRuntime() }, enabled = !loading && !provisioning) {
                            Text(if (provisioning) "Menyiapkan…" else "Siapkan runtime")
                        }
                        Button(onClick = { startBridgeRuntime() }, enabled = !loading && !provisioning) { Text("Mulai") }
                        Button(onClick = { checkBridgeHealth() }, enabled = !loading && !provisioning) { Text("Periksa") }
                    }
                }
            }
            if (selectedWorkspace == null) {
                Text("Workspace", style = MaterialTheme.typography.titleLarge)
                Text("Identitas, DNA, referensi, media, dan hasil kerja tersimpan di Workspace.")
                OutlinedTextField(url, { url = it }, label = { Text("Bridge URL") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                OutlinedTextField(token, { token = it }, label = { Text("Token runtime") }, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth(), singleLine = true)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { loadWorkspaces() }, enabled = !loading) { Text("Muat Workspace") }
                    Button(onClick = { showWorkspaceForm = !showWorkspaceForm }, enabled = !loading) { Text("Workspace baru") }
                }
                if (showWorkspaceForm) {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Buat Workspace", style = MaterialTheme.typography.titleMedium)
                            OutlinedTextField(workspaceName, { workspaceName = it }, label = { Text("Nama") }, modifier = Modifier.fillMaxWidth().testTag("workspace_name"), singleLine = true)
                            OutlinedTextField(workspaceDescription, { workspaceDescription = it }, label = { Text("Deskripsi") }, modifier = Modifier.fillMaxWidth().testTag("workspace_description"))
                            Button(onClick = {
                                scope.launch {
                                    loading = true
                                    try {
                                        val payload = JSONObject().put("name", workspaceName.trim())
                                            .put("description", workspaceDescription.trim()).put("dna", JSONObject())
                                        val created = withContext(Dispatchers.IO) { client().execute("workspace.create", payload) }
                                        showWorkspaceForm = false
                                        workspaceName = ""; workspaceDescription = ""
                                        loadWorkspaces()
                                        status = "Workspace dibuat: ${created.optString("name")}"
                                    } catch (e: Exception) { status = "Gagal membuat Workspace: ${e.message}" }
                                    finally { loading = false }
                                }
                            }, enabled = workspaceName.trim().length >= 2 && !loading) { Text("Buat Workspace") }
                        }
                    }
                }
                workspaces.forEach { ws ->
                    Card(modifier = Modifier.fillMaxWidth().clickable { openWorkspace(ws) }) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(ws.name, style = MaterialTheme.typography.titleMedium)
                            Text("Buka Workspace", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                        }
                    }
                }
            } else {
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f)) {
                        Text(selectedWorkspace!!.name, style = MaterialTheme.typography.titleLarge)
                        Text("Workspace")
                    }
                    TextButton(onClick = { selectedWorkspace = null; selectedProject = null; loadWorkspaces() }) { Text("Semua") }
                }
                if (selectedProject == null) {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("DNA Workspace", style = MaterialTheme.typography.titleMedium)
                            Text("Menjadi arah dan standar kerja agent. Bisa diperbarui kapan saja.")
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
                                        withContext(Dispatchers.IO) {
                                            client().execute("workspace.update_dna", JSONObject().put("workspace_id", ws.id).put("dna", dnaObject()))
                                        }
                                        status = "DNA Workspace tersimpan."
                                    } catch (e: Exception) { status = "Gagal menyimpan DNA: ${e.message}" }
                                    finally { loading = false }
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
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedTextField(newProjectTitle, { newProjectTitle = it }, label = { Text("Nama Project") }, modifier = Modifier.fillMaxWidth().testTag("new_project_title"))
                                OutlinedTextField(newProjectBrief, { newProjectBrief = it }, label = { Text("Brief / ide konten") }, modifier = Modifier.fillMaxWidth().testTag("new_project_brief"), minLines = 3)
                                Button(onClick = {
                                    scope.launch {
                                        loading = true
                                        try {
                                            val ws = selectedWorkspace!!
                                            val data = withContext(Dispatchers.IO) {
                                                client().execute("project.create", JSONObject().put("workspace_id", ws.id)
                                                    .put("title", newProjectTitle.trim()).put("brief", newProjectBrief.trim()))
                                            }
                                            val item = NamedId(data.optString("id"), data.optString("title"))
                                            projects.add(0, item)
                                            newProjectTitle = ""; newProjectBrief = ""; showProjectForm = false
                                            status = "Project dibuat."
                                        } catch (e: Exception) { status = "Gagal membuat Project: ${e.message}" }
                                        finally { loading = false }
                                    }
                                }, enabled = newProjectTitle.isNotBlank() && !loading) { Text("Simpan Project") }
                            }
                        }
                    }
                    if (projects.isEmpty()) Text("Belum ada Project. Buat Project dari ide atau brief konten.")
                    projects.forEach { project ->
                        Card(modifier = Modifier.fillMaxWidth().clickable { openProject(project) }) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(project.name, style = MaterialTheme.typography.titleMedium)
                                Text("Draft · Buka detail", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                            }
                        }
                    }
                } else {
                    TextButton(onClick = { selectedProject = null }) { Text("← Kembali ke Project") }
                    Text("Detail Project", style = MaterialTheme.typography.titleLarge)
                    Button(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(Intent(this@ProductShellActivity, StudioActivity::class.java)
                            .putExtra("workspace_id", ws.id)
                            .putExtra("project_id", pr.id))
                    }, enabled = !loading) { Text("Lanjutkan alur produksi") }
                    TextButton(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(Intent(this@ProductShellActivity, ResearchActivity::class.java)
                            .putExtra("workspace_id", ws.id)
                            .putExtra("project_id", pr.id))
                    }) { Text("Research & References") }
                    TextButton(onClick = {
                        val ws = selectedWorkspace!!
                        val pr = selectedProject!!
                        startActivity(Intent(this@ProductShellActivity, LibraryActivity::class.java)
                            .putExtra("workspace_id", ws.id)
                            .putExtra("project_id", pr.id))
                    }) { Text("Gallery, Jobs & Media") }
                    OutlinedTextField(projectTitle, { projectTitle = it }, label = { Text("Judul") }, modifier = Modifier.fillMaxWidth().testTag("project_title"))
                    OutlinedTextField(projectBrief, { projectBrief = it }, label = { Text("Brief konten") }, modifier = Modifier.fillMaxWidth().testTag("project_brief"), minLines = 5)
                    Button(onClick = {
                        scope.launch {
                            loading = true
                            try {
                                val ws = selectedWorkspace!!
                                val pr = selectedProject!!
                                withContext(Dispatchers.IO) {
                                    client().execute("project.update", JSONObject().put("workspace_id", ws.id)
                                        .put("project_id", pr.id).put("title", projectTitle.trim()).put("brief", projectBrief))
                                }
                                status = "Project tersimpan."
                            } catch (e: Exception) { status = "Gagal menyimpan Project: ${e.message}" }
                            finally { loading = false }
                        }
                    }, enabled = projectTitle.isNotBlank() && !loading) { Text("Simpan perubahan") }
                }
            }
            Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
        }
    }
}
