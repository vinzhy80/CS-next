package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.URLEncoder

private suspend fun openWorkspaceAssetPreview(
    context: Context,
    client: CsBridgeClient,
    workspaceId: String,
    asset: JSONObject,
    thumbnail: Boolean,
) {
    val assetId = asset.optString("id")
    require(assetId.isNotBlank()) { "ID media tidak valid" }
    val variant = if (thumbnail) "thumbnail" else "original"
    val filename = if (thumbnail) "$assetId-thumbnail.jpg" else {
        val extension = asset.optString("file_name").substringAfterLast('.', "bin")
            .lowercase().take(12).filter { it.isLetterOrDigit() }.ifBlank { "bin" }
        "$assetId.$extension"
    }
    val directory = File(context.cacheDir, "media-preview").apply { mkdirs() }
    val target = File(directory, filename)
    val query = listOf(
        "workspace_id" to workspaceId,
        "asset_id" to assetId,
        "variant" to variant,
    ).joinToString("&") { (key, value) -> "$key=${URLEncoder.encode(value, "UTF-8")}" }
    withContext(Dispatchers.IO) {
        client.downloadToFile(
            "/v1/workspace-media/download?$query",
            target,
            if (thumbnail) 2L * 1024L * 1024L else 512L * 1024L * 1024L,
        )
    }
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", target)
    val mime = if (thumbnail) "image/jpeg" else asset.optString("mime_type").ifBlank { "*/*" }
    val intent = Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    try {
        context.startActivity(intent)
    } catch (_: android.content.ActivityNotFoundException) {
        throw IllegalStateException("Tidak ada aplikasi Android yang dapat membuka media bertipe $mime.")
    }
}

private enum class StudioTab(val label: String) {
    AGENT("Agent"), RESEARCH("Riset"), PLAN("Rencana"), MEDIA("Media"), EDIT("Editing"), REVIEW("Review"), DELIVER("Serahkan")
}

