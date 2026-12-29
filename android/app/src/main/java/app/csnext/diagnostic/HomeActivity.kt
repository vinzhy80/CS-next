package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.security.SecureRandom

private enum class RootTab(val label: String, val glyph: String) {
    HOME("Beranda", "⌂"),
    STUDIO("Studio", "▶"),
    LIBRARY("Pustaka", "▤"),
    SYSTEM("Sistem", "◉"),
}

class HomeActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(11, 11, 12)
        window.navigationBarColor = android.graphics.Color.rgb(11, 11, 12)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = 0
        ensureBridgeToken(this)
        setContent {
            CsTheme {
                CsNextRoot(
                    onStartRuntime = { RuntimeProvisioningService.requestStart(this) },
                    onStartBridge = { startBridge() },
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
private fun CsNextRoot(onStartRuntime: () -> Unit, onStartBridge: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var runtime by remember { mutableStateOf(RuntimeStatusStore.read(context)) }
    var bridge by remember { mutableStateOf(RuntimeStatusStore.readBridge(context)) }
    var tab by remember { mutableStateOf(RootTab.HOME) }
    var workspaces by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedWorkspace by remember { mutableStateOf<JSONObject?>(null) }
    var projects by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedProject by remember { mutableStateOf<JSONObject?>(null) }
    var quickIdea by remember { mutableStateOf("") }
    var quickPrompt by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var showWorkspaceDialog by remember { mutableStateOf(false) }
    var showProjectDialog by remember { mutableStateOf(false) }
    var workspaceName by remember { mutableStateOf("") }
    var workspaceDescription by remember { mutableStateOf("") }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }

    fun client(): CsBridgeClient {
        val prefs = context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE)
        return CsBridgeClient(
            "http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}",
            prefs.getString("bridge_token", "").orEmpty(),
        )
    }

    suspend fun loadWorkspaces(selectId: String = selectedWorkspace?.optString("id").orEmpty()) {
        val data = withContext(Dispatchers.IO) { client().execute("workspace.list", JSONObject()) }
        val rows = data.optJSONArray("workspaces").objects()
        workspaces = rows
        selectedWorkspace = rows.firstOrNull { it.optString("id") == selectId } ?: rows.firstOrNull()
        error = ""
    }

    suspend fun loadProjects() {
        val workspaceId = selectedWorkspace?.optString("id").orEmpty()
        if (workspaceId.isBlank()) {
            projects = emptyList()
            return
        }
        val data = withContext(Dispatchers.IO) {
            client().execute("project.list", JSONObject().put("workspace_id", workspaceId))
        }
        projects = data.optJSONArray("projects").objects()
    }

    fun perform(block: suspend () -> Unit) {
        scope.launch {
            busy = true
            error = ""
            try { block() } catch (e: Exception) { error = e.message ?: "Operasi gagal" } finally { busy = false }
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
                try { loadWorkspaces(); return@LaunchedEffect } catch (e: Exception) {
                    error = e.message ?: "Bridge belum merespons"
                    delay(1200)
                }
            }
        }
    }
    LaunchedEffect(selectedWorkspace?.optString("id"), bridge.first) {
        if (selectedWorkspace?.optString("id").orEmpty().isNotBlank() && bridge.first == "running") {
            try { loadProjects() } catch (e: Exception) { error = e.message ?: "Project tidak dapat dimuat" }
        } else projects = emptyList()
    }

    fun startFromIdea() {
        val brief = quickIdea.trim()
        perform {
            val workspace = selectedWorkspace ?: workspaces.firstOrNull() ?: withContext(Dispatchers.IO) {
                client().execute(
                    "workspace.create",
                    JSONObject()
                        .put("name", "Studio Utama")
                        .put("description", "Workspace utama untuk mengembangkan berbagai jenis konten.")
                        .put("dna", JSONObject())
                )
            }
            val workspaceId = workspace.optString("id")
            require(workspaceId.isNotBlank()) { "Workspace tidak berhasil disiapkan." }
            val title = brief.replace(Regex("\\s+"), " ").take(72).ifBlank { "Konten baru" }
            val project = withContext(Dispatchers.IO) {
                client().execute(
                    "project.create",
                    JSONObject().put("workspace_id", workspaceId).put("title", title).put("brief", brief)
                )
            }
            require(project.optString("id").isNotBlank()) { "Ruang konten tidak berhasil dibuat." }
            quickPrompt = starterPrompt(brief)
            loadWorkspaces(workspaceId)
            loadProjects()
            selectedProject = project
            quickIdea = ""
        }
    }

    if (selectedProject != null) {
        CsBackground {
            Surface(Modifier.fillMaxSize(), color = Color.Transparent) {
                ProjectWorkspaceScreen(
                    workspaceId = selectedWorkspace?.optString("id").orEmpty(),
                    projectId = selectedProject?.optString("id").orEmpty(),
                    projectTitle = selectedProject?.optString("title").orEmpty().ifBlank { "Project" },
                    initialPrompt = quickPrompt,
                    onInitialPromptConsumed = { quickPrompt = "" },
                    onExit = { selectedProject = null; quickPrompt = ""; tab = RootTab.HOME },
                )
            }
        }
        return
    }

    val bridgeRunning = bridge.first == "running"

    CsBackground {
        Column(Modifier.fillMaxSize()) {
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (tab) {
                    RootTab.HOME -> HomeTabContent(
                        bridgeRunning = bridgeRunning,
                        runtime = runtime,
                        bridge = bridge,
                        workspaces = workspaces,
                        selectedWorkspace = selectedWorkspace,
                        projects = projects,
                        quickIdea = quickIdea,
                        onQuickIdeaChange = { quickIdea = it },
                        busy = busy,
                        error = error,
                        onStartIdea = { startFromIdea() },
                        onSelectWorkspace = { ws -> selectedWorkspace = ws; scope.launch { try { loadProjects() } catch (_: Exception) {} } },
                        onNewWorkspace = { workspaceName = ""; workspaceDescription = ""; showWorkspaceDialog = true },
                        onOpenProject = { project -> selectedProject = project; quickPrompt = "" },
                        onOpenSystem = { tab = RootTab.SYSTEM },
                        onRetryRuntime = onStartRuntime,
                        onRetryBridge = onStartBridge,
                    )
                    RootTab.STUDIO -> StudioTabContent(
                        bridgeRunning = bridgeRunning,
                        workspaces = workspaces,
                        selectedWorkspace = selectedWorkspace,
                        projects = projects,
                        busy = busy,
                        error = error,
                        onSelectWorkspace = { ws -> selectedWorkspace = ws; scope.launch { try { loadProjects() } catch (_: Exception) {} } },
                        onNewWorkspace = { workspaceName = ""; workspaceDescription = ""; showWorkspaceDialog = true },
                        onNewProject = { projectTitle = ""; projectBrief = ""; showProjectDialog = true },
                        onOpenProject = { project -> selectedProject = project; quickPrompt = "" },
                        onRefresh = { perform { loadWorkspaces(); loadProjects() } },
                    )
                    RootTab.LIBRARY -> {
                        val workspaceId = selectedWorkspace?.optString("id").orEmpty()
                        if (workspaceId.isBlank()) {
                            Column(Modifier.fillMaxSize().padding(20.dp)) {
                                CsScreenHeader("Pustaka", "Pilih atau buat Workspace untuk mengelola DNA, pengetahuan, referensi, dan akun.")
                                Spacer(Modifier.height(16.dp))
                                CsGhostButton("Pilih Workspace", onClick = { tab = RootTab.HOME })
                            }
                        } else {
                            WorkspaceToolsScreen(workspaceId = workspaceId, onBack = null, modifier = Modifier.fillMaxSize())
                        }
                    }
                    RootTab.SYSTEM -> SystemTabContent(
                        runtime = runtime,
                        bridge = bridge,
                        bridgeRunning = bridgeRunning,
                        onCreateWorkspace = { workspaceName = ""; workspaceDescription = ""; showWorkspaceDialog = true },
                        onRetryRuntime = onStartRuntime,
                        onRetryBridge = onStartBridge,
                        onRefresh = { perform { loadWorkspaces(); loadProjects() } },
                        busy = busy,
                        context = context,
                    )
                }
            }
            CsBottomBar(current = tab, onSelect = { tab = it })
        }
    }

    if (showWorkspaceDialog) {
        CsDialog(
            title = "Workspace baru",
            action = "Buat Workspace",
            dismiss = { showWorkspaceDialog = false },
            confirm = {
                perform {
                    val created = withContext(Dispatchers.IO) {
                        client().execute(
                            "workspace.create",
                            JSONObject().put("name", workspaceName.trim())
                                .put("description", workspaceDescription.trim())
                                .put("dna", JSONObject())
                        )
                    }
                    loadWorkspaces(created.optString("id"))
                    loadProjects()
                }
                showWorkspaceDialog = false
            },
            canConfirm = workspaceName.isNotBlank(),
        ) {
            CsField(workspaceName, { workspaceName = it }, "Nama Workspace")
            CsField(workspaceDescription, { workspaceDescription = it }, "Deskripsi")
        }
    }

    if (showProjectDialog) {
        CsDialog(
            title = "Project baru",
            action = "Buat Project",
            dismiss = { showProjectDialog = false },
            confirm = {
                val id = selectedWorkspace?.optString("id").orEmpty()
                perform {
                    withContext(Dispatchers.IO) {
                        client().execute(
                            "project.create",
                            JSONObject().put("workspace_id", id)
                                .put("title", projectTitle.trim())
                                .put("brief", projectBrief.trim())
                        )
                    }
                    loadProjects()
                }
                showProjectDialog = false
            },
            canConfirm = projectTitle.isNotBlank() && selectedWorkspace != null,
        ) {
            CsField(projectTitle, { projectTitle = it }, "Nama Project")
            CsField(projectBrief, { projectBrief = it }, "Brief awal", minLines = 3)
        }
    }
}

