package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom

private val Ink = Color(0xFF202522)
private val Muted = Color(0xFF69736D)
private val Paper = Color(0xFFF7F8F5)
private val Accent = Color(0xFF315C4A)

class HomeActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(247, 248, 245)
        window.navigationBarColor = android.graphics.Color.rgb(247, 248, 245)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        ensureBridgeToken(this)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Accent, onPrimary = Color.White, background = Paper, surface = Color.White, onSurface = Ink, onBackground = Ink)) {
                ContentStudioHome(
                    onStartRuntime = { RuntimeProvisioningService.requestStart(this) },
                    onStartBridge = { startBridge() }
                )
            }
        }
        if (!RuntimeSetup.isRuntimeReady(this)) RuntimeProvisioningService.requestStart(this) else startBridge()
    }

    private fun startBridge() {
        ensureBridgeToken(this)
        androidx.core.content.ContextCompat.startForegroundService(
            this, Intent(this, CsBridgeService::class.java).setAction(CsBridgeService.ACTION_START)
        )
    }

    private fun ensureBridgeToken(context: Context) {
        val prefs = context.getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        if (prefs.getString("bridge_token", "").orEmpty().length >= 32) return
        val bytes = ByteArray(32)
        SecureRandom().nextBytes(bytes)
        prefs.edit().putString("bridge_token", bytes.joinToString("") { "%02x".format(it) })
            .putInt("bridge_port", 8765).apply()
    }
}