@Composable
fun ProjectWorkspaceScreen(
    workspaceId: String,
    projectId: String,
    initialPrompt: String = "",
    onInitialPromptConsumed: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val prefs = remember(context) { context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE) }
    val mediaImportPrefs = remember(context, workspaceId, projectId) {
        context.getSharedPreferences("csnext-media-import-$workspaceId-$projectId", Context.MODE_PRIVATE)
    }
    val client = remember(context) {
        CsBridgeClient("http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}", prefs.getString("bridge_token", "").orEmpty())
    }
    val scope = rememberCoroutineScope()
    var tab by remember(workspaceId, projectId) { mutableStateOf(if (initialPrompt.isNotBlank()) StudioTab.AGENT else StudioTab.RESEARCH) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var research by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var references by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var workspaceAssets by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var projectAssets by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var contents by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var plan by remember { mutableStateOf<JSONObject?>(null) }
    var planValidation by remember { mutableStateOf<JSONObject?>(null) }
    var conceptCandidates by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var showConceptImport by remember { mutableStateOf(false) }
    var conceptJsonDraft by remember { mutableStateOf("") }
    var editingConceptCandidateId by remember { mutableStateOf("") }
    var mediaFilter by remember { mutableStateOf("") }
    var mediaCollectionFilter by remember { mutableStateOf("") }
    var mediaTagAsset by remember { mutableStateOf<JSONObject?>(null) }
    var mediaTagsDraft by remember { mutableStateOf("") }
    var showMediaTags by remember { mutableStateOf(false) }
    var pendingMediaImportPath by remember { mutableStateOf("") }
    var pendingMediaImportTitle by remember { mutableStateOf("") }
    var pendingMediaImportType by remember { mutableStateOf("video") }
    var qcReport by remember { mutableStateOf<JSONObject?>(null) }
    var edits by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedEdit by remember { mutableStateOf<JSONObject?>(null) }
    var renderJobs by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var exportHistory by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var timelinePlayheadMs by remember { mutableLongStateOf(0L) }
    var timelineZoom by remember { mutableFloatStateOf(1f) }
    var timelineSnap by remember { mutableStateOf(true) }
    var revisions by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var workspaceAccounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var projectAccounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var deliveryContentId by remember { mutableStateOf("") }
    var deliveryPlatform by remember { mutableStateOf("") }
    var deliveryFormat by remember { mutableStateOf("") }
    var deliveryAccountId by remember { mutableStateOf("") }
    var handoffId by remember { mutableStateOf("") }
    var handoffResult by remember { mutableStateOf<JSONObject?>(null) }
    var deliveryNotice by remember { mutableStateOf("") }

    var showClaim by remember { mutableStateOf(false) }
    var claimText by remember { mutableStateOf("") }
    var searchText by remember { mutableStateOf("") }
    var researchProvider by remember { mutableStateOf("wikipedia") }
    var researchNotice by remember { mutableStateOf("") }
    var discoveryNextOffset by remember { mutableIntStateOf(0) }
    var discoveryHasMore by remember { mutableStateOf(false) }
    var discoveryActiveQuery by remember { mutableStateOf("") }
    var discoveryActiveProvider by remember { mutableStateOf("") }
    var selectedResearchId by remember { mutableStateOf("") }
    var evidenceReferenceId by remember { mutableStateOf("") }
    var evidenceQuote by remember { mutableStateOf("") }
    var reviewer by remember { mutableStateOf("Owner") }
    var reviewNotes by remember { mutableStateOf("") }
    var showEvidence by remember { mutableStateOf(false) }
    var showResearchReview by remember { mutableStateOf(false) }
    var showReferenceAnalysis by remember { mutableStateOf(false) }
    var analysisReferenceId by remember { mutableStateOf("") }
    var analysisText by remember { mutableStateOf("") }
    var referenceAnalysisPrompt by remember { mutableStateOf("") }
    var agentPrefill by remember(workspaceId, projectId) { mutableStateOf(initialPrompt) }

    var conceptAngle by remember { mutableStateOf("") }
    var conceptHook by remember { mutableStateOf("") }
    var conceptAudience by remember { mutableStateOf("") }
    var conceptPromise by remember { mutableStateOf("") }
    var conceptFormat by remember { mutableStateOf("") }
    var conceptDuration by remember { mutableStateOf("") }
    var conceptDifferentiator by remember { mutableStateOf("") }
    var conceptStructure by remember { mutableStateOf("") }
    var showConcept by remember { mutableStateOf(false) }
    var showScript by remember { mutableStateOf(false) }
    var scriptLabel by remember { mutableStateOf("") }
    var scriptText by remember { mutableStateOf("") }
    var scriptNotes by remember { mutableStateOf("") }
    var scriptEditIndex by remember { mutableStateOf(-1) }
    var showScene by remember { mutableStateOf(false) }
    var sceneTitle by remember { mutableStateOf("") }
    var sceneNarration by remember { mutableStateOf("") }
    var sceneVisual by remember { mutableStateOf("") }
    var sceneDuration by remember { mutableStateOf("5") }
    var sceneRequirement by remember { mutableStateOf("") }
    var sceneEditIndex by remember { mutableStateOf(-1) }

    var importType by remember { mutableStateOf("video") }
    var rightsAsset by remember { mutableStateOf<JSONObject?>(null) }
    var rightsDecision by remember { mutableStateOf("unknown") }
    var rightsLicense by remember { mutableStateOf("") }
    var rightsUrl by remember { mutableStateOf("") }
    var rightsSource by remember { mutableStateOf("") }
    var rightsAttribution by remember { mutableStateOf("") }
    var rightsEvidence by remember { mutableStateOf("") }
    var rightsCommercial by remember { mutableStateOf("unknown") }
    var rightsModification by remember { mutableStateOf("unknown") }

    var trimTarget by remember { mutableStateOf<JSONObject?>(null) }
    var trimTrackId by remember { mutableStateOf("") }
    var trimDuration by remember { mutableStateOf("") }
    var moveTarget by remember { mutableStateOf<JSONObject?>(null) }
    var moveTrackId by remember { mutableStateOf("") }
    var moveTargetTrackId by remember { mutableStateOf("") }
    var movePosition by remember { mutableStateOf("0") }
    var removeTarget by remember { mutableStateOf<JSONObject?>(null) }
    var removeTrackId by remember { mutableStateOf("") }

    fun input(extra: JSONObject = JSONObject()): JSONObject =
        JSONObject(extra.toString()).put("workspace_id", workspaceId).put("project_id", projectId)

    suspend fun execute(action: String, extra: JSONObject = JSONObject()): JSONObject =
        withContext(Dispatchers.IO) { client.execute(action, input(extra)) }

    suspend fun reload() {
        val loaded = withContext(Dispatchers.IO) {
            val r = client.execute("research.list", input())
            val refs = client.execute("reference.list", input())
            val wa = client.execute("workspace_media.list", JSONObject().put("workspace_id", workspaceId))
            val pa = client.execute("media.list", input())
            val co = client.execute("content.list", input())
            val ep = client.execute("editing.project.list", input())
            val q = client.execute("render.queue.list", input())
            val pl = try { client.execute("planning.get", input()) } catch (_: Exception) { JSONObject() }
            val accounts = client.execute("workspace_account.list", JSONObject().put("workspace_id", workspaceId))
            val linkedAccounts = client.execute("project.account.list", input())
            val candidates = client.execute("artifact.list", input().put("artifact_type", "concept"))
            val exports = client.execute("export.history.list", input())
            listOf(r, refs, wa, pa, co, ep, q, pl, accounts, linkedAccounts, candidates, exports)
        }
        research = loaded[0].optJSONArray("research").objects()
        references = loaded[1].optJSONArray("references").objects()
        workspaceAssets = loaded[2].optJSONArray("assets").objects()
        projectAssets = loaded[3].optJSONArray("assets").objects()
        contents = loaded[4].optJSONArray("content").objects()
        edits = loaded[5].optJSONArray("edit_projects").objects()
        renderJobs = loaded[6].optJSONArray("jobs").objects()
        plan = loaded[7].takeIf { it.has("revision") }
        workspaceAccounts = loaded[8].optJSONArray("accounts").objects()
        projectAccounts = loaded[9].optJSONArray("accounts").objects()
        conceptCandidates = loaded[10].optJSONArray("artifacts").objects()
        exportHistory = loaded[11].optJSONArray("exports").objects()
        selectedEdit = selectedEdit?.let { old -> edits.firstOrNull { it.optString("id") == old.optString("id") } }
        if (deliveryContentId.isBlank()) deliveryContentId = contents.firstOrNull { it.optString("status") == "approved" }?.optString("id").orEmpty()
    }

    fun perform(block: suspend () -> Unit) {
        scope.launch {
            loading = true
            error = ""
            try { block(); reload() } catch (e: Exception) { error = e.message ?: "Operasi gagal" }
            finally { loading = false }
        }
    }

    LaunchedEffect(workspaceId, projectId) {
        pendingMediaImportPath = mediaImportPrefs.getString("path", "").orEmpty()
        pendingMediaImportTitle = mediaImportPrefs.getString("title", "").orEmpty()
        pendingMediaImportType = mediaImportPrefs.getString("type", "video").orEmpty()
        if (pendingMediaImportPath.isNotBlank() && !File(pendingMediaImportPath).isFile) {
            mediaImportPrefs.edit().clear().apply()
            pendingMediaImportPath = ""
            pendingMediaImportTitle = ""
        }
        loading = true
        try { reload() } catch (e: Exception) { error = e.message ?: "Data Project gagal dimuat" }
        finally { loading = false }
    }

    LaunchedEffect(tab) {
        if (tab != StudioTab.AGENT) agentPrefill = ""
    }

    val exportPicker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri: Uri? ->
        if (uri != null && handoffId.isNotBlank()) {
            scope.launch {
                loading = true
                deliveryNotice = ""
                var staged: File? = null
                try {
                    val query = listOf(
                        "workspace_id" to workspaceId,
                        "project_id" to projectId,
                        "export_id" to handoffId,
                        "file" to "handoff.zip"
                    ).joinToString("&") { (key, value) -> "$key=${URLEncoder.encode(value, "UTF-8")}" }
                    staged = File.createTempFile("csnext-handoff-", ".zip", context.cacheDir)
                    withContext(Dispatchers.IO) {
                        client.downloadToFile("/v1/export/download?$query", staged!!, 2L * 1024L * 1024L * 1024L)
                        val destination = context.contentResolver.openOutputStream(uri, "w")
                        requireNotNull(destination) { "Lokasi penyimpanan tidak dapat dibuka" }
                        destination.use { output ->
                            staged!!.inputStream().use { input -> input.copyTo(output) }
                        }
                    }
                    deliveryNotice = "Paket ZIP berhasil disimpan ke lokasi yang dipilih."
                } catch (e: Exception) {
                    deliveryNotice = e.message ?: "Paket ZIP gagal disimpan."
                } finally {
                    staged?.delete()
                    loading = false
                }
            }
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) {
            scope.launch {
                loading = true
                error = ""
                var staged: File? = null
                var imported = false
                var mediaTitle = ""
                try {
                    val displayName = queryDisplayName(context, uri)
                    val rawExtension = displayName.substringAfterLast('.', "").lowercase()
                    val extension = if (Regex("^[a-z0-9]{1,12}$").matches(rawExtension)) ".$rawExtension" else ".bin"
                    staged = File.createTempFile("csnext-media-", extension, context.cacheDir)
                    withContext(Dispatchers.IO) {
                        context.contentResolver.openInputStream(uri).use { source ->
                            requireNotNull(source) { "File yang dipilih tidak dapat dibuka" }
                            FileOutputStream(staged!!).use { target ->
                                val buffer = ByteArray(64 * 1024)
                                var total = 0L
                                while (true) {
                                    val read = source.read(buffer)
                                    if (read < 0) break
                                    total += read
                                    require(total <= 512L * 1024L * 1024L) {
                                        "Ukuran file melebihi batas impor 512 MB. Pilih file yang lebih kecil."
                                    }
                                    target.write(buffer, 0, read)
                                }
                            }
                        }
                        require(staged!!.length() > 0L) { "File yang dipilih kosong" }
                        mediaTitle = displayName.substringBeforeLast('.', displayName).take(240).ifBlank { "Imported media" }
                        client.uploadWorkspaceMedia(workspaceId, mediaTitle, importType, staged!!)
                    }
                    imported = true
                    mediaImportPrefs.edit().clear().apply()
                    pendingMediaImportPath = ""
                    pendingMediaImportTitle = ""
                    reload()
                } catch (e: Exception) {
                    error = e.message ?: "Impor media gagal"
                    if (staged?.isFile == true) {
                        pendingMediaImportPath = staged!!.absolutePath
                        pendingMediaImportTitle = mediaTitle.ifBlank { staged!!.nameWithoutExtension }
                        pendingMediaImportType = importType
                        mediaImportPrefs.edit()
                            .putString("path", pendingMediaImportPath)
                            .putString("title", pendingMediaImportTitle)
                            .putString("type", pendingMediaImportType)
                            .apply()
                    }
                } finally {
                    if (imported) staged?.delete()
                    loading = false
                }
            }
        }
    }

    Column(modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("STUDIO PROJECT", fontSize = 10.sp, letterSpacing = 1.4.sp, fontWeight = FontWeight.SemiBold, color = Muted)
                Text(tab.label, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                Text(
                    when (tab) {
                        StudioTab.AGENT -> "Bekerja dengan konteks Workspace dan Project aktif."
                        StudioTab.RESEARCH -> "Telusuri sumber dan periksa bukti."
                        StudioTab.PLAN -> "Susun konsep, naskah, dan struktur konten."
                        StudioTab.MEDIA -> "Kelola aset dan status hak penggunaannya."
                        StudioTab.EDIT -> "Atur timeline dan proses render."
                        StudioTab.REVIEW -> "Periksa hasil dan berikan persetujuan."
                        StudioTab.DELIVER -> "Siapkan paket final untuk serah-terima manual."
                    },
                    fontSize = 12.sp, color = Muted
                )
            }
            if (loading) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp, color = Accent)
            else TextButton(onClick = { perform { reload() } }) { Text("Segarkan") }
        }
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            StudioTab.entries.forEach { item ->
                FilterChip(
                    selected = tab == item,
                    onClick = { tab = item },
                    label = { Text(item.label, maxLines = 1) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = Color(0xFFE5EEE8),
                        selectedLabelColor = Accent
                    ),
                    border = FilterChipDefaults.filterChipBorder(
                        enabled = true,
                        selected = tab == item,
                        borderColor = Color(0xFFDDE4DE),
                        selectedBorderColor = Color(0xFFB8CDBF)
                    )
                )
            }
        }
        if (error.isNotBlank()) Text(error, color = Color(0xFF9B3838), fontSize = 12.sp)
        Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            when (tab) {
                StudioTab.AGENT -> {
                    AgentChatScreen(workspaceId = workspaceId, projectId = projectId, initialPrompt = agentPrefill, onInitialPromptConsumed = { agentPrefill = ""; onInitialPromptConsumed() }, modifier = Modifier.fillMaxWidth())
                }
                StudioTab.RESEARCH -> {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Klaim dan sumber", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                        Button(onClick = { claimText = ""; showClaim = true }, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Klaim baru") }
                    }
                    OutlinedTextField(searchText, { searchText = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Cari sumber publik") }, singleLine = true)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Indeks:", color = Muted, fontSize = 11.sp)
                        listOf("wikipedia", "crossref", "openalex").forEach { provider ->
                            TextButton(onClick = {
                                researchProvider = provider
                                discoveryNextOffset = 0
                                discoveryHasMore = false
                                discoveryActiveProvider = ""
                            }) { Text(if (researchProvider == provider) "[$provider]" else provider) }
                        }
                    }
                    if (researchNotice.isNotBlank()) Text(researchNotice, color = Muted, fontSize = 10.sp)
                    Text("Pilih klaim di bawah, lalu cari sumber. Hasil discovery belum menjadi bukti sampai sumber ditangkap dan kutipannya ditinjau.", color = Muted, fontSize = 12.sp)
                    research.forEach { item ->
                        val id = item.optString("id")
                        val selected = id == selectedResearchId
                        StudioCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(item.optString("claim"), Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                TextButton(onClick = { selectedResearchId = id }) { Text(if (selected) "Dipilih" else "Pilih") }
                            }
                            Text("Penilaian: ${item.optString("verdict", "unverified")} · Review: ${item.optJSONObject("human_review")?.optString("decision") ?: "belum"}", color = Muted, fontSize = 11.sp)
                            val candidates = item.optJSONArray("discovery_candidates").objects()
                            candidates.forEach { candidate ->
                                Column(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                                    Text(candidate.optString("title"), fontSize = 13.sp, fontWeight = FontWeight.Medium)
                                    Text(candidate.optString("canonical_url"), fontSize = 10.sp, color = Muted)
                                    Text(candidate.optString("snippet"), fontSize = 11.sp, color = Muted, maxLines = 3)
                                    if (candidate.optString("candidate_state") != "promoted") {
                                        TextButton(onClick = { perform { execute("research.discovery.promote", JSONObject().put("id", id).put("candidate_id", candidate.optString("id"))) } }) { Text("Simpan sebagai referensi") }
                                    } else Text("Sudah masuk referensi", color = Accent, fontSize = 11.sp)
                                }
                                HorizontalDivider()
                            }
                            val refIds = item.optJSONArray("reference_ids").strings()
                            if (refIds.isNotEmpty()) {
                                Text("REFERENSI TERKAIT", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                                refIds.forEach { refId ->
                                    val ref = references.firstOrNull { it.optString("id") == refId }
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Column(Modifier.weight(1f)) {
                                            Text(ref?.optString("title") ?: refId, fontSize = 12.sp)
                                            Text(ref?.optString("source_url").orEmpty(), fontSize = 10.sp, color = Muted, maxLines = 1)
                                        }
                                        TextButton(onClick = { perform { execute("research.capture_source", JSONObject().put("id", id).put("reference_id", refId)) } }) { Text("Tangkap") }
                                        TextButton(onClick = { selectedResearchId = id; evidenceReferenceId = refId; evidenceQuote = ""; showEvidence = true }) { Text("Kutip") }
                                        TextButton(onClick = { analysisReferenceId = refId; analysisText = ""; showReferenceAnalysis = true }) { Text("Analisis kreator") }
                                    }
                                }
                            }
                            val evidence = item.optJSONArray("evidence").objects()
                            if (evidence.isNotEmpty()) {
                                Text("${evidence.size} kutipan bukti tersimpan", color = Muted, fontSize = 11.sp)
                                TextButton(onClick = { selectedResearchId = id; showResearchReview = true }) { Text("Tinjau bukti") }
                            }
                        }
                    }
                    val chosen = research.firstOrNull { it.optString("id") == selectedResearchId }
                    if (chosen != null) {
                        Button(onClick = { perform {
                            val query = searchText.trim()
                            val result = execute("research.discovery.search", JSONObject()
                                .put("id", selectedResearchId).put("query", query)
                                .put("provider", researchProvider).put("limit", 8).put("offset", 0))
                            discoveryActiveQuery = query
                            discoveryActiveProvider = researchProvider
                            discoveryNextOffset = result.optInt("next_offset", 0)
                            discoveryHasMore = result.optBoolean("has_more", false)
                            researchNotice = result.optString("notice")
                            reload()
                        } }, enabled = searchText.isNotBlank(), modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Cari sumber untuk klaim terpilih") }
                        if (discoveryHasMore && discoveryActiveQuery == searchText.trim() && discoveryActiveProvider == researchProvider) {
                            OutlinedButton(onClick = { perform {
                                val result = execute("research.discovery.search", JSONObject()
                                    .put("id", selectedResearchId).put("query", discoveryActiveQuery)
                                    .put("provider", discoveryActiveProvider).put("limit", 8)
                                    .put("offset", discoveryNextOffset))
                                discoveryNextOffset = result.optInt("next_offset", 0)
                                discoveryHasMore = result.optBoolean("has_more", false)
                                researchNotice = result.optString("notice")
                                reload()
                            } }, modifier = Modifier.fillMaxWidth()) { Text("Lanjutkan hasil berikutnya") }
                        }
                    }
                }
                StudioTab.PLAN -> {
                    Text("Pengembangan konsep dan naskah", fontWeight = FontWeight.SemiBold)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Pemeriksaan struktur", Modifier.weight(1f), fontWeight = FontWeight.Medium)
                        OutlinedButton(onClick = { perform {
                            planValidation = execute("planning.validate")
                        } }, enabled = plan != null && !loading) { Text("Validasi rencana") }
                    }
                    planValidation?.let { report ->
                        val summary = report.optJSONObject("summary")
                        StudioCard {
                            Text("Status: ${report.optString("status")} · ${summary?.optInt("errors") ?: 0} error · ${summary?.optInt("warnings") ?: 0} peringatan", fontWeight = FontWeight.Medium)
                            Text(report.optString("notice"), color = Muted, fontSize = 10.sp)
                            report.optJSONObject("concept_review")?.let { concept ->
                                Text(
                                    "Kelengkapan konsep: ${concept.optInt("coverage_percent")}% (${concept.optInt("covered_fields")}/${concept.optInt("total_fields")} elemen)",
                                    color = Muted, fontSize = 11.sp
                                )
                                val missing = concept.optJSONArray("missing_fields").strings()
                                if (missing.isNotEmpty()) {
                                    Text("Belum dirumuskan: ${missing.joinToString(", ")}", color = Muted, fontSize = 10.sp)
                                }
                            }
                            report.optJSONArray("findings").objects().forEach { finding ->
                                Text("${finding.optString("severity").uppercase()} · ${finding.optString("message")}", color = if (finding.optString("severity") == "error") Color(0xFF9B3838) else Muted, fontSize = 11.sp)
                            }
                            report.optJSONObject("research")?.let { researchQc ->
                                Text("RISET · ${researchQc.optInt("verified_with_current_review")} review terkini · ${researchQc.optInt("needs_review")} perlu review · ${researchQc.optInt("without_evidence")} tanpa bukti", color = Muted, fontSize = 10.sp)
                            }
                            report.optJSONObject("media_rights")?.let { mediaQc ->
                                Text("MEDIA · ${mediaQc.optInt("referenced_assets")} aset · ${mediaQc.optInt("restricted")} dibatasi · ${mediaQc.optInt("unknown_or_unresolved")} belum jelas", color = Muted, fontSize = 10.sp)
                            }
                            report.optJSONObject("captions")?.let { captionQc ->
                                Text("CAPTION · ${captionQc.optInt("cue_count")} cue · ${captionQc.optJSONArray("findings")?.length() ?: 0} temuan waktu/teks", color = Muted, fontSize = 10.sp)
                            }
                            report.optJSONObject("render")?.let { renderQc ->
                                val audioQc = renderQc.optJSONObject("qc") ?: JSONObject()
                                Text(
                                    "RENDER · ${if (renderQc.optBoolean("verified")) "integritas lulus" else if (renderQc.optBoolean("available")) "verifikasi gagal" else "belum dirender"} · clipping: ${if (audioQc.optBoolean("audio_clipping")) "terdeteksi" else "tidak terdeteksi / belum tersedia"}",
                                    color = Muted, fontSize = 10.sp
                                )
                            }
                            report.optJSONObject("workspace_dna")?.let { dnaQc ->
                                Text("DNA · ${dnaQc.optInt("rule_count")} aturan · pemeriksaan manual wajib", color = Muted, fontSize = 10.sp)
                            }
                            report.optJSONArray("manual_checks_required").strings().forEach { check ->
                                Text("TINJAU MANUAL · ${check.replace('_', ' ')}", color = Muted, fontSize = 10.sp)
                            }
                            Text("QC Report ID · ${report.optString("id")}", color = Muted, fontSize = 9.sp)
                        }
                    }
                    Text("Revisi disimpan melalui Planning engine dan riwayat revisinya tetap dipertahankan.", color = Muted, fontSize = 12.sp)
                    Button(onClick = { perform {
                        val referencePacket = JSONArray().apply {
                            references.take(20).forEach { ref ->
                                put(JSONObject()
                                    .put("reference_id", ref.optString("id"))
                                    .put("title", ref.optString("title"))
                                    .put("source_url", ref.optString("source_url"))
                                    .put("analysis_state", "unavailable"))
                            }
                        }
                        val instruction = "Kembangkan konsep konten secara adaptif berdasarkan brief dan DNA Workspace. Bandingkan tiga arah konsep yang benar-benar berbeda dari sisi angle, hook, janji untuk audiens, format, kekuatan bukti, orisinalitas, biaya/kelayakan produksi, dan risiko. Pilih satu arah terbaik dengan alasan yang dapat diperiksa, lalu susun treatment produksi lengkap sesuai skema JSON yang diminta prompt. Jangan mengarang hasil analisis referensi, fakta, aset, atau izin penggunaan. Pertahankan pilihan genre dan format tetap terbuka; jangan memaksakan video jika brief tidak mengharuskannya."
                        val prepared = execute("creative.treatment.prepare", JSONObject()
                            .put("instruction", instruction)
                            .put("references", referencePacket)
                            .put("research_evidence", JSONArray(research))
                            .put("available_assets", JSONArray(projectAssets))
                            .put("constraints", JSONObject()
                                .put("current_concept", plan?.optJSONObject("concept") ?: JSONObject())
                                .put("target_duration_seconds", plan?.optJSONObject("concept")?.optInt("duration_seconds") ?: 0)))
                        agentPrefill = prepared.optString("prompt")
                        require(agentPrefill.isNotBlank()) { "Prompt pengembangan konsep tidak tersedia." }
                        tab = StudioTab.AGENT
                    } }, enabled = !loading, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) {
                        Text("Kembangkan konsep dengan Agent")
                    }
                    Text("Agent akan membandingkan arah konsep menggunakan DNA, brief, referensi, riset, dan aset yang tersedia. Hasilnya tetap perlu ditinjau dan disimpan; prompt bukan hasil analisis.", color = Muted, fontSize = 11.sp)
                    val concept = plan?.optJSONObject("concept") ?: JSONObject()
                    StudioCard {
                        Text("KONSEP", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                        Text(concept.optString("angle").ifBlank { "Konsep belum disusun" }, fontWeight = FontWeight.Medium)
                        Text("Hook: " + concept.optString("hook").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        Text("Audiens: " + concept.optString("audience").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        Text("Janji: " + concept.optString("promise").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        Text("Format: " + concept.optString("format").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        Text("Pembeda: " + concept.optString("differentiator").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        Text("Struktur: " + concept.optString("structure").ifBlank { "—" }, fontSize = 12.sp, color = Muted)
                        TextButton(onClick = {
                            conceptAngle = concept.optString("angle"); conceptHook = concept.optString("hook")
                            conceptAudience = concept.optString("audience"); conceptPromise = concept.optString("promise")
                            conceptFormat = concept.optString("format"); conceptDuration = concept.optString("duration_seconds").takeUnless { it == "null" || it == "0" }.orEmpty()
                            conceptDifferentiator = concept.optString("differentiator")
                            conceptStructure = concept.optString("structure")
                            showConcept = true
                        }) { Text("Edit konsep") }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Kandidat konsep", Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = {
                            editingConceptCandidateId = ""
                            conceptJsonDraft = ""
                            showConceptImport = true
                        }) { Text("Impor hasil Agent") }
                    }
                    Text(
                        "Bandingkan arah berdasarkan alasan, format, durasi, struktur, kebutuhan media, dan risiko. Status pilihan disimpan per Project.",
                        color = Muted, fontSize = 11.sp
                    )
                    if (conceptCandidates.isEmpty()) {
                        Text("Belum ada kandidat konsep tersimpan. Kirim hasil JSON terstruktur Agent melalui Impor hasil Agent.", color = Muted, fontSize = 12.sp)
                    }
                    conceptCandidates.forEach { candidate ->
                        val candidateData = candidate.optJSONObject("data") ?: JSONObject()
                        val treatment = candidateData.optJSONObject("custom_fields")?.optJSONObject("creative_treatment") ?: JSONObject()
                        val candidateStatus = candidate.optString("status", "draft")
                        StudioCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(candidate.optString("title", "Kandidat konsep"), Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                Text(candidateStatus.uppercase(), color = if (candidateStatus == "selected") Accent else Muted, fontSize = 10.sp)
                            }
                            Text("Format: ${treatment.optString("format").ifBlank { candidateData.optString("format", "—") }} · Jenis: ${treatment.optString("content_type", "—")}", color = Muted, fontSize = 11.sp)
                            Text(treatment.optString("creative_rationale").ifBlank { candidateData.optString("angle", "Alasan kreatif belum tersedia.") }, color = Ink, fontSize = 12.sp, maxLines = 4)
                            Text("Durasi: ${treatment.opt("planned_duration_seconds") ?: "—"} detik · Scene/beat: ${treatment.optJSONArray("scenes")?.length() ?: 0} · Dependencies: ${treatment.optJSONArray("dependencies")?.length() ?: 0}", color = Muted, fontSize = 10.sp)
                            Text("Pendekatan: ${treatment.optString("creative_approach").ifBlank { "—" }}", color = Muted, fontSize = 11.sp, maxLines = 3)
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                if (candidateStatus != "selected" && candidateStatus != "rejected") {
                                    TextButton(onClick = { perform {
                                        execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "selected"))
                                    } }, enabled = !loading) { Text("Pilih") }
                                }
                                if (candidateStatus == "selected") {
                                    TextButton(onClick = { perform {
                                        execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "draft"))
                                    } }, enabled = !loading) { Text("Batalkan pilihan") }
                                }
                                if (candidateStatus == "draft") {
                                    TextButton(onClick = { perform {
                                        execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "rejected"))
                                    } }, enabled = !loading) { Text("Tolak") }
                                }
                                if (candidateStatus != "rejected" && treatment.length() > 0) {
                                    TextButton(onClick = {
                                        editingConceptCandidateId = candidate.optString("id")
                                        conceptJsonDraft = treatment.toString(2)
                                        showConceptImport = true
                                    }) { Text("Revisi JSON") }
                                }
                            }
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Script", Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = { scriptEditIndex = -1; scriptLabel = ""; scriptText = ""; scriptNotes = ""; showScript = true }) { Text("Tambah bagian") }
                    }
                    (plan?.optJSONArray("script").objects() ?: emptyList()).forEachIndexed { index, part ->
                        StudioCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(part.optString("label", "Bagian ${index + 1}"), Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                TextButton(onClick = {
                                    scriptEditIndex = index; scriptLabel = part.optString("label")
                                    scriptText = part.optString("text"); scriptNotes = part.optString("notes"); showScript = true
                                }) { Text("Edit") }
                                TextButton(onClick = { perform {
                                    execute("planning.save", JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                                        .put("script", withoutIndex(plan?.optJSONArray("script"), index)).put("scenes", plan?.optJSONArray("scenes") ?: JSONArray()))
                                } }) { Text("Hapus") }
                            }
                            Text(part.optString("text"), color = Muted, fontSize = 12.sp, maxLines = 5)
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Scene plan", Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = { sceneEditIndex = -1; sceneTitle = ""; sceneNarration = ""; sceneVisual = ""; sceneDuration = "5"; sceneRequirement = ""; showScene = true }) { Text("Tambah scene") }
                    }
                    (plan?.optJSONArray("scenes").objects() ?: emptyList()).forEachIndexed { index, scene ->
                        StudioCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Scene ${index + 1} · ${scene.optString("title")}", Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                TextButton(onClick = {
                                    sceneEditIndex = index; sceneTitle = scene.optString("title")
                                    sceneNarration = scene.optString("narration"); sceneVisual = scene.optString("visual_direction")
                                    sceneDuration = scene.optString("duration_seconds", "5")
                                    sceneRequirement = scene.optJSONArray("media_requirements")?.optJSONObject(0)?.optString("description").orEmpty()
                                    showScene = true
                                }) { Text("Edit") }
                                TextButton(onClick = { perform {
                                    execute("planning.save", JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                                        .put("script", plan?.optJSONArray("script") ?: JSONArray()).put("scenes", withoutIndex(plan?.optJSONArray("scenes"), index)))
                                } }) { Text("Hapus") }
                            }
                            Text("${scene.optString("duration_seconds")} detik · ${scene.optString("visual_direction")}", color = Muted, fontSize = 12.sp)
                            Text(scene.optString("narration"), fontSize = 12.sp)
                        }
                    }
                    Button(onClick = { perform {
                        val p = plan ?: JSONObject()
                        val c = p.optJSONObject("concept") ?: JSONObject()
                        execute("planning.save", JSONObject().put("concept", c).put("script", p.optJSONArray("script") ?: JSONArray()).put("scenes", p.optJSONArray("scenes") ?: JSONArray()))
                    } }, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Simpan Planning") }
                    Text("Revisi Planning: ${plan?.optInt("revision", 0) ?: 0}", color = Muted, fontSize = 11.sp)
                }
                StudioTab.MEDIA -> {
                    Text("Media Library Workspace", fontWeight = FontWeight.SemiBold)
                    OutlinedTextField(mediaFilter, { mediaFilter = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Cari aset berdasarkan nama, tipe, atau status hak") }, singleLine = true)
                    val collectionTags = workspaceAssets.flatMap { it.optJSONArray("tags").strings() }.distinctBy { it.lowercase() }.sortedBy { it.lowercase() }
                    if (collectionTags.isNotEmpty()) {
                        Text("Koleksi / tag", fontWeight = FontWeight.Medium, fontSize = 12.sp)
                        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            FilterChip(selected = mediaCollectionFilter.isBlank(), onClick = { mediaCollectionFilter = "" }, label = { Text("Semua") })
                            collectionTags.forEach { tag ->
                                FilterChip(selected = mediaCollectionFilter.equals(tag, true), onClick = {
                                    mediaCollectionFilter = if (mediaCollectionFilter.equals(tag, true)) "" else tag
                                }, label = { Text(tag) })
                            }
                        }
                    }
                    Text("File disimpan pada library privat. Status hak pakai tetap unknown sampai ada review manusia. Tag dapat digunakan sebagai koleksi lintas Project.", color = Muted, fontSize = 12.sp)
                    if (pendingMediaImportPath.isNotBlank()) {
                        StudioCard {
                            Text("Impor tertunda", fontWeight = FontWeight.Medium)
                            Text("${pendingMediaImportTitle} · ${pendingMediaImportType} · ${File(pendingMediaImportPath).length() / 1024} KB", color = Muted, fontSize = 11.sp)
                            Text("File staging dipertahankan agar pengiriman dapat dicoba kembali setelah koneksi atau runtime pulih.", color = Muted, fontSize = 10.sp)
                            Button(onClick = { perform {
                                val staged = File(pendingMediaImportPath)
                                require(staged.isFile && staged.length() > 0L) { "File staging impor tidak ditemukan; pilih ulang file sumber." }
                                withContext(Dispatchers.IO) {
                                    client.uploadWorkspaceMedia(workspaceId, pendingMediaImportTitle, pendingMediaImportType, staged)
                                }
                                staged.delete()
                                mediaImportPrefs.edit().clear().apply()
                                pendingMediaImportPath = ""
                                pendingMediaImportTitle = ""
                            } }, enabled = !loading, modifier = Modifier.fillMaxWidth()) { Text("Lanjutkan impor") }
                        }
                    }
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("video", "image", "audio", "document").forEach { type ->
                            OutlinedButton(onClick = { importType = type; picker.launch(arrayOf(
                                when (type) { "video" -> "video/*"; "image" -> "image/*"; "audio" -> "audio/*"; else -> "*/*" }
                            )) }) { Text("Impor ${type}") }
                        }
                    }
                    if (workspaceAssets.isEmpty()) Text("Belum ada aset media.", color = Muted, fontSize = 12.sp)
                    workspaceAssets.filter { asset ->
                        val query = mediaFilter.trim().lowercase()
                        val matchesText = query.isBlank() || listOf(asset.optString("title"), asset.optString("asset_type"), asset.optString("mime_type"), asset.optString("rights_state")).any { it.lowercase().contains(query) }
                        val matchesCollection = mediaCollectionFilter.isBlank() || asset.optJSONArray("tags").strings().any { it.equals(mediaCollectionFilter, true) }
                        matchesText && matchesCollection
                    }.sortedBy { it.optString("title").lowercase() }.forEach { asset ->
                        StudioCard {
                            Text(asset.optString("title"), fontWeight = FontWeight.Medium)
                            Text("${asset.optString("asset_type")} · ${asset.optString("mime_type")} · ${asset.optLong("size_bytes") / 1024} KB", color = Muted, fontSize = 11.sp)
                            val tags = asset.optJSONArray("tags").strings()
                            if (tags.isNotEmpty()) Text("Koleksi: ${tags.joinToString(" · ")}", color = Muted, fontSize = 10.sp)
                            val dimensions = if (asset.optInt("width") > 0 && asset.optInt("height") > 0) "${asset.optInt("width")}×${asset.optInt("height")}" else "dimensi belum tersedia"
                            val duration = if (asset.optLong("duration_ms") > 0L) " · ${asset.optLong("duration_ms") / 1000.0}s" else ""
                            Text("$dimensions$duration · SHA-256 ${asset.optString("sha256").take(12)}…", color = Muted, fontSize = 10.sp)
                            Text("Hak pakai: ${asset.optString("rights_state", "unknown")}", color = if (asset.optString("rights_state") == "verified") Accent else Muted, fontSize = 12.sp)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                TextButton(onClick = { perform {
                                    openWorkspaceAssetPreview(context, client, workspaceId, asset, false)
                                } }, enabled = !loading) { Text("Preview") }
                                if (asset.optString("thumbnail_state") == "available") {
                                    TextButton(onClick = { perform {
                                        openWorkspaceAssetPreview(context, client, workspaceId, asset, true)
                                    } }, enabled = !loading) { Text("Thumbnail") }
                                }
                                TextButton(onClick = {
                                    rightsAsset = asset; rightsDecision = "unknown"; rightsLicense = ""
                                    rightsUrl = ""; rightsSource = ""; rightsAttribution = ""; rightsEvidence = ""
                                }) { Text("Review hak") }
                                TextButton(onClick = {
                                    mediaTagAsset = asset
                                    mediaTagsDraft = asset.optJSONArray("tags").strings().joinToString(", ")
                                    showMediaTags = true
                                }) { Text("Kelola koleksi") }
                                val linked = projectAssets.any { it.optString("id") == asset.optString("id") }
                                if (!linked) TextButton(onClick = { perform { execute("project.media.link", JSONObject().put("id", asset.optString("id"))) } }) { Text("Tautkan ke Project") }
                                else Text("Tertaut", color = Accent, fontSize = 12.sp)
                            }
                        }
                    }
                    Text("Aset yang tersedia pada Project", fontWeight = FontWeight.SemiBold)
                    projectAssets.forEach { asset ->
                        Text("${asset.optString("title")} · ${asset.optString("asset_type")} · ${asset.optString("rights_state", "unknown")}", fontSize = 12.sp, color = Muted)
                    }
                }
                StudioTab.EDIT -> {
                    Text("Timeline dan rendering", fontWeight = FontWeight.SemiBold)
                    Button(onClick = { perform {
                        execute("editing.project.from_scene_plan", JSONObject().put("title", "Edit · Project"))
                    } }, enabled = (plan?.optJSONArray("scenes")?.length() ?: 0) > 0, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Bangun timeline dari Scene Plan") }
                    edits.forEach { edit ->
                        val active = selectedEdit?.optString("id") == edit.optString("id")
                        StudioCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(edit.optString("title"), Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                TextButton(onClick = {
                                    selectedEdit = edit
                                    perform { selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id"))) }
                                }) { Text(if (active) "Terpilih" else "Buka") }
                            }
                            Text("Revisi ${edit.optInt("revision")} · ${edit.optJSONObject("data")?.optString("deliverable_type")}", color = Muted, fontSize = 11.sp)
                        }
                    }
                    val edit = selectedEdit
                    if (edit != null) {
                        val data = edit.optJSONObject("data") ?: JSONObject()
                        val tracks = data.optJSONArray("tracks").objects()
                        val timelineDurationMs = data.optLong("duration_ms").coerceAtLeast(1L)
                        val safePlayheadMs = timelinePlayheadMs.coerceIn(0L, timelineDurationMs)
                        Text("TIMELINE · ${timelineDurationMs / 1000.0}s", fontWeight = FontWeight.SemiBold)
                        Text("Playhead · ${"%.2f".format(safePlayheadMs / 1000.0)}s", color = Muted, fontSize = 11.sp)
                        Slider(
                            value = safePlayheadMs.toFloat(),
                            onValueChange = { value ->
                                val raw = value.toLong()
                                timelinePlayheadMs = if (timelineSnap) ((raw + 50L) / 100L) * 100L else raw
                            },
                            valueRange = 0f..timelineDurationMs.toFloat()
                        )
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Zoom", Modifier.weight(1f), color = Muted, fontSize = 11.sp)
                            Text("${timelineZoom.toInt()}×", color = Muted, fontSize = 11.sp)
                        }
                        Slider(value = timelineZoom, onValueChange = { timelineZoom = it }, valueRange = 1f..4f, steps = 2)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            FilterChip(selected = timelineSnap, onClick = { timelineSnap = !timelineSnap }, label = { Text(if (timelineSnap) "Snap 100 ms aktif" else "Snap nonaktif") })
                        }
                        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("video", "audio", "image", "text", "graphics", "captions").forEach { type ->
                                OutlinedButton(onClick = { perform {
                                    execute("editing.track.add", JSONObject().put("id", edit.optString("id"))
                                        .put("name", type.replaceFirstChar { it.uppercase() }).put("track_type", type))
                                    selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                } }) { Text("+ $type") }
                            }
                        }
                        tracks.forEach { track ->
                            StudioCard {
                                Text("TRACK · ${track.optString("name")} · ${track.optString("track_type")}", color = Muted, fontSize = 9.sp, fontWeight = FontWeight.SemiBold)
                                Row(Modifier.horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
                                    track.optJSONArray("clips").objects().sortedBy { it.optLong("start_ms") }.forEach { clip ->
                                        val offsetWidth = (clip.optLong("start_ms") / 1000f * 52f * timelineZoom).coerceIn(0f, 900f)
                                        val clipWidth = (clip.optLong("duration_ms") / 1000f * 52f * timelineZoom).coerceIn(36f, 600f)
                                        Spacer(Modifier.width(offsetWidth.dp))
                                        Surface(
                                            modifier = Modifier.width(clipWidth.dp).height(30.dp),
                                            shape = RoundedCornerShape(5.dp),
                                            color = if (clip.optLong("start_ms") <= safePlayheadMs && safePlayheadMs < clip.optLong("start_ms") + clip.optLong("duration_ms")) Color(0xFFDCE9E0) else Color(0xFFEFF2EF),
                                            border = BorderStroke(1.dp, Color(0xFFD9E0DA))
                                        ) {
                                            Box(contentAlignment = Alignment.CenterStart, modifier = Modifier.padding(horizontal = 5.dp)) {
                                                Text(clip.optString("title").ifBlank { clip.optString("clip_type") }, color = Ink, fontSize = 9.sp, maxLines = 1)
                                            }
                                        }
                                    }
                                }
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text("${track.optString("name")} · ${track.optString("track_type")}", Modifier.weight(1f), fontWeight = FontWeight.Medium)
                                    TextButton(onClick = { perform {
                                        execute("editing.track.update", JSONObject().put("id", edit.optString("id"))
                                            .put("track_id", track.optString("id")).put("muted", !track.optBoolean("muted")))
                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                    } }) { Text(if (track.optBoolean("muted")) "Unmute" else "Mute") }
                                    TextButton(onClick = { perform {
                                        execute("editing.track.update", JSONObject().put("id", edit.optString("id"))
                                            .put("track_id", track.optString("id")).put("locked", !track.optBoolean("locked")))
                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                    } }) { Text(if (track.optBoolean("locked")) "Unlock" else "Lock") }
                                }
                                track.optJSONArray("clips").objects().forEach { clip ->
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Column(Modifier.weight(1f)) {
                                            Text(clip.optString("title").ifBlank { clip.optString("clip_type") }, fontSize = 12.sp)
                                            Text("${clip.optLong("start_ms") / 1000.0}s · ${clip.optLong("duration_ms") / 1000.0}s", color = Muted, fontSize = 10.sp)
                                        }
                                        TextButton(onClick = {
                                            trimTarget = clip; trimTrackId = track.optString("id")
                                            trimDuration = clip.optString("duration_ms")
                                        }) { Text("Trim") }
                                        TextButton(onClick = {
                                            moveTarget = clip
                                            moveTrackId = track.optString("id")
                                            moveTargetTrackId = track.optString("id")
                                            movePosition = track.optJSONArray("clips").objects().indexOfFirst { it.optString("id") == clip.optString("id") }.coerceAtLeast(0).toString()
                                        }) { Text("Pindah") }
                                        TextButton(onClick = { perform {
                                            val splitAt = clip.optLong("start_ms") + clip.optLong("duration_ms") / 2
                                            execute("editing.clip.split", JSONObject().put("id", edit.optString("id"))
                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id")).put("at_ms", splitAt))
                                            selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                        } }) { Text("Split") }
                                        if (clip.optString("clip_type") in setOf("video", "image", "graphic")) {
                                            val transitionIn = clip.optJSONObject("transition_in")
                                            val transitionOut = clip.optJSONObject("transition_out")
                                            val transitionDuration = minOf(500L, clip.optLong("duration_ms")).coerceAtLeast(1L).toInt()
                                            TextButton(onClick = { perform {
                                                val value = if (transitionIn == null) JSONObject().put("type", "fade").put("duration_ms", transitionDuration) else JSONObject.NULL
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("transition_in", value))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text(if (transitionIn == null) "Transisi masuk" else "Hapus masuk") }
                                            TextButton(onClick = { perform {
                                                val value = if (transitionOut == null) JSONObject().put("type", "fade").put("duration_ms", transitionDuration) else JSONObject.NULL
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("transition_out", value))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text(if (transitionOut == null) "Transisi keluar" else "Hapus keluar") }
                                        }
                                        if (clip.optString("clip_type") in setOf("audio", "video")) {
                                            val props = clip.optJSONObject("properties")
                                            val fadeIn = props?.optLong("fade_in_ms", 0L) ?: 0L
                                            val fadeOut = props?.optLong("fade_out_ms", 0L) ?: 0L
                                            TextButton(onClick = { perform {
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("fade_in_ms", if (fadeIn > 0L) 0 else minOf(500L, clip.optLong("duration_ms") / 2).toInt()))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text(if (fadeIn > 0L) "Hapus fade-in" else "Fade-in 0,5s") }
                                            TextButton(onClick = { perform {
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("fade_out_ms", if (fadeOut > 0L) 0 else minOf(500L, clip.optLong("duration_ms") / 2).toInt()))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text(if (fadeOut > 0L) "Hapus fade-out" else "Fade-out 0,5s") }
                                            val gain = clip.optJSONObject("properties")?.optDouble("gain_db", 0.0) ?: 0.0
                                            TextButton(onClick = { perform {
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("gain_db", if (gain <= -59.0) 0.0 else -60.0))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text(if (gain <= -59.0) "Suara aktif" else "Mute") }
                                            TextButton(onClick = { perform {
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("gain_db", (gain + 3.0).coerceIn(-60.0, 24.0)))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text("Gain +3 dB") }
                                            TextButton(onClick = { perform {
                                                execute("editing.clip.update", JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                    .put("gain_db", (gain - 3.0).coerceIn(-60.0, 24.0)))
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            } }) { Text("Gain -3 dB") }
                                        }
                                        TextButton(onClick = { removeTarget = clip; removeTrackId = track.optString("id") }) { Text("Hapus") }
                                    }
                                }
                            }
                        }
                        Text("Tambahkan aset tertaut", fontWeight = FontWeight.SemiBold)
                        projectAssets.forEach { asset ->
                            val type = asset.optString("asset_type")
                            if (type in setOf("video", "image", "audio")) TextButton(onClick = { perform {
                                var fresh = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                val currentTracks = fresh.optJSONObject("data")?.optJSONArray("tracks").objects()
                                val expectedTrack = if (type == "audio") "audio" else if (type == "image") "image" else "video"
                                var track = currentTracks.firstOrNull { it.optString("track_type") == expectedTrack }
                                if (track == null) {
                                    val made = execute("editing.track.add", JSONObject().put("id", edit.optString("id")).put("name", expectedTrack.replaceFirstChar { it.uppercase() }).put("track_type", expectedTrack))
                                    track = made.optJSONObject("track") ?: made
                                    fresh = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                    track = fresh.optJSONObject("data")?.optJSONArray("tracks").objects().firstOrNull { it.optString("id") == track?.optString("id") } ?: track
                                }
                                val clips = track?.optJSONArray("clips").objects() ?: emptyList()
                                val start = clips.maxOfOrNull { it.optLong("start_ms") + it.optLong("duration_ms") } ?: 0L
                                execute("editing.clip.add", JSONObject().put("id", edit.optString("id")).put("track_id", track?.optString("id"))
                                    .put("clip_type", type).put("asset_id", asset.optString("id")).put("title", asset.optString("title"))
                                    .put("start_ms", start).put("duration_ms", 5000))
                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                            } }) { Text("+ ${asset.optString("title")}") }
                        }
                        OutlinedButton(onClick = { perform {
                            execute("render.queue.submit", JSONObject()
                                .put("job_kind", "timeline").put("edit_project_id", edit.optString("id"))
                                .put("preview", true).put("preview_duration_ms", 5000)
                                .put("title", "Preview ${edit.optString("title")}"))
                        } }, modifier = Modifier.fillMaxWidth(), enabled = !loading) { Text("Buat preview draft 5 detik") }
                        Button(onClick = { perform {
                            execute("render.queue.submit", JSONObject().put("job_kind", "timeline").put("edit_project_id", edit.optString("id")).put("title", "Render ${edit.optString("title")}"))
                        } }, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Masukkan ke antrean render final") }
                    }
                }
                StudioTab.DELIVER -> {
                    Text("Paket serah-terima", fontWeight = FontWeight.SemiBold)
                    Text("Hanya konten yang sudah disetujui yang dapat dibuatkan paket. CS menyiapkan file untuk unggah manual; CS tidak menerbitkan konten ke platform.", color = Muted, fontSize = 12.sp)
                    val approvedContent = contents.filter { it.optString("status") == "approved" }
                    if (approvedContent.isEmpty()) {
                        Text("Belum ada konten berstatus disetujui. Selesaikan Review terlebih dahulu.", color = Muted, fontSize = 12.sp)
                    } else {
                        Text("PILIH KONTEN", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                        approvedContent.forEach { content ->
                            FilterChip(
                                selected = deliveryContentId == content.optString("id"),
                                onClick = { deliveryContentId = content.optString("id"); handoffId = ""; handoffResult = null },
                                label = { Text(content.optString("title").ifBlank { "Tanpa judul" }, maxLines = 1) }
                            )
                        }
                        OutlinedTextField(deliveryPlatform, { deliveryPlatform = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Platform tujuan") }, singleLine = true)
                        OutlinedTextField(deliveryFormat, { deliveryFormat = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Format / variant (opsional)") }, singleLine = true)
                        Text("AKUN WORKSPACE", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                        if (workspaceAccounts.isEmpty()) Text("Tambahkan akun di Kelola Workspace sebelum membuat handoff.", color = Muted, fontSize = 11.sp)
                        workspaceAccounts.forEach { account ->
                            val accountId = account.optString("id")
                            val linked = projectAccounts.any { it.optJSONObject("account")?.optString("id") == accountId }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(account.optString("display_name"), fontSize = 12.sp, fontWeight = FontWeight.Medium)
                                    Text("${account.optString("platform")} · ${account.optString("handle")}", fontSize = 10.sp, color = Muted)
                                }
                                if (!linked) {
                                    TextButton(onClick = { perform { execute("project.account.link", JSONObject().put("id", accountId)) } }) { Text("Tautkan") }
                                } else {
                                    FilterChip(
                                        selected = deliveryAccountId == accountId,
                                        onClick = { deliveryAccountId = accountId; deliveryPlatform = account.optString("platform"); handoffId = ""; handoffResult = null },
                                        label = { Text(if (deliveryAccountId == accountId) "Dipilih" else "Pilih") }
                                    )
                                }
                            }
                        }
                        Button(
                            onClick = { perform {
                                val result = execute("publication.export_handoff", JSONObject()
                                    .put("id", deliveryContentId).put("platform", deliveryPlatform.trim())
                                    .put("account_id", deliveryAccountId).put("format", deliveryFormat.trim()))
                                handoffId = result.optString("id")
                                handoffResult = execute("export.verify_handoff", JSONObject().put("id", handoffId))
                                deliveryNotice = if (handoffResult?.optBoolean("verified") == true) "Paket dibuat dan checksum berhasil diverifikasi." else "Paket dibuat, tetapi verifikasi belum berhasil."
                            } },
                            enabled = deliveryContentId.isNotBlank() && deliveryPlatform.isNotBlank() && deliveryAccountId.isNotBlank() && !loading,
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent)
                        ) { Text("Buat dan verifikasi paket") }
                    }
                    if (handoffId.isNotBlank()) {
                        StudioCard {
                            Text("Paket siap", fontWeight = FontWeight.SemiBold)
                            Text("ID: $handoffId", color = Muted, fontSize = 10.sp)
                            Text("Verifikasi: ${if (handoffResult?.optBoolean("verified") == true) "Lulus" else "Belum lulus"}", color = if (handoffResult?.optBoolean("verified") == true) Accent else Muted, fontSize = 12.sp)
                            val warnings = handoffResult?.optJSONArray("warnings").strings()
                            if (warnings.isNotEmpty()) Text("Catatan: ${warnings.joinToString()}", color = Muted, fontSize = 11.sp)
                            Button(onClick = { exportPicker.launch("CS-next-handoff.zip") }, enabled = handoffResult?.optBoolean("verified") == true && !loading, modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text("Simpan ZIP ke perangkat") }
                        }
                    }
                    if (deliveryNotice.isNotBlank()) Text(deliveryNotice, color = Muted, fontSize = 12.sp)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("RIWAYAT EKSPOR", Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = { perform { execute("export.history.list").also { exportHistory = it.optJSONArray("exports").objects() } } }) { Text("Muat ulang") }
                    }
                    if (exportHistory.isEmpty()) {
                        Text("Belum ada hasil ekspor tersimpan.", color = Muted, fontSize = 11.sp)
                    }
                    exportHistory.forEach { export ->
                        StudioCard {
                            Text(export.optString("kind").removePrefix("csnext_").replace('_', ' ').uppercase(), fontWeight = FontWeight.Medium, fontSize = 11.sp)
                            Text("${export.optString("created_at")} · ${export.optInt("file_count")} file", color = Muted, fontSize = 10.sp)
                            Text("ID ${export.optString("id")}", color = Muted, fontSize = 9.sp)
                            export.optJSONArray("files").objects().forEach { file ->
                                Text("${file.optString("name")} · ${file.optLong("size_bytes") / 1024} KB · SHA-256 ${file.optString("sha256").take(16)}…", color = Muted, fontSize = 10.sp)
                            }
                            TextButton(onClick = { perform {
                                val action = when (export.optString("kind")) {
                                    "csnext_text_export" -> "export.verify"
                                    "csnext_archive_export" -> "export.verify_archive"
                                    "csnext_handoff_export" -> "export.verify_handoff"
                                    else -> throw IllegalArgumentException("Jenis export tidak dikenal; verifikasi manual diperlukan.")
                                }
                                val verified = execute(action, JSONObject().put("id", export.optString("id")))
                                require(verified.optBoolean("verified")) { "Verifikasi ekspor gagal; jangan gunakan file ini." }
                            } }, enabled = !loading) { Text("Verifikasi integritas") }
                        }
                    }
                }
                StudioTab.REVIEW -> {
                    Text("Review, QC, dan persetujuan", fontWeight = FontWeight.SemiBold)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("QC rencana", Modifier.weight(1f), fontWeight = FontWeight.Medium)
                        OutlinedButton(onClick = { perform {
                            val args = JSONObject()
                            selectedEdit?.let { args.put("edit_project_id", it.optString("id")) }
                            qcReport = execute("qc.report", args)
                        } }, enabled = !loading) { Text("Jalankan QC terpadu") }
                    }
                    qcReport?.let { report ->
                        val summary = report.optJSONObject("summary")
                        StudioCard {
                            Text("Status: ${report.optString("status")} · ${summary?.optInt("errors") ?: 0} error · ${summary?.optInt("warnings") ?: 0} peringatan", fontWeight = FontWeight.Medium)
                            report.optJSONObject("concept_review")?.let { concept ->
                                Text(
                                    "Kelengkapan konsep: ${concept.optInt("coverage_percent")}% (${concept.optInt("covered_fields")}/${concept.optInt("total_fields")} elemen)",
                                    color = Muted, fontSize = 11.sp
                                )
                                val missing = concept.optJSONArray("missing_fields").strings()
                                if (missing.isNotEmpty()) {
                                    Text("Belum dirumuskan: ${missing.joinToString(", ")}", color = Muted, fontSize = 10.sp)
                                }
                            }
                            report.optJSONArray("findings").objects().forEach { finding ->
                                Text("${finding.optString("severity").uppercase()} · ${finding.optString("message")}", color = if (finding.optString("severity") == "error") Color(0xFF9B3838) else Muted, fontSize = 11.sp)
                            }
                        }
                    }
                    Text("Status approved hanya dicatat setelah keputusan manual. Render/QC tidak otomatis menerbitkan konten.", color = Muted, fontSize = 12.sp)
                    Text("ANTREAN RENDER", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                    renderJobs.forEach { job ->
                        StudioCard {
                            Text(job.optString("title"), fontWeight = FontWeight.Medium)
                            Text("${job.optString("status")} · percobaan ${job.optInt("attempt")}", color = Muted, fontSize = 11.sp)
                            val qc = job.optJSONObject("qc")
                            if (qc != null) {
                                val dimensions = if (qc.optInt("width") > 0 && qc.optInt("height") > 0) "${qc.optInt("width")}×${qc.optInt("height")}" else "dimensi tidak tersedia"
                                val duration = qc.optDouble("duration_seconds", 0.0)
                                val peak = qc.opt("audio_peak_dbfs")?.toString()?.takeUnless { it == "null" } ?: "n/a"
                                Text("QC ${if (qc.optBoolean("passed")) "LULUS" else "GAGAL"} · $dimensions · ${"%.1f".format(java.util.Locale.ROOT, duration)}s", fontSize = 10.sp, color = Muted)
                                Text("Video: ${qc.optString("video_codec", "n/a")} · Audio: ${qc.optString("audio_codec", "n/a")} · Peak: $peak dBFS · Clipping: ${if (qc.optBoolean("audio_clipping")) "YA" else "tidak terdeteksi"}", fontSize = 10.sp, color = Muted)
                                Text("Stream: ${qc.optInt("stream_count")} · Clip: ${qc.optInt("clip_count")} · Transisi: ${qc.optInt("transition_count")}", fontSize = 10.sp, color = Muted)
                            }
                            if (job.optString("status") in setOf("queued", "running", "cancelling")) TextButton(onClick = { perform { execute("render.queue.cancel", JSONObject().put("id", job.optString("id"))) } }) { Text("Batalkan") }
                            if (job.optString("status") in setOf("failed", "cancelled", "interrupted")) TextButton(onClick = { perform { execute("render.queue.retry", JSONObject().put("id", job.optString("id"))) } }) { Text("Coba lagi") }
                        }
                    }
                    Text("DRAFT UNTUK REVIEW", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                    contents.forEach { content ->
                        StudioCard {
                            Text(content.optString("title"), fontWeight = FontWeight.Medium)
                            Text("${content.optString("content_type")} · ${content.optString("status")}", color = Muted, fontSize = 11.sp)
                            Row {
                                if (content.optString("status") in setOf("draft", "idea")) TextButton(onClick = { perform { execute("content.update", JSONObject().put("id", content.optString("id")).put("status", "in_review")) } }) { Text("Kirim ke review") }
                                if (content.optString("status") == "in_review") TextButton(onClick = { perform {
                                    val qcArgs = JSONObject()
                                    selectedEdit?.let { qcArgs.put("edit_project_id", it.optString("id")) }
                                    val report = execute("qc.report", qcArgs)
                                    qcReport = report
                                    val errors = report.optJSONObject("summary")?.optInt("errors") ?: 0
                                    require(errors == 0) { "Persetujuan ditahan: QC terpadu menemukan $errors error. Perbaiki temuan sebelum menyetujui." }
                                    execute("content.update", JSONObject().put("id", content.optString("id")).put("status", "approved"))
                                } }) { Text("Setujui") }
                                if (content.optString("status") == "approved") Text("Disetujui", color = Accent, fontSize = 12.sp)
                            }
                        }
                    }
                    if (selectedEdit != null) {
                        Text("RIWAYAT REVISI EDITING", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = { perform {
                            val result = execute("editing.revisions.list", JSONObject().put("id", selectedEdit!!.optString("id")))
                            revisions = result.optJSONArray("revisions").objects()
                        } }) { Text("Muat riwayat revisi") }
                        revisions.forEach { rev ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Revisi ${rev.optInt("revision")}", Modifier.weight(1f), fontSize = 12.sp)
                                TextButton(onClick = { perform {
                                    execute("editing.revision.restore", JSONObject().put("id", selectedEdit!!.optString("id")).put("revision", rev.optInt("revision")))
                                    selectedEdit = execute("editing.project.get", JSONObject().put("id", selectedEdit!!.optString("id")))
                                } }) { Text("Pulihkan") }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showClaim) StudioDialog("Klaim riset", "Simpan klaim", { showClaim = false }, {
        perform { execute("research.create", JSONObject().put("claim", claimText.trim()).put("verdict", "unverified")) }
        showClaim = false
    }, canConfirm = claimText.isNotBlank()) {
        OutlinedTextField(claimText, { claimText = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Pernyataan yang perlu diteliti") }, minLines = 3)
    }

    if (showReferenceAnalysis) StudioDialog("Analisis referensi kreator", "Analisis teks", { showReferenceAnalysis = false }, {
        perform {
            val result = execute("reference.analyze_text", JSONObject().put("id", analysisReferenceId)
                .put("text", analysisText.trim()).put("transcript_supplied", true))
            referenceAnalysisPrompt = result.optString("analysis_prompt")
        }
        showReferenceAnalysis = false
    }, canConfirm = analysisText.isNotBlank()) {
        Text("Tempel transkrip, caption, atau catatan observasi dari sumber yang boleh digunakan. Engine menyimpan sinyal struktur dan menyiapkan prompt untuk agent; analisis semantik AI belum dijalankan pada langkah ini.", color = Muted, fontSize = 11.sp)
        OutlinedTextField(analysisText, { analysisText = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Transkrip / teks referensi") }, minLines = 6)
    }

    if (referenceAnalysisPrompt.isNotBlank()) StudioDialog("Prompt analisis siap", "Tutup", { referenceAnalysisPrompt = "" }, { referenceAnalysisPrompt = "" }) {
        Text("Prompt siap diteruskan ke Agent. Hasil analisis AI belum diklaim selesai sampai Agent mengembalikan hasil nyata.", color = Muted, fontSize = 11.sp)
        Text(referenceAnalysisPrompt.take(5000), fontSize = 10.sp, color = Ink)
        TextButton(onClick = {
            agentPrefill = referenceAnalysisPrompt
            referenceAnalysisPrompt = ""
            tab = StudioTab.AGENT
        }) { Text("Kirim prompt ke Agent") }
    }

    if (showMediaTags) StudioDialog(
        "Kelola koleksi media",
        "Simpan tag",
        { showMediaTags = false; mediaTagAsset = null },
        {
            val tags = JSONArray().apply {
                mediaTagsDraft.split(",").map { it.trim() }.filter { it.isNotBlank() }.distinctBy { it.lowercase() }.forEach { put(it) }
            }
            perform {
                execute("workspace_media.tags.update", JSONObject()
                    .put("id", mediaTagAsset?.optString("id").orEmpty())
                    .put("tags", tags))
            }
            showMediaTags = false
            mediaTagAsset = null
        },
        canConfirm = mediaTagAsset != null
    ) {
        Text("Pisahkan beberapa tag dengan koma. Tag yang sama menjadi satu koleksi yang dapat difilter di seluruh Workspace.", color = Muted, fontSize = 11.sp)
        OutlinedTextField(mediaTagsDraft, { mediaTagsDraft = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Nama koleksi / tag") }, minLines = 2)
    }

    if (showEvidence) StudioDialog("Tambah kutipan bukti", "Simpan kutipan", { showEvidence = false }, {
        perform { execute("research.evidence.add", JSONObject().put("id", selectedResearchId).put("reference_id", evidenceReferenceId).put("quote", evidenceQuote.trim()).put("relation", "supports")) }
        showEvidence = false
    }, canConfirm = evidenceQuote.isNotBlank()) {
        Text("Kutipan harus cocok persis dengan teks sumber yang sudah ditangkap.", color = Muted, fontSize = 11.sp)
        OutlinedTextField(evidenceQuote, { evidenceQuote = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Kutipan sumber") }, minLines = 4)
    }

    if (showResearchReview) StudioDialog("Review bukti", "Terima bukti", { showResearchReview = false }, {
        perform { execute("research.evidence.review", JSONObject().put("id", selectedResearchId).put("reviewer", reviewer).put("decision", "accepted").put("notes", reviewNotes)) }
        showResearchReview = false
    }, secondary = {
        TextButton(onClick = {
            perform { execute("research.evidence.review", JSONObject().put("id", selectedResearchId).put("reviewer", reviewer).put("decision", "needs_revision").put("notes", reviewNotes)) }
            showResearchReview = false
        }) { Text("Perlu revisi") }
        TextButton(onClick = {
            perform { execute("research.evidence.review", JSONObject().put("id", selectedResearchId).put("reviewer", reviewer).put("decision", "rejected").put("notes", reviewNotes)) }
            showResearchReview = false
        }) { Text("Tolak") }
    }) {
        OutlinedTextField(reviewer, { reviewer = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Peninjau") })
        OutlinedTextField(reviewNotes, { reviewNotes = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Catatan review") }, minLines = 2)
    }

    if (showConceptImport) StudioDialog(
        if (editingConceptCandidateId.isBlank()) "Simpan kandidat konsep" else "Revisi kandidat konsep",
        "Validasi dan simpan",
        { showConceptImport = false },
        {
            perform {
                val treatment = JSONObject(conceptJsonDraft)
                execute("creative.treatment.validate", JSONObject().put("treatment", treatment))
                val payload = JSONObject().put("treatment", treatment)
                if (editingConceptCandidateId.isNotBlank()) payload.put("concept_id", editingConceptCandidateId)
                execute("creative.treatment.save", payload)
            }
            showConceptImport = false
        },
        canConfirm = conceptJsonDraft.isNotBlank()
    ) {
        Text("Masukkan JSON lengkap dari Agent. Validasi struktur dilakukan sebelum kandidat dibuat atau revisi disimpan; hasil validasi tidak menjamin fakta atau kualitas kreatif.", color = Muted, fontSize = 11.sp)
        OutlinedTextField(
            conceptJsonDraft, { conceptJsonDraft = it },
            modifier = Modifier.fillMaxWidth(), label = { Text("Creative treatment JSON") },
            minLines = 10, maxLines = 18
        )
    }

    if (showConcept) StudioDialog("Edit konsep", "Simpan konsep", { showConcept = false }, {
        perform {
            val old = plan?.optJSONObject("concept") ?: JSONObject()
            val concept = JSONObject(old.toString())
                .put("angle", conceptAngle.trim()).put("hook", conceptHook.trim())
                .put("audience", conceptAudience.trim()).put("promise", conceptPromise.trim())
                .put("format", conceptFormat.trim())
                .put("differentiator", conceptDifferentiator.trim())
                .put("structure", conceptStructure.trim())
            if (conceptDuration.isNotBlank()) concept.put("duration_seconds", conceptDuration.toIntOrNull() ?: throw IllegalArgumentException("Durasi harus angka"))
            else concept.put("duration_seconds", JSONObject.NULL)
            execute("planning.save", JSONObject().put("concept", concept)
                .put("script", plan?.optJSONArray("script") ?: JSONArray()).put("scenes", plan?.optJSONArray("scenes") ?: JSONArray()))
        }
        showConcept = false
    }, canConfirm = conceptAngle.isNotBlank()) {
        OutlinedTextField(conceptAngle, { conceptAngle = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Sudut pandang utama") }, minLines = 2)
        OutlinedTextField(conceptHook, { conceptHook = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Hook") })
        OutlinedTextField(conceptAudience, { conceptAudience = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Audiens") })
        OutlinedTextField(conceptPromise, { conceptPromise = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Janji konten") })
        OutlinedTextField(conceptFormat, { conceptFormat = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Format / medium") })
        OutlinedTextField(conceptDifferentiator, { conceptDifferentiator = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Pembeda / nilai orisinal") }, minLines = 2)
        OutlinedTextField(conceptStructure, { conceptStructure = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Struktur / alur") }, minLines = 2)
        OutlinedTextField(conceptDuration, { conceptDuration = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Durasi target (detik)") })
    }

    if (showScript) StudioDialog("Bagian script", if (scriptEditIndex >= 0) "Simpan bagian" else "Tambah bagian", { showScript = false }, {
        perform {
            val rows = JSONArray((plan?.optJSONArray("script") ?: JSONArray()).toString())
            val part = JSONObject().put("label", scriptLabel.ifBlank { "Bagian " + (rows.length() + 1) }).put("text", scriptText.trim()).put("notes", scriptNotes.trim())
            if (scriptEditIndex >= 0 && scriptEditIndex < rows.length()) rows.put(scriptEditIndex, part) else rows.put(part)
            val c = plan?.optJSONObject("concept") ?: JSONObject()
            execute("planning.save", JSONObject().put("concept", c).put("script", rows).put("scenes", plan?.optJSONArray("scenes") ?: JSONArray()))
        }
        showScript = false
    }, canConfirm = scriptText.isNotBlank()) {
        OutlinedTextField(scriptLabel, { scriptLabel = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Nama bagian") })
        OutlinedTextField(scriptText, { scriptText = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Narasi / dialog") }, minLines = 5)
        OutlinedTextField(scriptNotes, { scriptNotes = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Catatan produksi") })
    }

    if (showScene) StudioDialog(if (sceneEditIndex >= 0) "Edit scene" else "Tambah scene", if (sceneEditIndex >= 0) "Simpan scene" else "Tambah scene", { showScene = false }, {
        perform {
            val rows = JSONArray((plan?.optJSONArray("scenes") ?: JSONArray()).toString())
            val existing = if (sceneEditIndex >= 0 && sceneEditIndex < rows.length()) rows.optJSONObject(sceneEditIndex) else null
            val scene = existing?.let { JSONObject(it.toString()) } ?: JSONObject()
                .put("reference_ids", JSONArray()).put("research_ids", JSONArray()).put("asset_ids", JSONArray())
            scene.put("title", sceneTitle.trim()).put("narration", sceneNarration.trim())
                .put("visual_direction", sceneVisual.trim()).put("duration_seconds", sceneDuration.toIntOrNull() ?: 5)
            if (sceneRequirement.isNotBlank()) scene.put("media_requirements", JSONArray().put(JSONObject().put("media_type", "video").put("description", sceneRequirement.trim()).put("search_query", sceneRequirement.trim())))
            else scene.remove("media_requirements")
            if (existing != null) rows.put(sceneEditIndex, scene) else rows.put(scene)
            execute("planning.save", JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                .put("script", plan?.optJSONArray("script") ?: JSONArray()).put("scenes", rows))
        }
        showScene = false
    }, canConfirm = sceneTitle.isNotBlank() && (sceneDuration.toIntOrNull() ?: 0) > 0) {
        OutlinedTextField(sceneTitle, { sceneTitle = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Judul scene") })
        OutlinedTextField(sceneDuration, { sceneDuration = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Durasi (detik)") })
        OutlinedTextField(sceneNarration, { sceneNarration = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Narasi") }, minLines = 2)
        OutlinedTextField(sceneVisual, { sceneVisual = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Arahan visual") }, minLines = 2)
        OutlinedTextField(sceneRequirement, { sceneRequirement = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Kebutuhan media (opsional)") })
    }

    rightsAsset?.let { asset ->
        StudioDialog("Review hak penggunaan", "Simpan review", { rightsAsset = null }, {
            perform {
                val review = JSONObject().put("id", asset.optString("id")).put("reviewer", reviewer)
                    .put("decision", rightsDecision).put("license", rightsLicense).put("license_url", rightsUrl)
                    .put("source_url", rightsSource).put("attribution", rightsAttribution).put("evidence", rightsEvidence)
                if (rightsCommercial != "unknown") review.put("commercial_use", rightsCommercial == "yes")
                if (rightsModification != "unknown") review.put("modification_allowed", rightsModification == "yes")
                execute("workspace_media.rights.review", review)
            }
            rightsAsset = null
        }) {
            Text("Pilih verified hanya jika lisensi dan bukti penggunaan sudah diperiksa.", color = Muted, fontSize = 11.sp)
            OutlinedTextField(reviewer, { reviewer = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Peninjau") })
            OutlinedTextField(rightsLicense, { rightsLicense = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Lisensi") })
            OutlinedTextField(rightsUrl, { rightsUrl = it }, modifier = Modifier.fillMaxWidth(), label = { Text("URL lisensi") })
            OutlinedTextField(rightsSource, { rightsSource = it }, modifier = Modifier.fillMaxWidth(), label = { Text("URL sumber media") })
            OutlinedTextField(rightsAttribution, { rightsAttribution = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Atribusi") })
            OutlinedTextField(rightsEvidence, { rightsEvidence = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Bukti lisensi / izin") }, minLines = 2)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Penggunaan komersial", Modifier.weight(1f), fontSize = 12.sp)
                listOf("unknown", "yes", "no").forEach { value -> TextButton(onClick = { rightsCommercial = value }) { Text(if (rightsCommercial == value) "[$value]" else value) } }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Boleh dimodifikasi", Modifier.weight(1f), fontSize = 12.sp)
                listOf("unknown", "yes", "no").forEach { value -> TextButton(onClick = { rightsModification = value }) { Text(if (rightsModification == value) "[$value]" else value) } }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                listOf("verified", "partially_verified", "restricted", "not_permitted", "unknown").forEach { value ->
                    TextButton(onClick = { rightsDecision = value }) { Text(if (rightsDecision == value) "[$value]" else value, fontSize = 9.sp) }
                }
            }
        }
    }

    removeTarget?.let { clip ->
        StudioDialog("Hapus clip", "Hapus clip", { removeTarget = null }, {
            val editId = selectedEdit?.optString("id").orEmpty()
            perform {
                execute("editing.clip.remove", JSONObject().put("id", editId).put("track_id", removeTrackId).put("clip_id", clip.optString("id")))
                selectedEdit = execute("editing.project.get", JSONObject().put("id", editId))
            }
            removeTarget = null
    }) {
            Text("Clip dilepas dari timeline. File media asli tidak dihapus.", color = Muted, fontSize = 12.sp)
            Text(clip.optString("title").ifBlank { clip.optString("clip_type") }, fontWeight = FontWeight.Medium)
        }
    }

    moveTarget?.let { clip ->
        StudioDialog("Pindah urutan clip", "Simpan posisi", { moveTarget = null }, {
            val editId = selectedEdit?.optString("id").orEmpty()
            val position = movePosition.toIntOrNull()
                ?: throw IllegalArgumentException("Posisi harus berupa angka")
            perform {
                execute("editing.clip.move", JSONObject().put("id", editId)
                    .put("track_id", moveTrackId).put("clip_id", clip.optString("id"))
                    .put("target_track_id", moveTargetTrackId).put("position", position))
                selectedEdit = execute("editing.project.get", JSONObject().put("id", editId))
            }
            moveTarget = null
        }) {
            Text("Pilih track tujuan yang kompatibel. Posisi dimulai dari 0; backend akan menolak perpindahan yang tidak cocok atau track terkunci.", color = Muted, fontSize = 12.sp)
            val compatibleTypes = when (clip.optString("clip_type")) {
                "video" -> setOf("video", "graphics")
                "audio" -> setOf("audio")
                "image" -> setOf("video", "image", "graphics")
                "text" -> setOf("text", "graphics", "captions")
                "graphic" -> setOf("video", "image", "graphics")
                else -> emptySet()
            }
            selectedEdit?.optJSONObject("data")?.optJSONArray("tracks").objects()
                .filter { it.optString("track_type") in compatibleTypes && !it.optBoolean("locked") }
                .forEach { target ->
                    TextButton(onClick = {
                        moveTargetTrackId = target.optString("id")
                        if (moveTargetTrackId != moveTrackId) movePosition = "0"
                    }) { Text(if (moveTargetTrackId == target.optString("id")) "✓ ${target.optString("name")}" else target.optString("name")) }
                }
            OutlinedTextField(movePosition, { movePosition = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Indeks posisi") }, singleLine = true)
        }
    }

    trimTarget?.let { clip ->
        StudioDialog("Trim clip", "Simpan trim", { trimTarget = null }, {
            perform {
                execute("editing.clip.trim", JSONObject().put("id", selectedEdit?.optString("id"))
                    .put("track_id", trimTrackId).put("clip_id", clip.optString("id"))
                    .put("duration_ms", trimDuration.toLongOrNull() ?: throw IllegalArgumentException("Durasi harus angka")))
                selectedEdit = execute("editing.project.get", JSONObject().put("id", selectedEdit?.optString("id")))
            }
            trimTarget = null
    }, canConfirm = (trimDuration.toLongOrNull() ?: 0L) > 0L) {
            OutlinedTextField(trimDuration, { trimDuration = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Durasi baru (milidetik)") })
        }
    }
}

@Composable
private fun StudioCard(content: @Composable ColumnScope.() -> Unit) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(10.dp),
        color = Color.White,
        border = BorderStroke(1.dp, Color(0xFFE5E9E5))
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
    }
}

@Composable
private fun StudioDialog(
    title: String,
    action: String,
    dismiss: () -> Unit,
    confirm: () -> Unit,
    secondary: (@Composable RowScope.() -> Unit)? = null,
    canConfirm: Boolean = true,
    fields: @Composable ColumnScope.() -> Unit
) {
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title, color = Ink, fontWeight = FontWeight.SemiBold) },
        text = { Column(Modifier.heightIn(max = 500.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(9.dp), content = fields) },
        confirmButton = { Row(verticalAlignment = Alignment.CenterVertically) { secondary?.invoke(this); Button(onClick = confirm, enabled = canConfirm, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(action) } } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Batal") } },
        containerColor = Color.White
    )
}

private fun JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }

private fun JSONArray?.strings(): List<String> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optString(it).takeIf { value -> value.isNotBlank() } }


private fun withoutIndex(source: JSONArray?, index: Int): JSONArray {
    val result = JSONArray()
    if (source == null) return result
    for (i in 0 until source.length()) if (i != index) result.put(source.opt(i))
    return result
}

private fun queryDisplayName(context: Context, uri: Uri): String {
    val cursor = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
    cursor?.use {
        if (it.moveToFirst()) {
            val index = it.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (index >= 0) return it.getString(index).orEmpty().ifBlank { "media.bin" }
        }
    }
    return uri.lastPathSegment?.substringAfterLast('/')?.ifBlank { "media.bin" } ?: "media.bin"
}