@Composable
private fun CsBottomBar(current: RootTab, onSelect: (RootTab) -> Unit) {
    Surface(color = CsSurface, border = BorderStroke(1.dp, CsStrokeSoft)) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RootTab.entries.forEach { item ->
                val selected = item == current
                Column(
                    Modifier
                        .clip(RoundedCornerShape(16.dp))
                        .clickable { onSelect(item) }
                        .padding(horizontal = 16.dp, vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(
                        item.glyph,
                        fontSize = 17.sp,
                        color = if (selected) CsAccentInk else CsMuted,
                        modifier = Modifier
                            .clip(CircleShape)
                            .background(if (selected) CsAccent else Color.Transparent)
                            .padding(horizontal = 13.dp, vertical = 5.dp),
                    )
                    Text(
                        item.label,
                        fontSize = 10.sp,
                        color = if (selected) CsInk else CsMuted,
                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                    )
                }
            }
        }
    }
}

@Composable
private fun BrandRow(bridgeRunning: Boolean) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(34.dp).clip(RoundedCornerShape(10.dp)).background(CsAccent),
            contentAlignment = Alignment.Center,
        ) {
            Text("C", color = CsAccentInk, fontWeight = FontWeight.Black, fontSize = 19.sp)
        }
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text("cs-next", color = CsInk, fontSize = 19.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp)
            Text("CONTENT STUDIO", color = CsMuted, fontSize = 8.sp, letterSpacing = 2.sp)
        }
        CsBadge(
            if (bridgeRunning) "● Mesin siap" else "○ Menyiapkan",
            color = if (bridgeRunning) CsSuccess else CsMuted,
        )
    }
}