@Composable
private fun ContentStudioHome(onStartRuntime: () -> Unit, onStartBridge: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var runtime by remember { mutableStateOf(RuntimeStatusStore.read(context)) }
    var bridge by remember { mutableStateOf(RuntimeStatusStore.readBridge(context)) }
    var workspaces by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selected by remember { mutableStateOf<JSONObject?>(null) }
    var projects by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedProject by remember { mutableStateOf<JSONObject?>(null) }
    var researchItems by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var contentItems by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var showResearch by remember { mutableStateOf(false) }
    var showConcept by remember { mutableStateOf(false) }
    var showContent by remember { mutableStateOf(false) }
    var researchClaim by remember { mutableStateOf("") }
    var conceptAngle by remember { mutableStateOf("") }
    var conceptHook by remember { mutableStateOf("") }
    var contentTitle by remember { mutableStateOf("") }
    var contentBody by remember { mutableStateOf("") }
    var contentType by remember { mutableStateOf("article") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var showWorkspace by remember { mutableStateOf(false) }
    var showProject by remember { mutableStateOf(false) }
    var showDna by remember { mutableStateOf(false) }
    var workspaceName by remember { mutableStateOf("") }
    var workspaceDescription by remember { mutableStateOf("") }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }

    fun client(): CsBridgeClient {
        val prefs = context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE)
        return CsBridgeClient("http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}", prefs.getString("bridge_token", "").orEmpty())
    }
    suspend fun loadWorkspaces() {
        val data = withContext(Dispatchers.IO) { client().execute("workspace.list", JSONObject()) }
        val rows = data.optJSONArray("workspaces").asObjects()
        val selectedId = selected?.optString("id")
        workspaces = rows
        selected = rows.firstOrNull { it.optString("id") == selectedId }
        error = ""
    }
    suspend fun loadProjects(id: String) {
        val data = withContext(Dispatchers.IO) { client().execute("project.list", JSONObject().put("workspace_id", id)) }
        projects = data.optJSONArray("projects").asObjects()
        error = ""
    }
    suspend fun loadProjectData(workspaceId: String, projectId: String) {
        val input = JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
        val research = withContext(Dispatchers.IO) { client().execute("research.list", input) }
        val content = withContext(Dispatchers.IO) { client().execute("content.list", input) }
        researchItems = research.optJSONArray("research").asObjects()
        contentItems = content.optJSONArray("content").asObjects()
    }
    fun perform(block: suspend () -> Unit) {
        scope.launch {
            busy = true
            error = ""
            try { block() } catch (e: Exception) { error = e.message ?: "Operasi gagal" }
            finally { busy = false }
        }
    }

    LaunchedEffect(context) {
        while (true) {
            runtime = RuntimeStatusStore.read(context)
            val currentBridge = RuntimeStatusStore.readBridge(context)
            bridge = currentBridge
            if (RuntimeSetup.isRuntimeReady(context) && currentBridge.first != "running" && !CsBridgeService.isRunning) onStartBridge()
            delay(1500)
        }
    }
    LaunchedEffect(bridge.first) {
        if (bridge.first == "running") {
            repeat(6) {
                try {
                    loadWorkspaces()
                    return@LaunchedEffect
                } catch (e: Exception) {
                    error = e.message ?: "Bridge belum merespons"
                    delay(1200)
                }
            }
        }
    }
    LaunchedEffect(selected?.optString("id"), bridge.first) {
        val id = selected?.optString("id").orEmpty()
        if (id.isNotBlank() && bridge.first == "running") {
            try { loadProjects(id) } catch (e: Exception) { error = e.message ?: "Project tidak dapat dimuat" }
        } else if (id.isBlank()) projects = emptyList()
    }
    LaunchedEffect(selected?.optString("id"), selectedProject?.optString("id"), bridge.first) {
        val workspaceId = selected?.optString("id").orEmpty()
        val projectId = selectedProject?.optString("id").orEmpty()
        if (workspaceId.isNotBlank() && projectId.isNotBlank() && bridge.first == "running") {
            try { loadProjectData(workspaceId, projectId) }
            catch (e: Exception) { error = e.message ?: "Data Project tidak dapat dimuat" }
        } else {
            researchItems = emptyList()
            contentItems = emptyList()
        }
    }

    Surface(Modifier.fillMaxSize(), color = Paper) {
        Column(Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 22.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("CS-next", fontSize = 24.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                    Text("CONTENT STUDIO", fontSize = 10.sp, letterSpacing = 2.sp, color = Muted)
                }
                Text(if (bridge.first == "running") "LOKAL AKTIF" else "MENYIAPKAN", fontSize = 10.sp, letterSpacing = 1.sp, color = Accent, fontWeight = FontWeight.SemiBold)
            }
            Text(selected?.optString("name") ?: "Ruang kerja kreatif", fontSize = 26.sp, fontWeight = FontWeight.Medium, color = Ink)
            Text(if (bridge.first == "running") "Identitas kreatif, referensi, riset, dan pekerjaan konten dalam satu Workspace." else runtime.error.ifBlank { runtime.message.ifBlank { "Menyiapkan mesin kerja lokal…" } }, color = Muted, fontSize = 13.sp, lineHeight = 19.sp)

            if (bridge.first != "running") {
                Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(14.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("Mesin kerja lokal", fontWeight = FontWeight.SemiBold)
                        Text(bridge.second.ifBlank { "CS menjalankan engine pada lingkungan Debian pribadi." }, color = Muted, fontSize = 13.sp)
                        Button(onClick = onStartRuntime, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(if (runtime.phase == RuntimeStatusStore.Phase.FAILED) "Coba lagi" else "Siapkan lingkungan") }
                        if (runtime.phase == RuntimeStatusStore.Phase.READY) TextButton(onClick = onStartBridge) { Text("Nyalakan layanan data") }
                    }
                }
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(when { selectedProject != null -> "RUANG PROJECT"; selected == null -> "WORKSPACE"; else -> "PROJECT" }, fontSize = 10.sp, letterSpacing = 1.5.sp, color = Muted, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    if (selectedProject != null) TextButton(onClick = { selectedProject = null }) { Text("Daftar Project") }
                    else if (selected != null) TextButton(onClick = { selected = null; projects = emptyList() }) { Text("Semua Workspace") }
                    if (selectedProject == null) Button(onClick = {
                        if (selected == null) { workspaceName = ""; workspaceDescription = ""; showWorkspace = true }
                        else { projectTitle = ""; projectBrief = ""; showProject = true }
                    }, enabled = !busy, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(if (selected == null) "Workspace baru" else "Project baru") }
                }
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Accent)
                if (error.isNotBlank()) Text(error, color = Color(0xFF9B3838), fontSize = 12.sp)
                if (selectedProject != null) {
                    Text(selectedProject?.optString("brief").orEmpty().ifBlank { "Brief belum ditetapkan." }, color = Muted, fontSize = 13.sp, lineHeight = 20.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        OutlinedButton(onClick = { researchClaim = ""; showResearch = true }, modifier = Modifier.weight(1f)) { Text("Tambah riset") }
                        OutlinedButton(onClick = { conceptAngle = ""; conceptHook = ""; showConcept = true }, modifier = Modifier.weight(1f)) { Text("Kembangkan ide") }
                    }
                    Button(onClick = { contentTitle = ""; contentBody = ""; contentType = "article"; showContent = true }, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Buat draft konten") }
                    Text("RISET", fontSize = 10.sp, letterSpacing = 1.4.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                    if (researchItems.isEmpty()) Text("Belum ada klaim riset yang dicatat.", color = Muted, fontSize = 12.sp)
                    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(researchItems, key = { it.optString("id") }) { item ->
                            Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(item.optString("claim"), color = Ink, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                                    Text("Status bukti: " + item.optString("verdict", "unverified"), color = Muted, fontSize = 11.sp)
                                }
                            }
                        }
                        item { Text("DRAFT KONTEN", fontSize = 10.sp, letterSpacing = 1.4.sp, color = Muted, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 8.dp)) }
                        items(contentItems, key = { it.optString("id") }) { item ->
                            Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(item.optString("title"), color = Ink, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                                    Text(item.optString("content_type") + " · " + item.optString("status"), color = Muted, fontSize = 11.sp)
                                }
                            }
                        }
                    }
                } else if (selected == null) {
                    if (workspaces.isEmpty()) Text("Belum ada Workspace. Buat ruang kerja untuk menyimpan DNA, referensi, pengetahuan, akun, dan hasil konten.", color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
                    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(workspaces, key = { it.optString("id") }) { ws ->
                            Card(Modifier.fillMaxWidth().clickable { selected = ws }, colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(12.dp)) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(ws.optString("name"), fontWeight = FontWeight.SemiBold, color = Ink)
                                    Text(ws.optString("description").ifBlank { "Belum ada deskripsi" }, fontSize = 12.sp, color = Muted, maxLines = 2)
                                    Text("Buka ruang kerja →", fontSize = 12.sp, color = Accent)
                                }
                            }
                        }
                    }
                } else {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("DNA WORKSPACE", fontSize = 10.sp, letterSpacing = 1.3.sp, color = Muted, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                        TextButton(onClick = { showDna = true }) { Text("Atur DNA") }
                    }
                    Text(selected?.optString("description").orEmpty().ifBlank { "DNA dan pekerjaan kreatif Workspace ini." }, color = Muted, fontSize = 13.sp)
                    if (projects.isEmpty()) Text("Belum ada Project. Buat Project untuk menyimpan brief dan memulai alur konten.", color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
                    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(projects, key = { it.optString("id") }) { project ->
                            Card(Modifier.fillMaxWidth().clickable { selectedProject = project }, colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(12.dp)) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                    Text(project.optString("title"), fontWeight = FontWeight.SemiBold, color = Ink)
                                    Text(project.optString("brief").ifBlank { "Brief belum diisi" }, color = Muted, fontSize = 12.sp, maxLines = 3)
                                    Text("Tahap: " + project.optString("status", "draft"), color = Accent, fontSize = 11.sp)
                                    Text("Buka Project →", color = Accent, fontSize = 11.sp)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showWorkspace) SimpleDialog("Workspace baru", "Buat Workspace", { showWorkspace = false }, {
        perform {
            val created = withContext(Dispatchers.IO) { client().execute("workspace.create", JSONObject().put("name", workspaceName.trim()).put("description", workspaceDescription.trim()).put("dna", JSONObject())) }
            loadWorkspaces()
            selected = created
        }
        showWorkspace = false
    }) {
        OutlinedTextField(workspaceName, { workspaceName = it }, label = { Text("Nama Workspace") }, singleLine = true, keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences), modifier = Modifier.fillMaxWidth())
        OutlinedTextField(workspaceDescription, { workspaceDescription = it }, label = { Text("Deskripsi") }, modifier = Modifier.fillMaxWidth())
    }

    if (showProject) SimpleDialog("Project baru", "Buat Project", { showProject = false }, {
        val id = selected?.optString("id").orEmpty()
        perform {
            withContext(Dispatchers.IO) { client().execute("project.create", JSONObject().put("workspace_id", id).put("title", projectTitle.trim()).put("brief", projectBrief.trim())) }
            loadProjects(id)
        }
        showProject = false
    }) {
        OutlinedTextField(projectTitle, { projectTitle = it }, label = { Text("Nama Project") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(projectBrief, { projectBrief = it }, label = { Text("Brief awal") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
    }

    if (showResearch && selected != null && selectedProject != null) SimpleDialog("Catat klaim riset", "Simpan klaim", { showResearch = false }, {
        val w = selected!!.optString("id")
        val p = selectedProject!!.optString("id")
        perform {
            withContext(Dispatchers.IO) { client().execute("research.create", JSONObject().put("workspace_id", w).put("project_id", p).put("claim", researchClaim.trim()).put("verdict", "unverified")) }
            loadProjectData(w, p)
        }
        showResearch = false
    }) {
        OutlinedTextField(researchClaim, { researchClaim = it }, label = { Text("Klaim atau pertanyaan yang perlu diverifikasi") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
        Text("Klaim baru disimpan sebagai belum terverifikasi. Tambahkan sumber dan bukti sebelum menyatakan fakta didukung.", color = Muted, fontSize = 11.sp)
    }

    if (showConcept && selected != null && selectedProject != null) SimpleDialog("Kembangkan konsep", "Simpan konsep", { showConcept = false }, {
        val w = selected!!.optString("id")
        val p = selectedProject!!.optString("id")
        perform {
            withContext(Dispatchers.IO) {
                client().execute("planning.save", JSONObject().put("workspace_id", w).put("project_id", p)
                    .put("concept", JSONObject().put("angle", conceptAngle.trim()).put("hook", conceptHook.trim()))
                    .put("script", JSONArray()).put("scenes", JSONArray()))
            }
        }
        showConcept = false
    }) {
        OutlinedTextField(conceptAngle, { conceptAngle = it }, label = { Text("Sudut pandang / ide utama") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
        OutlinedTextField(conceptHook, { conceptHook = it }, label = { Text("Hook (opsional)") }, modifier = Modifier.fillMaxWidth())
    }

    if (showContent && selected != null && selectedProject != null) SimpleDialog("Draft konten", "Simpan draft", { showContent = false }, {
        val w = selected!!.optString("id")
        val p = selectedProject!!.optString("id")
        perform {
            withContext(Dispatchers.IO) {
                client().execute("content.create", JSONObject().put("workspace_id", w).put("project_id", p)
                    .put("title", contentTitle.trim()).put("content_type", contentType.trim())
                    .put("body", contentBody).put("language", "id").put("status", "draft"))
            }
            loadProjectData(w, p)
        }
        showContent = false
    }) {
        OutlinedTextField(contentTitle, { contentTitle = it }, label = { Text("Judul konten") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(contentType, { contentType = it }, label = { Text("Jenis (article, video, social_post, dll.)") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(contentBody, { contentBody = it }, label = { Text("Isi draft") }, modifier = Modifier.fillMaxWidth(), minLines = 4)
    }

    if (showDna && selected != null) {
        val original = selected!!.optJSONObject("dna") ?: JSONObject()
        var purpose by remember(selected?.optString("id")) { mutableStateOf(original.optString("purpose")) }
        var audience by remember(selected?.optString("id")) { mutableStateOf(original.optString("audience")) }
        var positioning by remember(selected?.optString("id")) { mutableStateOf(original.optString("positioning")) }
        var voice by remember(selected?.optString("id")) { mutableStateOf(original.optString("voice")) }
        var standards by remember(selected?.optString("id")) { mutableStateOf(original.optString("content_standards")) }
        var constraints by remember(selected?.optString("id")) { mutableStateOf(original.optString("constraints")) }
        SimpleDialog("DNA Workspace", "Simpan DNA", { showDna = false }, {
            val id = selected?.optString("id").orEmpty()
            val dna = JSONObject(original.toString()).put("purpose", purpose.trim()).put("audience", audience.trim())
                .put("positioning", positioning.trim()).put("voice", voice.trim())
                .put("content_standards", standards.trim()).put("constraints", constraints.trim())
            perform {
                val updated = withContext(Dispatchers.IO) { client().execute("workspace.update_dna", JSONObject().put("workspace_id", id).put("dna", dna)) }
                selected = updated
                loadWorkspaces()
            }
            showDna = false
        }) {
            OutlinedTextField(purpose, { purpose = it }, label = { Text("Tujuan") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(audience, { audience = it }, label = { Text("Audiens") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(positioning, { positioning = it }, label = { Text("Arah / positioning") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(voice, { voice = it }, label = { Text("Karakter dan gaya suara") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(standards, { standards = it }, label = { Text("Standar konten") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(constraints, { constraints = it }, label = { Text("Batasan dan larangan") }, modifier = Modifier.fillMaxWidth())
        }
    }
}

@Composable
private fun SimpleDialog(title: String, action: String, dismiss: () -> Unit, confirm: () -> Unit, fields: @Composable () -> Unit) {
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title, fontWeight = FontWeight.SemiBold, color = Ink) },
        text = { Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(9.dp)) { fields() } },
        confirmButton = { Button(onClick = confirm, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(action) } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Batal") } },
        containerColor = Color.White
    )
}

private fun JSONArray?.asObjects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
