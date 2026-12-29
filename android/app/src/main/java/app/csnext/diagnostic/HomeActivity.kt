package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.BorderStroke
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
import org.json.JSONObject
import org.json.JSONArray
import java.security.SecureRandom

internal val Ink = Color(0xFF202522)
internal val Muted = Color(0xFF69736D)
private val Paper = Color(0xFFF7F8F5)
internal val Accent = Color(0xFF315C4A)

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
    var showWorkspaceTools by remember { mutableStateOf(false) }
    var workspaceName by remember { mutableStateOf("") }
    var workspaceDescription by remember { mutableStateOf("") }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }
    var quickIdea by remember { mutableStateOf("") }
    var quickPrompt by remember { mutableStateOf("") }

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
        Column(Modifier.fillMaxSize().padding(horizontal = 18.dp, vertical = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text("CS-next", fontSize = 23.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                    Text("CONTENT STUDIO", fontSize = 9.sp, letterSpacing = 1.8.sp, color = Muted)
                }
                Surface(
                    shape = RoundedCornerShape(20.dp),
                    color = if (bridge.first == "running") Color(0xFFE7F0E9) else Color(0xFFF0F1EE),
                    border = BorderStroke(1.dp, if (bridge.first == "running") Color(0xFFD2E1D6) else Color(0xFFE3E5E1))
                ) {
                    Text(
                        if (bridge.first == "running") "MESIN SIAP" else "MENYIAPKAN",
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        fontSize = 9.sp, letterSpacing = 0.8.sp,
                        color = if (bridge.first == "running") Accent else Muted,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
            Text(
                when {
                    bridge.first == "running" && selected != null -> selected?.optString("name").orEmpty()
                    bridge.first == "running" -> "Apa yang ingin kamu buat?"
                    runtime.phase == RuntimeStatusStore.Phase.FAILED -> "Mesin kerja perlu diperbaiki"
                    else -> "Menyiapkan ruang kreatif"
                },
                fontSize = if (bridge.first == "running") 25.sp else 23.sp,
                fontWeight = FontWeight.SemiBold, color = Ink
            )
            if (bridge.first == "running") {
                Text(
                    "Mulai dari ide, lalu kembangkan bersama agent menjadi konten siap ditinjau.",
                    color = Muted, fontSize = 13.sp, lineHeight = 19.sp
                )
            }

            if (bridge.first != "running") {
                Spacer(Modifier.height(8.dp))
                Column(
                    Modifier.fillMaxWidth().weight(1f),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.Start
                ) {
                    Text(
                        when (runtime.phase) {
                            RuntimeStatusStore.Phase.FAILED -> runtime.error.ifBlank { "Persiapan mesin kerja belum berhasil." }
                            RuntimeStatusStore.Phase.READY -> "Lingkungan lokal siap. Menghubungkan layanan data."
                            else -> runtime.message.ifBlank { bridge.second.ifBlank { "CS sedang menyiapkan mesin kerja lokal." } }
                        },
                        color = Muted, fontSize = 14.sp, lineHeight = 21.sp
                    )
                    Spacer(Modifier.height(18.dp))
                    if (runtime.phase == RuntimeStatusStore.Phase.FAILED) {
                        Button(
                            onClick = onStartRuntime,
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent),
                            shape = RoundedCornerShape(10.dp)
                        ) { Text("Coba lagi") }
                    } else if (runtime.phase == RuntimeStatusStore.Phase.READY) {
                        Button(
                            onClick = onStartBridge,
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent),
                            shape = RoundedCornerShape(10.dp)
                        ) { Text("Hubungkan layanan") }
                    } else {
                        LinearProgressIndicator(
                            Modifier.fillMaxWidth(),
                            color = Accent,
                            trackColor = Color(0xFFE6EAE6)
                        )
                        Spacer(Modifier.height(10.dp))
                        Text("Persiapan berjalan otomatis. Halaman ini akan terbuka saat siap.", color = Muted, fontSize = 11.sp)
                    }
                }
            } else {
                if (selectedProject == null) {
                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Mulai dari ide", color = Ink, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                        OutlinedTextField(
                            value = quickIdea,
                            onValueChange = { quickIdea = it },
                            modifier = Modifier.fillMaxWidth(),
                            placeholder = { Text("Ceritakan konten yang ingin dibuat. Tidak perlu mengisi brief atau DNA satu per satu.") },
                            minLines = 3,
                            maxLines = 6
                        )
                        Button(
                            onClick = {
                                val brief = quickIdea.trim()
                                perform {
                                    val workspace = selected ?: workspaces.firstOrNull() ?: withContext(Dispatchers.IO) {
                                        client().execute("workspace.create", JSONObject()
                                            .put("name", "Studio Utama")
                                            .put("description", "Workspace utama untuk mengembangkan berbagai jenis konten.")
                                            .put("dna", JSONObject()))
                                    }
                                    val workspaceId = workspace.optString("id")
                                    require(workspaceId.isNotBlank()) { "Workspace tidak berhasil disiapkan." }
                                    val title = brief.replace(Regex("\\s+"), " ").take(72).ifBlank { "Konten baru" }
                                    val project = withContext(Dispatchers.IO) {
                                        client().execute("project.create", JSONObject()
                                            .put("workspace_id", workspaceId)
                                            .put("title", title)
                                            .put("brief", brief))
                                    }
                                    require(project.optString("id").isNotBlank()) { "Ruang konten tidak berhasil dibuat." }
                                    loadWorkspaces()
                                    loadProjects(workspaceId)
                                    selected = workspace
                                    selectedProject = project
                                    quickPrompt = """Bantu saya mulai dan mengembangkan konten ini sampai siap ditinjau. Instruksi dan brief asli pengguna berikut adalah sumber utama: 

$brief

Jangan meminta pengguna mengisi formulir panjang. Mulai dengan cs.get_context untuk membaca konteks Project. Gunakan informasi yang sudah tersedia di brief, Workspace DNA, referensi, riset, dan aset. Simpulkan detail yang wajar sebagai asumsi sementara dan tandai asumsi tersebut. Jika DNA Workspace kosong, susun usulan DNA ringkas dari brief dan gunakan sementara; minta persetujuan sebelum menyimpannya dengan cs.patch_workspace_dna. Ajukan hanya satu pertanyaan jika benar-benar menghambat keputusan penting; jika tidak, lanjutkan. Untuk riset, gunakan cs.search_public_sources (Wikipedia, Crossref, OpenAlex), simpan hanya sumber nyata melalui cs.create_reference, buat klaim melalui cs.create_research_claim, ambil teks sumber dengan cs.capture_research_source, dan lampirkan kutipan persis melalui cs.add_research_evidence. Klaim tetap belum terverifikasi sampai ditinjau manusia. Setelah riset cukup, siapkan dan simpan treatment dengan cs.prepare_creative_treatment dan cs.save_creative_treatment; simpan naskah serta scene plan melalui cs.save_creative_artifact bila format konten membutuhkannya. Mulai dengan memahami tujuan, format, audiens, dan batasan; bedakan fakta, interpretasi, asumsi, dan ide; kemudian tawarkan arah konsep yang berbeda beserta alasan dan rekomendasi. Jangan mengarang sumber, fakta, akses akun, atau hasil produksi. Simpan hasil ke Project melalui operasi CS yang tersedia dan minta persetujuan untuk keputusan kreatif/publikasi yang berdampak. Pengguna tetap memegang persetujuan akhir."""
                                    quickIdea = ""
                                }
                            },
                            enabled = !busy && quickIdea.isNotBlank(),
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent)
                        ) { Text(if (busy) "Menyiapkan ruang konten…" else "Mulai dengan Agent") }
                        Text("Workspace dan Project disiapkan otomatis. Detail yang belum diketahui akan ditangani Agent secara bertahap.", color = Muted, fontSize = 11.sp)
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(when { selectedProject != null -> "RUANG PROJECT"; selected == null -> "WORKSPACE"; else -> "PROJECT" }, fontSize = 10.sp, letterSpacing = 1.5.sp, color = Muted, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    if (selectedProject != null) TextButton(onClick = { selectedProject = null }) { Text("Daftar Project") }
                    else if (selected != null) TextButton(onClick = { selected = null; projects = emptyList(); showWorkspaceTools = false }) { Text("Semua Workspace") }
                    if (selectedProject == null) Button(onClick = {
                        if (selected == null) { workspaceName = ""; workspaceDescription = ""; showWorkspace = true }
                        else { projectTitle = ""; projectBrief = ""; showProject = true }
                    }, enabled = !busy && !showWorkspaceTools, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(if (selected == null) "Workspace baru" else "Project baru") }
                }
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Accent)
                if (error.isNotBlank()) Text(error, color = Color(0xFF9B3838), fontSize = 12.sp)
                if (selectedProject != null) {
                    ProjectWorkspaceScreen(
                        workspaceId = selected?.optString("id").orEmpty(),
                        projectId = selectedProject?.optString("id").orEmpty(),
                        initialPrompt = quickPrompt,
                        onInitialPromptConsumed = { quickPrompt = "" },
                        modifier = Modifier.weight(1f)
                    )
                } else if (selected == null) {
                    if (workspaces.isEmpty()) Text("Belum ada Workspace. Buat ruang kerja untuk menyimpan DNA, referensi, pengetahuan, akun, dan hasil konten.", color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
                    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(workspaces, key = { it.optString("id") }) { ws ->
                            Surface(
                                modifier = Modifier.fillMaxWidth().clickable { selected = ws },
                                shape = RoundedCornerShape(10.dp),
                                color = Color.White,
                                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
                            ) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                    Text(ws.optString("name"), fontWeight = FontWeight.SemiBold, color = Ink)
                                    Text(ws.optString("description").ifBlank { "DNA dan arahan kreatif belum diisi." }, fontSize = 12.sp, color = Muted, maxLines = 2)
                                    Text("Buka Workspace", fontSize = 12.sp, color = Accent, fontWeight = FontWeight.Medium)
                                }
                            }
                        }
                    }
                } else if (showWorkspaceTools) {
                    WorkspaceToolsScreen(
                        workspaceId = selected?.optString("id").orEmpty(),
                        onBack = { showWorkspaceTools = false },
                        modifier = Modifier.weight(1f)
                    )
                } else {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("WORKSPACE", fontSize = 10.sp, letterSpacing = 1.3.sp, color = Muted, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                        TextButton(onClick = { showDna = true }) { Text("Atur DNA") }
                        TextButton(onClick = { showWorkspaceTools = true }) { Text("Kelola") }
                    }
                    Text(selected?.optString("description").orEmpty().ifBlank { "Atur identitas Workspace, lalu kelola referensi, pengetahuan, akun, dan provider AI." }, color = Muted, fontSize = 13.sp)
                    if (projects.isEmpty()) Text("Belum ada Project. Buat Project untuk memulai pekerjaan konten.", color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
                    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(projects, key = { it.optString("id") }) { project ->
                            Surface(
                                modifier = Modifier.fillMaxWidth().clickable { selectedProject = project },
                                shape = RoundedCornerShape(10.dp),
                                color = Color.White,
                                border = BorderStroke(1.dp, Color(0xFFE5E9E5))
                            ) {
                                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                    Text(project.optString("title"), fontWeight = FontWeight.SemiBold, color = Ink)
                                    Text(project.optString("brief").ifBlank { "Brief belum diisi." }, color = Muted, fontSize = 12.sp, maxLines = 3)
                                    Text("Status: " + project.optString("status", "draft"), color = Muted, fontSize = 11.sp)
                                    Text("Buka Project", color = Accent, fontSize = 12.sp, fontWeight = FontWeight.Medium)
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
    }, canConfirm = workspaceName.isNotBlank()) {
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
    }, canConfirm = projectTitle.isNotBlank()) {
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
    }, canConfirm = researchClaim.isNotBlank()) {
        OutlinedTextField(researchClaim, { researchClaim = it }, label = { Text("Klaim atau pertanyaan yang perlu diverifikasi") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
        Text("Klaim baru disimpan sebagai belum terverifikasi. Tambahkan sumber dan bukti sebelum menyatakan fakta didukung.", color = Muted, fontSize = 11.sp)
    }

    if (showConcept && selected != null && selectedProject != null) SimpleDialog("Kembangkan konsep", "Simpan konsep", { showConcept = false }, {
        val w = selected!!.optString("id")
        val p = selectedProject!!.optString("id")
        perform {
            withContext(Dispatchers.IO) {
                client().execute("planning.save", JSONObject().put("workspace_id", w).put("project_id", p)
                    .put("concept", JSONObject().put("angle", conceptAngle.trim()).put("hook", conceptHook.trim())))
            }
        }
        showConcept = false
    }, canConfirm = conceptAngle.isNotBlank()) {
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
    }, canConfirm = contentTitle.isNotBlank()) {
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
private fun SimpleDialog(
    title: String,
    action: String,
    dismiss: () -> Unit,
    confirm: () -> Unit,
    canConfirm: Boolean = true,
    fields: @Composable () -> Unit
) {
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title, fontWeight = FontWeight.SemiBold, color = Ink) },
        text = { Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(9.dp)) { fields() } },
        confirmButton = { Button(onClick = confirm, enabled = canConfirm, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(action) } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Batal") } },
        containerColor = Color.White
    )
}

private fun JSONArray?.asObjects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