@Composable
private fun WorkspaceChips(
    workspaces: List<JSONObject>,
    selectedWorkspace: JSONObject?,
    onSelect: (JSONObject) -> Unit,
    onNew: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        workspaces.forEach { ws ->
            CsPill(
                ws.optString("name").ifBlank { "Workspace" },
                selected = ws.optString("id") == selectedWorkspace?.optString("id"),
                onClick = { onSelect(ws) },
            )
        }
        CsPill("+ Workspace", onClick = onNew)
    }
}

@Composable
private fun HomeTabContent(
    bridgeRunning: Boolean,
    runtime: RuntimeStatusStore.Snapshot,
    bridge: Pair<String, String>,
    workspaces: List<JSONObject>,
    selectedWorkspace: JSONObject?,
    projects: List<JSONObject>,
    quickIdea: String,
    onQuickIdeaChange: (String) -> Unit,
    busy: Boolean,
    error: String,
    onStartIdea: () -> Unit,
    onSelectWorkspace: (JSONObject) -> Unit,
    onNewWorkspace: () -> Unit,
    onOpenProject: (JSONObject) -> Unit,
    onOpenSystem: () -> Unit,
    onRetryRuntime: () -> Unit,
    onRetryBridge: () -> Unit,
) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        BrandRow(bridgeRunning)

        if (!bridgeRunning) {
            CsCard(containerColor = CsCard) {
                CsSectionLabel("Ruang kerja lokal")
                Text(
                    when (runtime.phase) {
                        RuntimeStatusStore.Phase.FAILED -> "Mesin kerja perlu diperbaiki."
                        RuntimeStatusStore.Phase.READY -> "Lingkungan lokal siap. Menghubungkan layanan data."
                        else -> "Menyiapkan ruang kreatif otomatis."
                    },
                    color = CsInk, fontSize = 18.sp, fontWeight = FontWeight.SemiBold,
                )
                val mapped = RuntimeSetupProgressMapper.fromMessage(runtime.message)
                Text(
                    when {
                        runtime.phase == RuntimeStatusStore.Phase.FAILED -> runtime.error.ifBlank { "Persiapan mesin kerja belum berhasil." }
                        runtime.phase == RuntimeStatusStore.Phase.READY -> "Menjalankan layanan data lokal."
                        mapped != null -> "${mapped.title} — ${mapped.detail}"
                        runtime.message.isNotBlank() -> runtime.message
                        bridge.second.isNotBlank() -> bridge.second
                        else -> "CS sedang menyiapkan mesin kerja lokal."
                    },
                    color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp,
                )
                if (runtime.phase == RuntimeStatusStore.Phase.RUNNING || runtime.phase == null) {
                    LinearProgressIndicator(
                        Modifier.fillMaxWidth(),
                        color = CsAccent,
                        trackColor = CsCardHigh,
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (runtime.phase == RuntimeStatusStore.Phase.FAILED) {
                        CsPrimaryButton("Coba lagi", onClick = onRetryRuntime)
                    } else if (runtime.phase == RuntimeStatusStore.Phase.READY) {
                        CsPrimaryButton("Hubungkan layanan", onClick = onRetryBridge)
                    }
                    CsGhostButton("Lihat detail", onClick = onOpenSystem)
                }
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Hari ini mau bikin apa?", color = CsInk, fontSize = 30.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.8).sp, lineHeight = 34.sp)
            Text(
                "Tulis satu ide. Agent mengembangkan riset, rencana, naskah, media, dan render bersama Workspace aktif.",
                color = CsMuted, fontSize = 13.sp, lineHeight = 19.sp,
            )
        }

        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(24.dp),
            color = CsCardHigh,
            border = BorderStroke(1.dp, CsStroke),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Box(
                        Modifier.size(30.dp).clip(CircleShape).background(CsCard),
                        contentAlignment = Alignment.Center,
                    ) { Text("+", color = CsAccent, fontSize = 18.sp, fontWeight = FontWeight.SemiBold) }
                    BasicTextField(
                        value = quickIdea,
                        onValueChange = onQuickIdeaChange,
                        modifier = Modifier.weight(1f).heightIn(min = 76.dp),
                        textStyle = TextStyle(color = CsInk, fontSize = 15.sp, lineHeight = 22.sp),
                        cursorBrush = SolidColor(CsAccent),
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                        decorationBox = { inner ->
                            Box {
                                if (quickIdea.isBlank()) {
                                    Text(
                                        "Ceritakan konten yang ingin dibuat, misalnya: video penjelasan 60 detik tentang cara memilih kopi lokal.",
                                        color = CsMuted, fontSize = 15.sp, lineHeight = 22.sp,
                                    )
                                }
                                inner()
                            }
                        },
                    )
                }
                Row(
                    Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    listOf(
                        "Video penjelasan" to "Buat video penjelasan singkat tentang ",
                        "Iklan produk" to "Buat iklan pendek untuk produk ",
                        "Artikel" to "Tulis artikel informatif tentang ",
                        "Cerita pendek" to "Buat cerita pendek untuk media sosial tentang ",
                    ).forEach { (label, template) ->
                        CsPill(label, onClick = { onQuickIdeaChange(template) })
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        if (selectedWorkspace != null) "Workspace: ${selectedWorkspace.optString("name")}" else "Workspace dibuat otomatis",
                        color = CsMuted, fontSize = 11.sp, modifier = Modifier.weight(1f),
                    )
                    Box(
                        Modifier
                            .size(44.dp)
                            .clip(CircleShape)
                            .background(if (bridgeRunning && quickIdea.isNotBlank() && !busy) CsAccent else CsStroke)
                            .clickable(enabled = bridgeRunning && quickIdea.isNotBlank() && !busy) { onStartIdea() },
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(if (busy) "…" else "→", color = if (bridgeRunning && quickIdea.isNotBlank() && !busy) CsAccentInk else CsMuted, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
        if (error.isNotBlank()) Text(error, color = CsDanger, fontSize = 12.sp)
        Text(
            "Project dibuat dari ide ini dan Agent langsung dibuka dengan instruksi awal. Detail yang belum diketahui ditanyakan bertahap.",
            color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
        )

        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            CsSectionLabel("Workspace")
            WorkspaceChips(workspaces, selectedWorkspace, onSelectWorkspace, onNewWorkspace)
        }

        if (projects.isEmpty() && bridgeRunning) {
            CsEmptyState(
                "Belum ada Project",
                "Mulai dari kotak ide di atas, atau buat Project manual dari tab Studio.",
            )
        } else if (projects.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                CsSectionLabel("Project terbaru")
                projects.take(8).forEach { project ->
                    CsCard(onClick = { onOpenProject(project) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(CsCardHigh),
                                contentAlignment = Alignment.Center,
                            ) { Text("▶", color = CsAccent, fontSize = 13.sp) }
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text(project.optString("title").ifBlank { "Tanpa judul" }, color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                                Text(
                                    project.optString("brief").ifBlank { "Brief belum diisi." },
                                    color = CsMuted, fontSize = 12.sp, maxLines = 2, lineHeight = 17.sp,
                                )
                            }
                            Text("›", color = CsMuted, fontSize = 22.sp)
                        }
                    }
                }
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun StudioTabContent(
    bridgeRunning: Boolean,
    workspaces: List<JSONObject>,
    selectedWorkspace: JSONObject?,
    projects: List<JSONObject>,
    busy: Boolean,
    error: String,
    onSelectWorkspace: (JSONObject) -> Unit,
    onNewWorkspace: () -> Unit,
    onNewProject: () -> Unit,
    onOpenProject: (JSONObject) -> Unit,
    onRefresh: () -> Unit,
) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        CsScreenHeader(
            title = "Studio",
            subtitle = "Semua Project dalam Workspace aktif.",
            trailing = {
                CsGhostButton("Segarkan", onClick = onRefresh, enabled = bridgeRunning && !busy)
            },
        )
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            CsSectionLabel("Workspace")
            WorkspaceChips(workspaces, selectedWorkspace, onSelectWorkspace, onNewWorkspace)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                selectedWorkspace?.optString("description").orEmpty().ifBlank { "Pilih Workspace untuk mulai bekerja." },
                color = CsMuted, fontSize = 12.sp, modifier = Modifier.weight(1f), lineHeight = 17.sp,
            )
            if (selectedWorkspace != null) {
                Spacer(Modifier.width(8.dp))
                CsPrimaryButton("+ Project", onClick = onNewProject, enabled = bridgeRunning && !busy)
            }
        }
        if (error.isNotBlank()) Text(error, color = CsDanger, fontSize = 12.sp)
        if (projects.isEmpty()) {
            CsEmptyState("Belum ada Project", "Buat Project baru, lalu kembangkan konten dengan Agent atau alur manual.")
        } else {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                projects.forEach { project ->
                    CsCard(onClick = { onOpenProject(project) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(project.optString("title").ifBlank { "Tanpa judul" }, color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                                Text(project.optString("brief").ifBlank { "Brief belum diisi." }, color = CsMuted, fontSize = 12.sp, maxLines = 3, lineHeight = 17.sp)
                                CsBadge(project.optString("status", "draft"), color = CsBlue)
                            }
                            Text("›", color = CsMuted, fontSize = 22.sp)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SystemTabContent(
    runtime: RuntimeStatusStore.Snapshot,
    bridge: Pair<String, String>,
    bridgeRunning: Boolean,
    onCreateWorkspace: () -> Unit,
    onRetryRuntime: () -> Unit,
    onRetryBridge: () -> Unit,
    onRefresh: () -> Unit,
    busy: Boolean,
    context: Context,
) {
    val checklist = remember(runtime.updatedMs, bridge) { RuntimeRecovery.checklist(context) }
    val mapped = RuntimeSetupProgressMapper.fromMessage(runtime.message)
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        CsScreenHeader(
            title = "Sistem",
            subtitle = "Mesin lokal dan layanan data CS-next.",
            trailing = { CsGhostButton("Segarkan", onClick = onRefresh, enabled = !busy) },
        )
        CsCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CsDot(if (bridgeRunning) CsSuccess else CsWarning, 10.dp)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(if (bridgeRunning) "Mesin siap" else "Mesin belum tersambung", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                    Text(
                        when (runtime.phase) {
                            RuntimeStatusStore.Phase.FAILED -> runtime.error.ifBlank { "Penyiapan gagal." }
                            RuntimeStatusStore.Phase.READY -> "Runtime lokal siap."
                            else -> mapped?.detail ?: runtime.message.ifBlank { bridge.second.ifBlank { "Menunggu penyiapan." } }
                        },
                        color = CsMuted, fontSize = 12.sp,
                    )
                }
            }
            if (mapped != null && !bridgeRunning) {
                LinearProgressIndicator(
                    progress = { mapped.step.toFloat() / RuntimeSetupProgressMapper.TOTAL_STEPS },
                    modifier = Modifier.fillMaxWidth(),
                    color = CsAccent,
                    trackColor = CsCardHigh,
                )
                Text("Tahap ${mapped.step}/${RuntimeSetupProgressMapper.TOTAL_STEPS} · ${mapped.title}", color = CsMuted, fontSize = 11.sp)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (runtime.phase == RuntimeStatusStore.Phase.FAILED) CsPrimaryButton("Coba lagi", onClick = onRetryRuntime)
                if (runtime.phase == RuntimeStatusStore.Phase.READY && !bridgeRunning) CsPrimaryButton("Hubungkan layanan", onClick = onRetryBridge)
                if (!bridgeRunning) CsGhostButton("Perbarui layanan", onClick = onRetryBridge)
            }
        }
        CsCard {
            CsSectionLabel("Komponen runtime")
            checklist.forEach { component ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CsDot(if (component.ready) CsSuccess else if (component.required) CsDanger else CsDim)
                    Spacer(Modifier.width(9.dp))
                    Text(component.name, color = CsInk, fontSize = 13.sp, modifier = Modifier.weight(1f))
                    Text(
                        if (component.ready) "Siap" else if (component.required) "Belum ada" else "Opsional",
                        color = if (component.ready) CsSuccess else CsMuted,
                        fontSize = 11.sp,
                    )
                }
            }
        }
        CsCard {
            CsSectionLabel("Layanan Bridge")
            Text(
                when (bridge.first) {
                    "running" -> "Berjalan di loopback 127.0.0.1."
                    "failed" -> bridge.second.ifBlank { "Layanan gagal dimulai." }
                    else -> bridge.second.ifBlank { "Belum berjalan." }
                },
                color = CsInk, fontSize = 13.sp, lineHeight = 19.sp,
            )
            val logTail = remember(bridge, runtime.updatedMs) { RuntimeRecovery.bridgeLogTail(context, 6) }
            if (logTail.isNotEmpty()) {
                Column(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(CsVoid).padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    logTail.forEach { line ->
                        Text(line, color = CsMuted, fontSize = 10.sp, lineHeight = 14.sp)
                    }
                }
            }
        }
        CsCard {
            CsSectionLabel("Akun dan layanan AI")
            Text(
                "Koneksi Agent diatur dari tab Agent di dalam Project. Pustaka menyimpan DNA, pengetahuan, referensi, akun sosial, dan catatan provider.",
                color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp,
            )
            CsGhostButton("Buat Workspace", onClick = onCreateWorkspace)
        }
        Spacer(Modifier.height(8.dp))
    }
}

private fun starterPrompt(brief: String): String = """Bantu saya mulai dan mengembangkan konten ini sampai siap ditinjau. Instruksi dan brief asli pengguna berikut adalah sumber utama:

$brief

Jangan meminta pengguna mengisi formulir panjang. Mulai dengan cs.get_context untuk membaca konteks Project. Gunakan informasi yang sudah tersedia di brief, Workspace DNA, referensi, riset, dan aset. Simpulkan detail yang wajar sebagai asumsi sementara dan tandai asumsi tersebut. Jika DNA Workspace kosong, susun usulan DNA ringkas dari brief dan gunakan sementara; minta persetujuan sebelum menyimpannya dengan cs.patch_workspace_dna. Ajukan hanya satu pertanyaan jika benar-benar menghambat keputusan penting; jika tidak, lanjutkan. Untuk riset, gunakan cs.search_public_sources (Wikipedia, Crossref, OpenAlex), simpan hanya sumber nyata melalui cs.create_reference, buat klaim melalui cs.create_research_claim, ambil teks sumber dengan cs.capture_research_source, dan lampirkan kutipan persis melalui cs.add_research_evidence. Klaim tetap belum terverifikasi sampai ditinjau manusia. Setelah riset cukup, siapkan dan simpan treatment dengan cs.prepare_creative_treatment dan cs.save_creative_treatment; simpan naskah serta scene plan melalui cs.save_creative_artifact bila format konten membutuhkannya. Mulai dengan memahami tujuan, format, audiens, dan batasan; bedakan fakta, interpretasi, asumsi, dan ide; kemudian tawarkan arah konsep yang berbeda beserta alasan dan rekomendasi. Jangan mengarang sumber, fakta, akses akun, atau hasil produksi. Simpan hasil ke Project melalui operasi CS yang tersedia dan minta persetujuan untuk keputusan kreatif/publikasi yang berdampak. Pengguna tetap memegang persetujuan akhir."""
