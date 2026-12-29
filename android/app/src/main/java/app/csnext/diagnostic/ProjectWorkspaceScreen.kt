package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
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
import androidx.compose.ui.text.style.TextOverflow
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

private enum class Stage(val label: String) {
    AGENT("Agent"), RESEARCH("Riset"), PLAN("Rencana"), MEDIA("Media"), EDIT("Editing"), REVIEW("Review"), DELIVER("Serahkan")
}

@Composable
fun ProjectWorkspaceScreen(
    workspaceId: String,
    projectId: String,
    projectTitle: String = "Project",
    initialPrompt: String = "",
    onInitialPromptConsumed: () -> Unit = {},
    onExit: () -> Unit = {},
    modifier: Modifier = Modifier,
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
    var stage by remember(workspaceId, projectId) { mutableStateOf(Stage.AGENT) }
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
    var edits by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedEdit by remember { mutableStateOf<JSONObject?>(null) }
    var renderJobs by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var exportHistory by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var revisions by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var qcReport by remember { mutableStateOf<JSONObject?>(null) }
    var workspaceAccounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var projectAccounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }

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
    var importType by remember { mutableStateOf("video") }
    var timelinePlayheadMs by remember { mutableLongStateOf(0L) }
    var timelineZoom by remember { mutableFloatStateOf(1f) }
    var timelineSnap by remember { mutableStateOf(true) }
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
    var showContentDraft by remember { mutableStateOf(false) }
    var contentTitle by remember { mutableStateOf("") }
    var contentBody by remember { mutableStateOf("") }
    var contentType by remember { mutableStateOf("video") }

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
            try { block(); reload() } catch (e: Exception) { error = e.message ?: "Operasi gagal" } finally { loading = false }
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
        try { reload() } catch (e: Exception) { error = e.message ?: "Data Project gagal dimuat" } finally { loading = false }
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
                        "file" to "handoff.zip",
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

    Column(modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Box(
                Modifier.clip(RoundedCornerShape(50)).background(CsCardHigh).clickable { onExit() }
                    .padding(horizontal = 13.dp, vertical = 8.dp),
            ) { Text("‹", color = CsInk, fontSize = 21.sp, fontWeight = FontWeight.SemiBold) }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(projectTitle, color = CsInk, fontSize = 17.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(stage.label, color = CsAccent, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.2.sp)
            }
            if (loading) LinearProgressIndicator(Modifier.width(56.dp), color = CsAccent, trackColor = CsCardHigh)
            else CsTextAction("Segarkan", onClick = { perform { reload() } })
        }
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(7.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Stage.entries.forEach { item ->
                CsPill(item.label, selected = stage == item, onClick = { stage = item })
            }
        }
        if (error.isNotBlank()) {
            Surface(shape = RoundedCornerShape(12.dp), color = CsDanger.copy(alpha = 0.12f)) {
                Text(error, Modifier.fillMaxWidth().padding(10.dp), color = CsDanger, fontSize = 12.sp, lineHeight = 17.sp)
            }
        }
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(bottom = 18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            when (stage) {
                Stage.AGENT -> {
                    AgentChatScreen(
                        workspaceId = workspaceId,
                        projectId = projectId,
                        initialPrompt = agentPrefill,
                        onInitialPromptConsumed = { agentPrefill = ""; onInitialPromptConsumed() },
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                Stage.RESEARCH -> {
                    StageIntro("Riset dan bukti", "Telusuri sumber nyata, simpan referensi, dan lampirkan kutipan yang dapat ditinjau.")
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Klaim dan sumber", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsPrimaryButton("+ Klaim", onClick = { claimText = ""; showClaim = true })
                    }
                    CsField(searchText, { searchText = it }, "Cari sumber publik", singleLine = true)
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("wikipedia", "crossref", "openalex").forEach { provider ->
                            CsPill(provider, selected = researchProvider == provider, onClick = {
                                researchProvider = provider
                                discoveryNextOffset = 0
                                discoveryHasMore = false
                                discoveryActiveProvider = ""
                            })
                        }
                    }
                    if (researchNotice.isNotBlank()) Text(researchNotice, color = CsMuted, fontSize = 10.sp)
                    Text("Pilih klaim di bawah, lalu cari sumber. Hasil discovery belum menjadi bukti sampai sumber ditangkap dan kutipannya ditinjau.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
                    if (research.isEmpty()) CsEmptyState("Belum ada klaim riset", "Tambahkan klaim atau pertanyaan yang perlu diverifikasi.")
                    research.forEach { item ->
                        val id = item.optString("id")
                        val selected = id == selectedResearchId
                        CsCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(item.optString("claim"), Modifier.weight(1f), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 19.sp)
                                CsTextAction(if (selected) "Dipilih" else "Pilih", onClick = { selectedResearchId = id })
                            }
                            CsBadge(
                                "Penilaian: ${item.optString("verdict", "unverified")} · Review: ${item.optJSONObject("human_review")?.optString("decision") ?: "belum"}",
                                color = CsBlue,
                            )
                            val candidates = item.optJSONArray("discovery_candidates").objects()
                            candidates.forEach { candidate ->
                                Column(Modifier.fillMaxWidth().padding(top = 4.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(candidate.optString("title"), fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = CsInk)
                                    Text(candidate.optString("canonical_url"), fontSize = 10.sp, color = CsBlue, maxLines = 1)
                                    Text(candidate.optString("snippet"), fontSize = 11.sp, color = CsMuted, maxLines = 3, lineHeight = 16.sp)
                                    if (candidate.optString("candidate_state") != "promoted") {
                                        CsTextAction("Simpan sebagai referensi", onClick = {
                                            perform { execute("research.discovery.promote", JSONObject().put("id", id).put("candidate_id", candidate.optString("id"))) }
                                        })
                                    } else CsBadge("Sudah masuk referensi", color = CsSuccess)
                                }
                            }
                            val refIds = item.optJSONArray("reference_ids").strings()
                            if (refIds.isNotEmpty()) {
                                CsSectionLabel("Referensi terkait")
                                refIds.forEach { refId ->
                                    val ref = references.firstOrNull { it.optString("id") == refId }
                                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                        Text(ref?.optString("title") ?: refId, color = CsInk, fontSize = 12.sp)
                                        Text(ref?.optString("source_url").orEmpty(), fontSize = 10.sp, color = CsMuted, maxLines = 1)
                                        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                            CsTextAction("Tangkap", onClick = {
                                                perform { execute("research.capture_source", JSONObject().put("id", id).put("reference_id", refId)) }
                                            })
                                            CsTextAction("Kutip", onClick = { selectedResearchId = id; evidenceReferenceId = refId; evidenceQuote = ""; showEvidence = true })
                                            CsTextAction("Analisis kreator", onClick = { analysisReferenceId = refId; analysisText = ""; showReferenceAnalysis = true })
                                        }
                                    }
                                }
                            }
                            val evidence = item.optJSONArray("evidence").objects()
                            if (evidence.isNotEmpty()) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text("${evidence.size} kutipan bukti tersimpan", color = CsMuted, fontSize = 11.sp, modifier = Modifier.weight(1f))
                                    CsTextAction("Tinjau bukti", onClick = { selectedResearchId = id; showResearchReview = true })
                                }
                            }
                        }
                    }
                    val chosen = research.firstOrNull { it.optString("id") == selectedResearchId }
                    if (chosen != null) {
                        CsPrimaryButton(
                            "Cari sumber untuk klaim terpilih",
                            onClick = {
                                perform {
                                    val query = searchText.trim()
                                    val result = execute(
                                        "research.discovery.search",
                                        JSONObject().put("id", selectedResearchId).put("query", query)
                                            .put("provider", researchProvider).put("limit", 8).put("offset", 0)
                                    )
                                    discoveryActiveQuery = query
                                    discoveryActiveProvider = researchProvider
                                    discoveryNextOffset = result.optInt("next_offset", 0)
                                    discoveryHasMore = result.optBoolean("has_more", false)
                                    researchNotice = result.optString("notice")
                                    reload()
                                }
                            },
                            enabled = searchText.isNotBlank() && !loading,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        if (discoveryHasMore && discoveryActiveQuery == searchText.trim() && discoveryActiveProvider == researchProvider) {
                            CsGhostButton(
                                "Lanjutkan hasil berikutnya",
                                onClick = {
                                    perform {
                                        val result = execute(
                                            "research.discovery.search",
                                            JSONObject().put("id", selectedResearchId).put("query", discoveryActiveQuery)
                                                .put("provider", discoveryActiveProvider).put("limit", 8)
                                                .put("offset", discoveryNextOffset)
                                        )
                                        discoveryNextOffset = result.optInt("next_offset", 0)
                                        discoveryHasMore = result.optBoolean("has_more", false)
                                        researchNotice = result.optString("notice")
                                        reload()
                                    }
                                },
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                    }
                }

                Stage.PLAN -> {
                    StageIntro("Rencana kreatif", "Susun konsep, naskah, dan struktur konten. Format tetap bebas sesuai brief.")
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Pemeriksaan struktur", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, modifier = Modifier.weight(1f))
                        CsGhostButton("Validasi rencana", onClick = { perform { planValidation = execute("planning.validate") } }, enabled = plan != null && !loading)
                    }
                    planValidation?.let { report ->
                        val summary = report.optJSONObject("summary")
                        CsCard(containerColor = CsCard) {
                            Text("Status: ${report.optString("status")} · ${summary?.optInt("errors") ?: 0} error · ${summary?.optInt("warnings") ?: 0} peringatan", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Text(report.optString("notice"), color = CsMuted, fontSize = 10.sp)
                            report.optJSONObject("concept_review")?.let { concept ->
                                Text("Kelengkapan konsep: ${concept.optInt("coverage_percent")}% (${concept.optInt("covered_fields")}/${concept.optInt("total_fields")} elemen)", color = CsMuted, fontSize = 11.sp)
                                val missing = concept.optJSONArray("missing_fields").strings()
                                if (missing.isNotEmpty()) Text("Belum dirumuskan: ${missing.joinToString(", ")}", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONArray("findings").objects().forEach { finding ->
                                Text(
                                    "${finding.optString("severity").uppercase()} · ${finding.optString("message")}",
                                    color = if (finding.optString("severity") == "error") CsDanger else CsMuted,
                                    fontSize = 11.sp, lineHeight = 16.sp,
                                )
                            }
                            report.optJSONObject("research")?.let { researchQc ->
                                Text("RISET · ${researchQc.optInt("verified_with_current_review")} review terkini · ${researchQc.optInt("needs_review")} perlu review · ${researchQc.optInt("without_evidence")} tanpa bukti", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONObject("media_rights")?.let { mediaQc ->
                                Text("MEDIA · ${mediaQc.optInt("referenced_assets")} aset · ${mediaQc.optInt("restricted")} dibatasi · ${mediaQc.optInt("unknown_or_unresolved")} belum jelas", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONObject("captions")?.let { captionQc ->
                                Text("CAPTION · ${captionQc.optInt("cue_count")} cue · ${captionQc.optJSONArray("findings")?.length() ?: 0} temuan", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONObject("render")?.let { renderQc ->
                                val audioQc = renderQc.optJSONObject("qc") ?: JSONObject()
                                Text(
                                    "RENDER · ${if (renderQc.optBoolean("verified")) "integritas lulus" else if (renderQc.optBoolean("available")) "verifikasi gagal" else "belum dirender"} · clipping: ${if (audioQc.optBoolean("audio_clipping")) "terdeteksi" else "tidak terdeteksi / belum tersedia"}",
                                    color = CsMuted, fontSize = 10.sp, lineHeight = 15.sp,
                                )
                            }
                            report.optJSONObject("workspace_dna")?.let { dnaQc ->
                                Text("DNA · ${dnaQc.optInt("rule_count")} aturan · pemeriksaan manual wajib", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONArray("manual_checks_required").strings().forEach { check ->
                                Text("TINJAU MANUAL · ${check.replace('_', ' ')}", color = CsWarning, fontSize = 10.sp)
                            }
                        }
                    }
                    CsPrimaryButton(
                        "Kembangkan konsep dengan Agent",
                        onClick = {
                            perform {
                                val referencePacket = JSONArray().apply {
                                    references.take(20).forEach { ref ->
                                        put(
                                            JSONObject()
                                                .put("reference_id", ref.optString("id"))
                                                .put("title", ref.optString("title"))
                                                .put("source_url", ref.optString("source_url"))
                                                .put("analysis_state", "unavailable")
                                        )
                                    }
                                }
                                val instruction = "Kembangkan konsep konten secara adaptif berdasarkan brief dan DNA Workspace. Bandingkan tiga arah konsep yang benar-benar berbeda dari sisi angle, hook, janji untuk audiens, format, kekuatan bukti, orisinalitas, biaya/kelayakan produksi, dan risiko. Pilih satu arah terbaik dengan alasan yang dapat diperiksa, lalu susun treatment produksi lengkap sesuai skema JSON yang diminta prompt. Jangan mengarang hasil analisis referensi, fakta, aset, atau izin penggunaan. Pertahankan pilihan genre dan format tetap terbuka; jangan memaksakan video jika brief tidak mengharuskannya."
                                val prepared = execute(
                                    "creative.treatment.prepare",
                                    JSONObject()
                                        .put("instruction", instruction)
                                        .put("references", referencePacket)
                                        .put("research_evidence", JSONArray(research))
                                        .put(
                                            "available_assets", JSONArray(projectAssets)
                                        )
                                        .put(
                                            "constraints", JSONObject()
                                                .put("current_concept", plan?.optJSONObject("concept") ?: JSONObject())
                                                .put("target_duration_seconds", plan?.optJSONObject("concept")?.optInt("duration_seconds") ?: 0)
                                        )
                                )
                                agentPrefill = prepared.optString("prompt")
                                require(agentPrefill.isNotBlank()) { "Prompt pengembangan konsep tidak tersedia." }
                                stage = Stage.AGENT
                            }
                        },
                        enabled = !loading,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text("Agent membandingkan arah konsep memakai DNA, brief, referensi, riset, dan aset. Hasilnya tetap perlu ditinjau dan disimpan.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)

                    val concept = plan?.optJSONObject("concept") ?: JSONObject()
                    CsCard {
                        CsSectionLabel("Konsep")
                        Text(concept.optString("angle").ifBlank { "Konsep belum disusun" }, color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, lineHeight = 20.sp)
                        listOf(
                            "Hook" to concept.optString("hook"),
                            "Audiens" to concept.optString("audience"),
                            "Janji" to concept.optString("promise"),
                            "Format" to concept.optString("format"),
                            "Pembeda" to concept.optString("differentiator"),
                            "Struktur" to concept.optString("structure"),
                        ).forEach { (label, value) ->
                            Text("$label: ${value.ifBlank { "—" }}", color = CsMuted, fontSize = 12.sp, lineHeight = 17.sp)
                        }
                        CsTextAction("Edit konsep", onClick = {
                            conceptAngle = concept.optString("angle"); conceptHook = concept.optString("hook")
                            conceptAudience = concept.optString("audience"); conceptPromise = concept.optString("promise")
                            conceptFormat = concept.optString("format")
                            conceptDuration = concept.optString("duration_seconds").takeUnless { it == "null" || it == "0" }.orEmpty()
                            conceptDifferentiator = concept.optString("differentiator")
                            conceptStructure = concept.optString("structure")
                            showConcept = true
                        })
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Kandidat konsep", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsTextAction("Impor hasil Agent", onClick = { editingConceptCandidateId = ""; conceptJsonDraft = ""; showConceptImport = true })
                    }
                    Text("Bandingkan arah berdasarkan alasan, format, durasi, struktur, kebutuhan media, dan risiko.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
                    if (conceptCandidates.isEmpty()) {
                        Text("Belum ada kandidat konsep tersimpan. Kirim hasil JSON terstruktur Agent melalui Impor hasil Agent.", color = CsMuted, fontSize = 12.sp)
                    }
                    conceptCandidates.forEach { candidate ->
                        val candidateData = candidate.optJSONObject("data") ?: JSONObject()
                        val treatment = candidateData.optJSONObject("custom_fields")?.optJSONObject("creative_treatment") ?: JSONObject()
                        val candidateStatus = candidate.optString("status", "draft")
                        CsCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(candidate.optString("title", "Kandidat konsep"), Modifier.weight(1f), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                                CsBadge(candidateStatus, color = if (candidateStatus == "selected") CsAccent else CsBlue)
                            }
                            Text("Format: ${treatment.optString("format").ifBlank { candidateData.optString("format", "—") }} · Jenis: ${treatment.optString("content_type", "—")}", color = CsMuted, fontSize = 11.sp)
                            Text(treatment.optString("creative_rationale").ifBlank { candidateData.optString("angle", "Alasan kreatif belum tersedia.") }, color = CsCream, fontSize = 12.sp, lineHeight = 17.sp, maxLines = 4, overflow = TextOverflow.Ellipsis)
                            Text("Durasi: ${treatment.opt("planned_duration_seconds") ?: "—"} detik · Scene/beat: ${treatment.optJSONArray("scenes")?.length() ?: 0}", color = CsMuted, fontSize = 10.sp)
                            Text("Pendekatan: ${treatment.optString("creative_approach").ifBlank { "—" }}", color = CsMuted, fontSize = 11.sp, maxLines = 3, lineHeight = 16.sp)
                            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                if (candidateStatus != "selected" && candidateStatus != "rejected") {
                                    CsTextAction("Pilih", onClick = {
                                        perform { execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "selected")) }
                                    }, enabled = !loading)
                                }
                                if (candidateStatus == "selected") {
                                    CsTextAction("Batalkan pilihan", onClick = {
                                        perform { execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "draft")) }
                                    }, enabled = !loading)
                                }
                                if (candidateStatus == "draft") {
                                    CsTextAction("Tolak", onClick = {
                                        perform { execute("artifact.transition", JSONObject().put("id", candidate.optString("id")).put("status", "rejected")) }
                                    }, enabled = !loading)
                                }
                                if (candidateStatus != "rejected" && treatment.length() > 0) {
                                    CsTextAction("Revisi JSON", onClick = {
                                        editingConceptCandidateId = candidate.optString("id")
                                        conceptJsonDraft = treatment.toString(2)
                                        showConceptImport = true
                                    })
                                }
                            }
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Script", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsTextAction("+ Bagian", onClick = { scriptEditIndex = -1; scriptLabel = ""; scriptText = ""; scriptNotes = ""; showScript = true })
                    }
                    (plan?.optJSONArray("script").objects() ?: emptyList()).forEachIndexed { index, part ->
                        CsCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(part.optString("label", "Bagian ${index + 1}"), Modifier.weight(1f), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                CsTextAction("Edit", onClick = {
                                    scriptEditIndex = index; scriptLabel = part.optString("label")
                                    scriptText = part.optString("text"); scriptNotes = part.optString("notes"); showScript = true
                                })
                                CsTextAction("Hapus", onClick = {
                                    perform {
                                        execute(
                                            "planning.save",
                                            JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                                                .put("script", withoutIndex(plan?.optJSONArray("script"), index))
                                                .put("scenes", plan?.optJSONArray("scenes") ?: JSONArray())
                                        )
                                    }
                                })
                            }
                            Text(part.optString("text"), color = CsMuted, fontSize = 12.sp, lineHeight = 17.sp, maxLines = 5, overflow = TextOverflow.Ellipsis)
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Scene plan", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsTextAction("+ Scene", onClick = { sceneEditIndex = -1; sceneTitle = ""; sceneNarration = ""; sceneVisual = ""; sceneDuration = "5"; sceneRequirement = ""; showScene = true })
                    }
                    (plan?.optJSONArray("scenes").objects() ?: emptyList()).forEachIndexed { index, scene ->
                        CsCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Scene ${index + 1} · ${scene.optString("title")}", Modifier.weight(1f), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                CsTextAction("Edit", onClick = {
                                    sceneEditIndex = index; sceneTitle = scene.optString("title")
                                    sceneNarration = scene.optString("narration"); sceneVisual = scene.optString("visual_direction")
                                    sceneDuration = scene.optString("duration_seconds", "5")
                                    sceneRequirement = scene.optJSONArray("media_requirements")?.optJSONObject(0)?.optString("description").orEmpty()
                                    showScene = true
                                })
                                CsTextAction("Hapus", onClick = {
                                    perform {
                                        execute(
                                            "planning.save",
                                            JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                                                .put("script", plan?.optJSONArray("script") ?: JSONArray())
                                                .put("scenes", withoutIndex(plan?.optJSONArray("scenes"), index))
                                        )
                                    }
                                })
                            }
                            Text("${scene.optString("duration_seconds")} detik · ${scene.optString("visual_direction")}", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
                            Text(scene.optString("narration"), color = CsCream, fontSize = 12.sp, lineHeight = 17.sp)
                        }
                    }
                    CsPrimaryButton(
                        "Simpan Planning",
                        onClick = {
                            perform {
                                val p = plan ?: JSONObject()
                                val c = p.optJSONObject("concept") ?: JSONObject()
                                execute(
                                    "planning.save",
                                    JSONObject().put("concept", c)
                                        .put("script", p.optJSONArray("script") ?: JSONArray())
                                        .put("scenes", p.optJSONArray("scenes") ?: JSONArray())
                                )
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text("Revisi Planning: ${plan?.optInt("revision", 0) ?: 0}", color = CsMuted, fontSize = 11.sp)
                }

                Stage.MEDIA -> {
                    StageIntro("Media", "Impor, kelola, dan periksa hak pakai aset Workspace.")
                    CsField(mediaFilter, { mediaFilter = it }, "Cari aset berdasarkan nama, tipe, atau status hak", singleLine = true)
                    val collectionTags = workspaceAssets.flatMap { it.optJSONArray("tags").strings() }.distinctBy { it.lowercase() }.sortedBy { it.lowercase() }
                    if (collectionTags.isNotEmpty()) {
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            CsPill("Semua", selected = mediaCollectionFilter.isBlank(), onClick = { mediaCollectionFilter = "" })
                            collectionTags.forEach { tag ->
                                CsPill(tag, selected = mediaCollectionFilter.equals(tag, true), onClick = {
                                    mediaCollectionFilter = if (mediaCollectionFilter.equals(tag, true)) "" else tag
                                })
                            }
                        }
                    }
                    if (pendingMediaImportPath.isNotBlank()) {
                        CsCard(containerColor = CsCardHigh) {
                            CsSectionLabel("Impor tertunda")
                            Text("${pendingMediaImportTitle} · ${pendingMediaImportType} · ${File(pendingMediaImportPath).length() / 1024} KB", color = CsCream, fontSize = 12.sp)
                            Text("File staging dipertahankan agar pengiriman dapat dicoba kembali setelah koneksi atau runtime pulih.", color = CsMuted, fontSize = 10.sp, lineHeight = 15.sp)
                            CsPrimaryButton(
                                "Lanjutkan impor",
                                onClick = {
                                    perform {
                                        val staged = File(pendingMediaImportPath)
                                        require(staged.isFile && staged.length() > 0L) { "File staging impor tidak ditemukan; pilih ulang file sumber." }
                                        withContext(Dispatchers.IO) {
                                            client.uploadWorkspaceMedia(workspaceId, pendingMediaImportTitle, pendingMediaImportType, staged)
                                        }
                                        staged.delete()
                                        mediaImportPrefs.edit().clear().apply()
                                        pendingMediaImportPath = ""
                                        pendingMediaImportTitle = ""
                                    }
                                },
                                enabled = !loading,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                    }
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("video", "image", "audio", "document").forEach { type ->
                            CsPill("+ Impor $type", onClick = {
                                importType = type
                                picker.launch(arrayOf(
                                    when (type) { "video" -> "video/*"; "image" -> "image/*"; "audio" -> "audio/*"; else -> "*/*" }
                                ))
                            })
                        }
                    }
                    if (workspaceAssets.isEmpty()) CsEmptyState("Belum ada aset media", "Impor file dari perangkat. File disimpan di library privat Workspace.")
                    workspaceAssets.filter { asset ->
                        val query = mediaFilter.trim().lowercase()
                        val matchesText = query.isBlank() || listOf(asset.optString("title"), asset.optString("asset_type"), asset.optString("mime_type"), asset.optString("rights_state")).any { it.lowercase().contains(query) }
                        val matchesCollection = mediaCollectionFilter.isBlank() || asset.optJSONArray("tags").strings().any { it.equals(mediaCollectionFilter, true) }
                        matchesText && matchesCollection
                    }.sortedBy { it.optString("title").lowercase() }.forEach { asset ->
                        CsCard {
                            Text(asset.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                            Text("${asset.optString("asset_type")} · ${asset.optString("mime_type")} · ${asset.optLong("size_bytes") / 1024} KB", color = CsMuted, fontSize = 11.sp)
                            val tags = asset.optJSONArray("tags").strings()
                            if (tags.isNotEmpty()) Text("Koleksi: ${tags.joinToString(" · ")}", color = CsMuted, fontSize = 10.sp)
                            val dimensions = if (asset.optInt("width") > 0 && asset.optInt("height") > 0) "${asset.optInt("width")}×${asset.optInt("height")}" else "dimensi belum tersedia"
                            val duration = if (asset.optLong("duration_ms") > 0L) " · ${asset.optLong("duration_ms") / 1000.0}s" else ""
                            Text("$dimensions$duration · SHA-256 ${asset.optString("sha256").take(12)}…", color = CsMuted, fontSize = 10.sp)
                            CsBadge(
                                "Hak pakai: ${asset.optString("rights_state", "unknown")}",
                                color = if (asset.optString("rights_state") == "verified") CsSuccess else CsWarning,
                            )
                            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                                CsTextAction("Preview", onClick = { perform { openWorkspaceAssetPreview(context, client, workspaceId, asset, false) } }, enabled = !loading)
                                if (asset.optString("thumbnail_state") == "available") {
                                    CsTextAction("Thumbnail", onClick = { perform { openWorkspaceAssetPreview(context, client, workspaceId, asset, true) } }, enabled = !loading)
                                }
                                CsTextAction("Review hak", onClick = {
                                    rightsAsset = asset; rightsDecision = "unknown"; rightsLicense = ""
                                    rightsUrl = ""; rightsSource = ""; rightsAttribution = ""; rightsEvidence = ""
                                })
                                CsTextAction("Koleksi", onClick = {
                                    mediaTagAsset = asset
                                    mediaTagsDraft = asset.optJSONArray("tags").strings().joinToString(", ")
                                    showMediaTags = true
                                })
                                val linked = projectAssets.any { it.optString("id") == asset.optString("id") }
                                if (!linked) {
                                    CsTextAction("Tautkan ke Project", onClick = { perform { execute("project.media.link", JSONObject().put("id", asset.optString("id"))) } })
                                } else CsBadge("Tertaut", color = CsSuccess)
                            }
                        }
                    }
                    if (projectAssets.isNotEmpty()) {
                        CsSectionLabel("Aset pada Project ini")
                        projectAssets.forEach { asset ->
                            Text("• ${asset.optString("title")} · ${asset.optString("asset_type")} · ${asset.optString("rights_state", "unknown")}", fontSize = 12.sp, color = CsMuted)
                        }
                    }
                }

                Stage.EDIT -> {
                    StageIntro("Editing", "Bangun timeline dari scene plan, tambahkan media, lalu render.")
                    CsPrimaryButton(
                        "Bangun timeline dari Scene Plan",
                        onClick = { perform { execute("editing.project.from_scene_plan", JSONObject().put("title", "Edit · $projectTitle")) } },
                        enabled = (plan?.optJSONArray("scenes")?.length() ?: 0) > 0 && !loading,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    edits.forEach { edit ->
                        val active = selectedEdit?.optString("id") == edit.optString("id")
                        CsCard(onClick = {
                            selectedEdit = edit
                            perform { selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id"))) }
                        }) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(edit.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                                    Text("Revisi ${edit.optInt("revision")} · ${edit.optJSONObject("data")?.optString("deliverable_type").orEmpty()}", color = CsMuted, fontSize = 11.sp)
                                }
                                CsBadge(if (active) "Terbuka" else "Buka", color = if (active) CsAccent else CsBlue)
                            }
                        }
                    }
                    val edit = selectedEdit
                    if (edit != null) {
                        val data = edit.optJSONObject("data") ?: JSONObject()
                        val tracks = data.optJSONArray("tracks").objects()
                        val timelineDurationMs = data.optLong("duration_ms").coerceAtLeast(1L)
                        val safePlayheadMs = timelinePlayheadMs.coerceIn(0L, timelineDurationMs)
                        CsCard(containerColor = CsCard) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    CsSectionLabel("Timeline")
                                    Text("${timelineDurationMs / 1000.0}s · playhead ${"%.2f".format(safePlayheadMs / 1000.0)}s", color = CsCream, fontSize = 13.sp)
                                }
                                CsPill(if (timelineSnap) "Snap 100ms" else "Snap off", selected = timelineSnap, onClick = { timelineSnap = !timelineSnap })
                            }
                            Slider(
                                value = safePlayheadMs.toFloat(),
                                onValueChange = { value ->
                                    val raw = value.toLong()
                                    timelinePlayheadMs = if (timelineSnap) ((raw + 50L) / 100L) * 100L else raw
                                },
                                valueRange = 0f..timelineDurationMs.toFloat(),
                                colors = SliderDefaults.colors(thumbColor = CsAccent, activeTrackColor = CsAccent, inactiveTrackColor = CsStroke),
                            )
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Zoom ${timelineZoom.toInt()}×", color = CsMuted, fontSize = 11.sp, modifier = Modifier.weight(1f))
                                Slider(
                                    value = timelineZoom,
                                    onValueChange = { timelineZoom = it },
                                    valueRange = 1f..4f,
                                    steps = 2,
                                    modifier = Modifier.width(130.dp),
                                    colors = SliderDefaults.colors(thumbColor = CsAccent, activeTrackColor = CsAccent, inactiveTrackColor = CsStroke),
                                )
                            }
                        }
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("video", "audio", "image", "text", "graphics", "captions").forEach { type ->
                                CsPill("+ $type", onClick = {
                                    perform {
                                        execute(
                                            "editing.track.add",
                                            JSONObject().put("id", edit.optString("id"))
                                                .put("name", type.replaceFirstChar { it.uppercase() }).put("track_type", type)
                                        )
                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                    }
                                })
                            }
                        }
                        tracks.forEach { track ->
                            CsCard(containerColor = CsCard) {
                                CsSectionLabel("Track · ${track.optString("name")} · ${track.optString("track_type")}")
                                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
                                    track.optJSONArray("clips").objects().sortedBy { it.optLong("start_ms") }.forEach { clip ->
                                        val offsetWidth = (clip.optLong("start_ms") / 1000f * 44f * timelineZoom).coerceIn(0f, 800f)
                                        val clipWidth = (clip.optLong("duration_ms") / 1000f * 44f * timelineZoom).coerceIn(54f, 600f)
                                        val active = clip.optLong("start_ms") <= safePlayheadMs && safePlayheadMs < clip.optLong("start_ms") + clip.optLong("duration_ms")
                                        Spacer(Modifier.width(offsetWidth.dp))
                                        Surface(
                                            modifier = Modifier.width(clipWidth.dp).height(38.dp),
                                            shape = RoundedCornerShape(9.dp),
                                            color = if (active) CsAccent else CsCardHigh,
                                            border = BorderStroke(1.dp, if (active) CsAccent else CsStroke),
                                        ) {
                                            Box(contentAlignment = Alignment.CenterStart, modifier = Modifier.padding(horizontal = 7.dp)) {
                                                Text(
                                                    clip.optString("title").ifBlank { clip.optString("clip_type") },
                                                    color = if (active) CsAccentInk else CsCream,
                                                    fontSize = 9.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                                )
                                            }
                                        }
                                    }
                                }
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text("${track.optString("name")} · ${track.optString("track_type")}", color = CsInk, fontSize = 12.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                                    CsTextAction(if (track.optBoolean("muted")) "Unmute" else "Mute", onClick = {
                                        perform {
                                            execute(
                                                "editing.track.update",
                                                JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("muted", !track.optBoolean("muted"))
                                            )
                                            selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                        }
                                    })
                                    CsTextAction(if (track.optBoolean("locked")) "Unlock" else "Lock", onClick = {
                                        perform {
                                            execute(
                                                "editing.track.update",
                                                JSONObject().put("id", edit.optString("id"))
                                                    .put("track_id", track.optString("id")).put("locked", !track.optBoolean("locked"))
                                            )
                                            selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                        }
                                    })
                                }
                                track.optJSONArray("clips").objects().forEach { clip ->
                                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Column(Modifier.weight(1f)) {
                                                Text(clip.optString("title").ifBlank { clip.optString("clip_type") }, color = CsInk, fontSize = 12.sp)
                                                Text("${clip.optLong("start_ms") / 1000.0}s · ${clip.optLong("duration_ms") / 1000.0}s", color = CsMuted, fontSize = 10.sp)
                                            }
                                            CsTextAction("Hapus", onClick = { removeTarget = clip; removeTrackId = track.optString("id") })
                                        }
                                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                                            CsTextAction("Trim", onClick = {
                                                trimTarget = clip; trimTrackId = track.optString("id")
                                                trimDuration = clip.optString("duration_ms")
                                            })
                                            CsTextAction("Pindah", onClick = {
                                                moveTarget = clip
                                                moveTrackId = track.optString("id")
                                                moveTargetTrackId = track.optString("id")
                                                movePosition = track.optJSONArray("clips").objects().indexOfFirst { it.optString("id") == clip.optString("id") }.coerceAtLeast(0).toString()
                                            })
                                            CsTextAction("Split", onClick = {
                                                perform {
                                                    val splitAt = clip.optLong("start_ms") + clip.optLong("duration_ms") / 2
                                                    execute(
                                                        "editing.clip.split",
                                                        JSONObject().put("id", edit.optString("id"))
                                                            .put("track_id", track.optString("id")).put("clip_id", clip.optString("id")).put("at_ms", splitAt)
                                                    )
                                                    selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                }
                                            })
                                            if (clip.optString("clip_type") in setOf("video", "image", "graphic")) {
                                                val transitionIn = clip.optJSONObject("transition_in")
                                                val transitionOut = clip.optJSONObject("transition_out")
                                                val transitionDuration = minOf(500L, clip.optLong("duration_ms")).coerceAtLeast(1L).toInt()
                                                CsTextAction(if (transitionIn == null) "Transisi masuk" else "Hapus masuk", onClick = {
                                                    perform {
                                                        val value = if (transitionIn == null) JSONObject().put("type", "fade").put("duration_ms", transitionDuration) else JSONObject.NULL
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("transition_in", value)
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                                CsTextAction(if (transitionOut == null) "Transisi keluar" else "Hapus keluar", onClick = {
                                                    perform {
                                                        val value = if (transitionOut == null) JSONObject().put("type", "fade").put("duration_ms", transitionDuration) else JSONObject.NULL
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("transition_out", value)
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                            }
                                            if (clip.optString("clip_type") in setOf("audio", "video")) {
                                                val props = clip.optJSONObject("properties")
                                                val fadeIn = props?.optLong("fade_in_ms", 0L) ?: 0L
                                                val fadeOut = props?.optLong("fade_out_ms", 0L) ?: 0L
                                                val gain = clip.optJSONObject("properties")?.optDouble("gain_db", 0.0) ?: 0.0
                                                CsTextAction(if (fadeIn > 0L) "Hapus fade-in" else "Fade-in", onClick = {
                                                    perform {
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("fade_in_ms", if (fadeIn > 0L) 0 else minOf(500L, clip.optLong("duration_ms") / 2).toInt())
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                                CsTextAction(if (fadeOut > 0L) "Hapus fade-out" else "Fade-out", onClick = {
                                                    perform {
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("fade_out_ms", if (fadeOut > 0L) 0 else minOf(500L, clip.optLong("duration_ms") / 2).toInt())
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                                CsTextAction("Gain +3", onClick = {
                                                    perform {
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("gain_db", (gain + 3.0).coerceIn(-60.0, 24.0))
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                                CsTextAction("Gain -3", onClick = {
                                                    perform {
                                                        execute(
                                                            "editing.clip.update",
                                                            JSONObject().put("id", edit.optString("id"))
                                                                .put("track_id", track.optString("id")).put("clip_id", clip.optString("id"))
                                                                .put("gain_db", (gain - 3.0).coerceIn(-60.0, 24.0))
                                                        )
                                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    }
                                                })
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        if (projectAssets.isNotEmpty()) {
                            CsSectionLabel("Tambahkan aset tertaut")
                            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                projectAssets.forEach { asset ->
                                    val type = asset.optString("asset_type")
                                    if (type in setOf("video", "image", "audio")) {
                                        CsPill("+ ${asset.optString("title")}", onClick = {
                                            perform {
                                                var fresh = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                val currentTracks = fresh.optJSONObject("data")?.optJSONArray("tracks").objects()
                                                val expectedTrack = if (type == "audio") "audio" else if (type == "image") "image" else "video"
                                                var track = currentTracks.firstOrNull { it.optString("track_type") == expectedTrack }
                                                if (track == null) {
                                                    val made = execute(
                                                        "editing.track.add",
                                                        JSONObject().put("id", edit.optString("id"))
                                                            .put("name", expectedTrack.replaceFirstChar { it.uppercase() }).put("track_type", expectedTrack)
                                                    )
                                                    track = made.optJSONObject("track") ?: made
                                                    fresh = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                                    track = fresh.optJSONObject("data")?.optJSONArray("tracks").objects()
                                                        .firstOrNull { it.optString("id") == track?.optString("id") } ?: track
                                                }
                                                val clips = track?.optJSONArray("clips").objects() ?: emptyList()
                                                val start = clips.maxOfOrNull { it.optLong("start_ms") + it.optLong("duration_ms") } ?: 0L
                                                execute(
                                                    "editing.clip.add",
                                                    JSONObject().put("id", edit.optString("id")).put("track_id", track?.optString("id"))
                                                        .put("clip_type", type).put("asset_id", asset.optString("id"))
                                                        .put("title", asset.optString("title"))
                                                        .put("start_ms", start).put("duration_ms", 5000)
                                                )
                                                selectedEdit = execute("editing.project.get", JSONObject().put("id", edit.optString("id")))
                                            }
                                        })
                                    }
                                }
                            }
                        }
                        CsGhostButton(
                            "Buat preview draft 5 detik",
                            onClick = {
                                perform {
                                    execute(
                                        "render.queue.submit",
                                        JSONObject().put("job_kind", "timeline").put("edit_project_id", edit.optString("id"))
                                            .put("preview", true).put("preview_duration_ms", 5000)
                                            .put("title", "Preview ${edit.optString("title")}")
                                    )
                                }
                            },
                            enabled = !loading,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        CsPrimaryButton(
                            "Masukkan ke antrean render final",
                            onClick = {
                                perform {
                                    execute(
                                        "render.queue.submit",
                                        JSONObject().put("job_kind", "timeline").put("edit_project_id", edit.optString("id"))
                                            .put("title", "Render ${edit.optString("title")}")
                                    )
                                }
                            },
                            enabled = !loading,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }

                Stage.REVIEW -> {
                    StageIntro("Review dan QC", "Periksa temuan, status render, dan setujui konten secara manual.")
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("QC terpadu", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsGhostButton("Jalankan QC", onClick = {
                            perform {
                                val args = JSONObject()
                                selectedEdit?.let { args.put("edit_project_id", it.optString("id")) }
                                qcReport = execute("qc.report", args)
                            }
                        }, enabled = !loading)
                    }
                    qcReport?.let { report ->
                        val summary = report.optJSONObject("summary")
                        CsCard(containerColor = CsCard) {
                            Text("Status: ${report.optString("status")} · ${summary?.optInt("errors") ?: 0} error · ${summary?.optInt("warnings") ?: 0} peringatan", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            report.optJSONObject("concept_review")?.let { concept ->
                                Text("Kelengkapan konsep: ${concept.optInt("coverage_percent")}% (${concept.optInt("covered_fields")}/${concept.optInt("total_fields")} elemen)", color = CsMuted, fontSize = 11.sp)
                                val missing = concept.optJSONArray("missing_fields").strings()
                                if (missing.isNotEmpty()) Text("Belum dirumuskan: ${missing.joinToString(", ")}", color = CsMuted, fontSize = 10.sp)
                            }
                            report.optJSONArray("findings").objects().forEach { finding ->
                                Text(
                                    "${finding.optString("severity").uppercase()} · ${finding.optString("message")}",
                                    color = if (finding.optString("severity") == "error") CsDanger else CsMuted,
                                    fontSize = 11.sp, lineHeight = 16.sp,
                                )
                            }
                        }
                    }
                    Text("Status approved hanya dicatat setelah keputusan manual. Render/QC tidak otomatis menerbitkan konten.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)

                    CsSectionLabel("Antrean render")
                    if (renderJobs.isEmpty()) Text("Belum ada job render. Kirim render dari tahap Editing.", color = CsMuted, fontSize = 12.sp)
                    renderJobs.forEach { job ->
                        CsCard(containerColor = CsCard) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(job.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp, modifier = Modifier.weight(1f))
                                CsBadge(job.optString("status"), color = if (job.optString("status") == "completed") CsSuccess else CsBlue)
                            }
                            Text("Percobaan ${job.optInt("attempt")}", color = CsMuted, fontSize = 11.sp)
                            val qc = job.optJSONObject("qc")
                            if (qc != null) {
                                val dimensions = if (qc.optInt("width") > 0 && qc.optInt("height") > 0) "${qc.optInt("width")}×${qc.optInt("height")}" else "dimensi tidak tersedia"
                                val duration = qc.optDouble("duration_seconds", 0.0)
                                val peak = qc.opt("audio_peak_dbfs")?.toString()?.takeUnless { it == "null" } ?: "n/a"
                                Text("QC ${if (qc.optBoolean("passed")) "LULUS" else "GAGAL"} · $dimensions · ${"%.1f".format(java.util.Locale.ROOT, duration)}s", fontSize = 10.sp, color = if (qc.optBoolean("passed")) CsSuccess else CsDanger)
                                Text("Video: ${qc.optString("video_codec", "n/a")} · Audio: ${qc.optString("audio_codec", "n/a")} · Peak: $peak dBFS · Clipping: ${if (qc.optBoolean("audio_clipping")) "YA" else "tidak terdeteksi"}", fontSize = 10.sp, color = CsMuted, lineHeight = 15.sp)
                                Text("Stream: ${qc.optInt("stream_count")} · Clip: ${qc.optInt("clip_count")} · Transisi: ${qc.optInt("transition_count")}", fontSize = 10.sp, color = CsMuted)
                            }
                            if (job.optString("status") in setOf("queued", "running", "cancelling")) {
                                CsTextAction("Batalkan", onClick = { perform { execute("render.queue.cancel", JSONObject().put("id", job.optString("id"))) } })
                            }
                            if (job.optString("status") in setOf("failed", "cancelled", "interrupted")) {
                                CsTextAction("Coba lagi", onClick = { perform { execute("render.queue.retry", JSONObject().put("id", job.optString("id"))) } })
                            }
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Draft konten", color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                        CsTextAction("+ Draft", onClick = { contentTitle = ""; contentBody = ""; contentType = "video"; showContentDraft = true })
                    }
                    if (contents.isEmpty()) Text("Belum ada draft konten.", color = CsMuted, fontSize = 12.sp)
                    contents.forEach { content ->
                        CsCard(containerColor = CsCard) {
                            Text(content.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Text("${content.optString("content_type")} · ${content.optString("status")}", color = CsMuted, fontSize = 11.sp)
                            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                                if (content.optString("status") in setOf("draft", "idea")) {
                                    CsTextAction("Kirim ke review", onClick = {
                                        perform { execute("content.update", JSONObject().put("id", content.optString("id")).put("status", "in_review")) }
                                    })
                                }
                                if (content.optString("status") == "in_review") {
                                    CsTextAction("Setujui", onClick = {
                                        perform {
                                            val qcArgs = JSONObject()
                                            selectedEdit?.let { qcArgs.put("edit_project_id", it.optString("id")) }
                                            val report = execute("qc.report", qcArgs)
                                            qcReport = report
                                            val errors = report.optJSONObject("summary")?.optInt("errors") ?: 0
                                            require(errors == 0) { "Persetujuan ditahan: QC terpadu menemukan $errors error. Perbaiki temuan sebelum menyetujui." }
                                            execute("content.update", JSONObject().put("id", content.optString("id")).put("status", "approved"))
                                        }
                                    })
                                }
                                if (content.optString("status") == "approved") CsBadge("Disetujui", color = CsSuccess)
                            }
                        }
                    }

                    if (selectedEdit != null) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CsSectionLabel("Riwayat revisi editing")
                            Spacer(Modifier.weight(1f))
                            CsTextAction("Muat riwayat", onClick = {
                                perform {
                                    val result = execute("editing.revisions.list", JSONObject().put("id", selectedEdit!!.optString("id")))
                                    revisions = result.optJSONArray("revisions").objects()
                                }
                            })
                        }
                        revisions.forEach { rev ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Revisi ${rev.optInt("revision")}", color = CsCream, modifier = Modifier.weight(1f), fontSize = 12.sp)
                                CsTextAction("Pulihkan", onClick = {
                                    perform {
                                        execute("editing.revision.restore", JSONObject().put("id", selectedEdit!!.optString("id")).put("revision", rev.optInt("revision")))
                                        selectedEdit = execute("editing.project.get", JSONObject().put("id", selectedEdit!!.optString("id")))
                                    }
                                })
                            }
                        }
                    }
                }

                Stage.DELIVER -> {
                    StageIntro("Serahkan", "Siapkan paket ZIP untuk unggah manual. CS tidak menerbitkan konten ke platform.")
                    val approvedContent = contents.filter { it.optString("status") == "approved" }
                    if (approvedContent.isEmpty()) {
                        CsEmptyState("Belum ada konten disetujui", "Selesaikan Review dan setujui konten terlebih dahulu.")
                    } else {
                        CsSectionLabel("Pilih konten")
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            approvedContent.forEach { content ->
                                CsPill(
                                    content.optString("title").ifBlank { "Tanpa judul" },
                                    selected = deliveryContentId == content.optString("id"),
                                    onClick = { deliveryContentId = content.optString("id"); handoffId = ""; handoffResult = null },
                                )
                            }
                        }
                        CsField(deliveryPlatform, { deliveryPlatform = it }, "Platform tujuan", singleLine = true)
                        CsField(deliveryFormat, { deliveryFormat = it }, "Format / variant (opsional)", singleLine = true)
                        CsSectionLabel("Akun Workspace")
                        if (workspaceAccounts.isEmpty()) Text("Tambahkan akun di Pustaka sebelum membuat handoff.", color = CsMuted, fontSize = 11.sp)
                        workspaceAccounts.forEach { account ->
                            val accountId = account.optString("id")
                            val linked = projectAccounts.any { it.optJSONObject("account")?.optString("id") == accountId }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text(account.optString("display_name"), fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = CsInk)
                                    Text("${account.optString("platform")} · ${account.optString("handle")}", fontSize = 10.sp, color = CsMuted)
                                }
                                if (!linked) {
                                    CsTextAction("Tautkan", onClick = { perform { execute("project.account.link", JSONObject().put("id", accountId)) } })
                                } else {
                                    CsPill(
                                        if (deliveryAccountId == accountId) "Dipilih" else "Pilih",
                                        selected = deliveryAccountId == accountId,
                                        onClick = {
                                            deliveryAccountId = accountId
                                            deliveryPlatform = account.optString("platform")
                                            handoffId = ""
                                            handoffResult = null
                                        },
                                    )
                                }
                            }
                        }
                        CsPrimaryButton(
                            "Buat dan verifikasi paket",
                            onClick = {
                                perform {
                                    val result = execute(
                                        "publication.export_handoff",
                                        JSONObject().put("id", deliveryContentId).put("platform", deliveryPlatform.trim())
                                            .put("account_id", deliveryAccountId).put("format", deliveryFormat.trim())
                                    )
                                    handoffId = result.optString("id")
                                    handoffResult = execute("export.verify_handoff", JSONObject().put("id", handoffId))
                                    deliveryNotice = if (handoffResult?.optBoolean("verified") == true) "Paket dibuat dan checksum berhasil diverifikasi." else "Paket dibuat, tetapi verifikasi belum berhasil."
                                }
                            },
                            enabled = deliveryContentId.isNotBlank() && deliveryPlatform.isNotBlank() && deliveryAccountId.isNotBlank() && !loading,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (handoffId.isNotBlank()) {
                        CsCard(containerColor = CsCardHigh) {
                            CsSectionLabel("Paket siap")
                            Text("ID: $handoffId", color = CsMuted, fontSize = 10.sp)
                            CsBadge(
                                "Verifikasi: ${if (handoffResult?.optBoolean("verified") == true) "Lulus" else "Belum lulus"}",
                                color = if (handoffResult?.optBoolean("verified") == true) CsSuccess else CsWarning,
                            )
                            val warnings = handoffResult?.optJSONArray("warnings").strings()
                            if (warnings.isNotEmpty()) Text("Catatan: ${warnings.joinToString()}", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
                            CsPrimaryButton(
                                "Simpan ZIP ke perangkat",
                                onClick = { exportPicker.launch("CS-next-handoff.zip") },
                                enabled = handoffResult?.optBoolean("verified") == true && !loading,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                    }
                    if (deliveryNotice.isNotBlank()) Text(deliveryNotice, color = CsCream, fontSize = 12.sp, lineHeight = 17.sp)

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CsSectionLabel("Riwayat ekspor")
                        Spacer(Modifier.weight(1f))
                        CsTextAction("Muat ulang", onClick = {
                            perform { execute("export.history.list").also { exportHistory = it.optJSONArray("exports").objects() } }
                        })
                    }
                    if (exportHistory.isEmpty()) Text("Belum ada hasil ekspor tersimpan.", color = CsMuted, fontSize = 11.sp)
                    exportHistory.forEach { export ->
                        CsCard(containerColor = CsCard) {
                            Text(export.optString("kind").removePrefix("csnext_").replace('_', ' ').uppercase(), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 11.sp)
                            Text("${export.optString("created_at")} · ${export.optInt("file_count")} file", color = CsMuted, fontSize = 10.sp)
                            export.optJSONArray("files").objects().forEach { file ->
                                Text("${file.optString("name")} · ${file.optLong("size_bytes") / 1024} KB · SHA ${file.optString("sha256").take(14)}…", color = CsMuted, fontSize = 10.sp, lineHeight = 15.sp)
                            }
                            CsTextAction("Verifikasi integritas", onClick = {
                                perform {
                                    val action = when (export.optString("kind")) {
                                        "csnext_text_export" -> "export.verify"
                                        "csnext_archive_export" -> "export.verify_archive"
                                        "csnext_handoff_export" -> "export.verify_handoff"
                                        else -> throw IllegalArgumentException("Jenis export tidak dikenal; verifikasi manual diperlukan.")
                                    }
                                    val verified = execute(action, JSONObject().put("id", export.optString("id")))
                                    require(verified.optBoolean("verified")) { "Verifikasi ekspor gagal; jangan gunakan file ini." }
                                }
                            }, enabled = !loading)
                        }
                    }
                }
            }
        }
    }

    if (showClaim) CsDialog(
        "Klaim riset", "Simpan klaim", { showClaim = false },
        {
            perform { execute("research.create", JSONObject().put("claim", claimText.trim()).put("verdict", "unverified")) }
            showClaim = false
        },
        canConfirm = claimText.isNotBlank(),
    ) {
        CsField(claimText, { claimText = it }, "Pernyataan yang perlu diteliti", minLines = 3)
        Text("Klaim baru disimpan sebagai belum terverifikasi. Tambahkan sumber dan bukti sebelum menyatakan fakta didukung.", color = CsMuted, fontSize = 11.sp)
    }

    if (showContentDraft) CsDialog(
        "Draft konten", "Simpan draft", { showContentDraft = false },
        {
            perform {
                execute(
                    "content.create",
                    JSONObject().put("title", contentTitle.trim()).put("content_type", contentType.trim())
                        .put("body", contentBody).put("language", "id").put("status", "draft")
                )
            }
            showContentDraft = false
        },
        canConfirm = contentTitle.isNotBlank(),
    ) {
        CsField(contentTitle, { contentTitle = it }, "Judul konten")
        CsField(contentType, { contentType = it }, "Jenis (video, article, social_post, dll.)")
        CsField(contentBody, { contentBody = it }, "Isi draft", minLines = 4)
    }

    if (showReferenceAnalysis) CsDialog(
        "Analisis referensi kreator", "Analisis teks", { showReferenceAnalysis = false },
        {
            perform {
                val result = execute(
                    "reference.analyze_text",
                    JSONObject().put("id", analysisReferenceId).put("text", analysisText.trim()).put("transcript_supplied", true)
                )
                referenceAnalysisPrompt = result.optString("analysis_prompt")
            }
            showReferenceAnalysis = false
        },
        canConfirm = analysisText.isNotBlank(),
    ) {
        Text("Tempel transkrip, caption, atau catatan observasi. Engine menyimpan sinyal struktur dan menyiapkan prompt untuk Agent.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        CsField(analysisText, { analysisText = it }, "Transkrip / teks referensi", minLines = 6)
    }

    if (referenceAnalysisPrompt.isNotBlank()) CsDialog(
        "Prompt analisis siap", "Tutup", { referenceAnalysisPrompt = "" }, { referenceAnalysisPrompt = "" },
    ) {
        Text("Prompt siap diteruskan ke Agent. Hasil analisis AI belum diklaim selesai sampai Agent mengembalikan hasil nyata.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        Text(referenceAnalysisPrompt.take(4000), fontSize = 10.sp, color = CsCream, lineHeight = 15.sp)
        CsTextAction("Kirim prompt ke Agent", onClick = {
            agentPrefill = referenceAnalysisPrompt
            referenceAnalysisPrompt = ""
            stage = Stage.AGENT
        })
    }

    if (showMediaTags) CsDialog(
        "Kelola koleksi media", "Simpan tag",
        { showMediaTags = false; mediaTagAsset = null },
        {
            val tags = JSONArray().apply {
                mediaTagsDraft.split(",").map { it.trim() }.filter { it.isNotBlank() }.distinctBy { it.lowercase() }.forEach { put(it) }
            }
            perform {
                execute(
                    "workspace_media.tags.update",
                    JSONObject().put("id", mediaTagAsset?.optString("id").orEmpty()).put("tags", tags)
                )
            }
            showMediaTags = false
            mediaTagAsset = null
        },
        canConfirm = mediaTagAsset != null,
    ) {
        Text("Pisahkan beberapa tag dengan koma. Tag yang sama menjadi satu koleksi yang dapat difilter di seluruh Workspace.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        CsField(mediaTagsDraft, { mediaTagsDraft = it }, "Nama koleksi / tag", minLines = 2, singleLine = false)
    }

    if (showEvidence) CsDialog(
        "Tambah kutipan bukti", "Simpan kutipan", { showEvidence = false },
        {
            perform {
                execute(
                    "research.evidence.add",
                    JSONObject().put("id", selectedResearchId).put("reference_id", evidenceReferenceId)
                        .put("quote", evidenceQuote.trim()).put("relation", "supports")
                )
            }
            showEvidence = false
        },
        canConfirm = evidenceQuote.isNotBlank(),
    ) {
        Text("Kutipan harus cocok persis dengan teks sumber yang sudah ditangkap.", color = CsMuted, fontSize = 11.sp)
        CsField(evidenceQuote, { evidenceQuote = it }, "Kutipan sumber", minLines = 4)
    }

    if (showResearchReview) CsDialog(
        "Review bukti", "Terima bukti", { showResearchReview = false },
        {
            perform {
                execute(
                    "research.evidence.review",
                    JSONObject().put("id", selectedResearchId).put("reviewer", reviewer)
                        .put("decision", "accepted").put("notes", reviewNotes)
                )
            }
            showResearchReview = false
        },
        secondary = {
            CsTextAction("Perlu revisi", onClick = {
                perform {
                    execute(
                        "research.evidence.review",
                        JSONObject().put("id", selectedResearchId).put("reviewer", reviewer)
                            .put("decision", "needs_revision").put("notes", reviewNotes)
                    )
                }
                showResearchReview = false
            })
            CsTextAction("Tolak", onClick = {
                perform {
                    execute(
                        "research.evidence.review",
                        JSONObject().put("id", selectedResearchId).put("reviewer", reviewer)
                            .put("decision", "rejected").put("notes", reviewNotes)
                    )
                }
                showResearchReview = false
            })
        },
    ) {
        CsField(reviewer, { reviewer = it }, "Peninjau")
        CsField(reviewNotes, { reviewNotes = it }, "Catatan review", minLines = 2, singleLine = false)
    }

    if (showConceptImport) CsDialog(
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
        canConfirm = conceptJsonDraft.isNotBlank(),
    ) {
        Text("Masukkan JSON lengkap dari Agent. Validasi struktur dilakukan sebelum kandidat dibuat atau revisi disimpan; hasil validasi tidak menjamin fakta atau kualitas kreatif.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        CsField(conceptJsonDraft, { conceptJsonDraft = it }, "Creative treatment JSON", minLines = 10, maxLines = 18, singleLine = false)
    }

    if (showConcept) CsDialog(
        "Edit konsep", "Simpan konsep", { showConcept = false },
        {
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
                execute(
                    "planning.save",
                    JSONObject().put("concept", concept)
                        .put("script", plan?.optJSONArray("script") ?: JSONArray())
                        .put("scenes", plan?.optJSONArray("scenes") ?: JSONArray())
                )
            }
            showConcept = false
        },
        canConfirm = conceptAngle.isNotBlank(),
    ) {
        CsField(conceptAngle, { conceptAngle = it }, "Sudut pandang utama", minLines = 2)
        CsField(conceptHook, { conceptHook = it }, "Hook")
        CsField(conceptAudience, { conceptAudience = it }, "Audiens")
        CsField(conceptPromise, { conceptPromise = it }, "Janji konten")
        CsField(conceptFormat, { conceptFormat = it }, "Format / medium")
        CsField(conceptDifferentiator, { conceptDifferentiator = it }, "Pembeda / nilai orisinal", minLines = 2)
        CsField(conceptStructure, { conceptStructure = it }, "Struktur / alur", minLines = 2)
        CsField(conceptDuration, { conceptDuration = it }, "Durasi target (detik)")
    }

    if (showScript) CsDialog(
        "Bagian script", if (scriptEditIndex >= 0) "Simpan bagian" else "Tambah bagian", { showScript = false },
        {
            perform {
                val rows = JSONArray((plan?.optJSONArray("script") ?: JSONArray()).toString())
                val part = JSONObject().put("label", scriptLabel.ifBlank { "Bagian " + (rows.length() + 1) })
                    .put("text", scriptText.trim()).put("notes", scriptNotes.trim())
                if (scriptEditIndex >= 0 && scriptEditIndex < rows.length()) rows.put(scriptEditIndex, part) else rows.put(part)
                val c = plan?.optJSONObject("concept") ?: JSONObject()
                execute(
                    "planning.save",
                    JSONObject().put("concept", c).put("script", rows)
                        .put("scenes", plan?.optJSONArray("scenes") ?: JSONArray())
                )
            }
            showScript = false
        },
        canConfirm = scriptText.isNotBlank(),
    ) {
        CsField(scriptLabel, { scriptLabel = it }, "Nama bagian")
        CsField(scriptText, { scriptText = it }, "Narasi / dialog", minLines = 5)
        CsField(scriptNotes, { scriptNotes = it }, "Catatan produksi")
    }

    if (showScene) CsDialog(
        if (sceneEditIndex >= 0) "Edit scene" else "Tambah scene",
        if (sceneEditIndex >= 0) "Simpan scene" else "Tambah scene",
        { showScene = false },
        {
            perform {
                val rows = JSONArray((plan?.optJSONArray("scenes") ?: JSONArray()).toString())
                val existing = if (sceneEditIndex >= 0 && sceneEditIndex < rows.length()) rows.optJSONObject(sceneEditIndex) else null
                val scene = existing?.let { JSONObject(it.toString()) } ?: JSONObject()
                    .put("reference_ids", JSONArray()).put("research_ids", JSONArray()).put("asset_ids", JSONArray())
                scene.put("title", sceneTitle.trim()).put("narration", sceneNarration.trim())
                    .put("visual_direction", sceneVisual.trim()).put("duration_seconds", sceneDuration.toIntOrNull() ?: 5)
                if (sceneRequirement.isNotBlank()) {
                    scene.put("media_requirements", JSONArray().put(JSONObject().put("media_type", "video").put("description", sceneRequirement.trim()).put("search_query", sceneRequirement.trim())))
                } else scene.remove("media_requirements")
                if (existing != null) rows.put(sceneEditIndex, scene) else rows.put(scene)
                execute(
                    "planning.save",
                    JSONObject().put("concept", plan?.optJSONObject("concept") ?: JSONObject().put("angle", "Konsep awal"))
                        .put("script", plan?.optJSONArray("script") ?: JSONArray()).put("scenes", rows)
                )
            }
            showScene = false
        },
        canConfirm = sceneTitle.isNotBlank() && (sceneDuration.toIntOrNull() ?: 0) > 0,
    ) {
        CsField(sceneTitle, { sceneTitle = it }, "Judul scene")
        CsField(sceneDuration, { sceneDuration = it }, "Durasi (detik)")
        CsField(sceneNarration, { sceneNarration = it }, "Narasi", minLines = 2)
        CsField(sceneVisual, { sceneVisual = it }, "Arahan visual", minLines = 2)
        CsField(sceneRequirement, { sceneRequirement = it }, "Kebutuhan media (opsional)")
    }

    rightsAsset?.let { asset ->
        CsDialog(
            "Review hak penggunaan", "Simpan review", { rightsAsset = null },
            {
                perform {
                    val review = JSONObject().put("id", asset.optString("id")).put("reviewer", reviewer)
                        .put("decision", rightsDecision).put("license", rightsLicense).put("license_url", rightsUrl)
                        .put("source_url", rightsSource).put("attribution", rightsAttribution).put("evidence", rightsEvidence)
                    if (rightsCommercial != "unknown") review.put("commercial_use", rightsCommercial == "yes")
                    if (rightsModification != "unknown") review.put("modification_allowed", rightsModification == "yes")
                    execute("workspace_media.rights.review", review)
                }
                rightsAsset = null
            },
        ) {
            Text("Pilih verified hanya jika lisensi dan bukti penggunaan sudah diperiksa.", color = CsMuted, fontSize = 11.sp)
            CsField(reviewer, { reviewer = it }, "Peninjau")
            CsField(rightsLicense, { rightsLicense = it }, "Lisensi")
            CsField(rightsUrl, { rightsUrl = it }, "URL lisensi")
            CsField(rightsSource, { rightsSource = it }, "URL sumber media")
            CsField(rightsAttribution, { rightsAttribution = it }, "Atribusi")
            CsField(rightsEvidence, { rightsEvidence = it }, "Bukti lisensi / izin", minLines = 2)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Penggunaan komersial", Modifier.weight(1f), fontSize = 12.sp, color = CsMuted)
                listOf("unknown", "yes", "no").forEach { value ->
                    CsPill(value, selected = rightsCommercial == value, onClick = { rightsCommercial = value })
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Boleh dimodifikasi", Modifier.weight(1f), fontSize = 12.sp, color = CsMuted)
                listOf("unknown", "yes", "no").forEach { value ->
                    CsPill(value, selected = rightsModification == value, onClick = { rightsModification = value })
                }
            }
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("unknown", "verified", "partially_verified", "restricted", "not_permitted").forEach { value ->
                    CsPill(value, selected = rightsDecision == value, onClick = { rightsDecision = value })
                }
            }
        }
    }

    removeTarget?.let { clip ->
        CsDialog(
            "Hapus clip", "Hapus clip", { removeTarget = null },
            {
                val editId = selectedEdit?.optString("id").orEmpty()
                perform {
                    execute("editing.clip.remove", JSONObject().put("id", editId).put("track_id", removeTrackId).put("clip_id", clip.optString("id")))
                    selectedEdit = execute("editing.project.get", JSONObject().put("id", editId))
                }
                removeTarget = null
            },
        ) {
            Text("Clip dilepas dari timeline. File media asli tidak dihapus.", color = CsMuted, fontSize = 12.sp)
            Text(clip.optString("title").ifBlank { clip.optString("clip_type") }, color = CsInk, fontWeight = FontWeight.SemiBold)
        }
    }

    moveTarget?.let { clip ->
        CsDialog(
            "Pindah urutan clip", "Simpan posisi", { moveTarget = null },
            {
                val editId = selectedEdit?.optString("id").orEmpty()
                val position = movePosition.toIntOrNull() ?: throw IllegalArgumentException("Posisi harus berupa angka")
                perform {
                    execute(
                        "editing.clip.move",
                        JSONObject().put("id", editId)
                            .put("track_id", moveTrackId).put("clip_id", clip.optString("id"))
                            .put("target_track_id", moveTargetTrackId).put("position", position)
                    )
                    selectedEdit = execute("editing.project.get", JSONObject().put("id", editId))
                }
                moveTarget = null
            },
        ) {
            Text("Pilih track tujuan yang kompatibel. Posisi dimulai dari 0; backend menolak perpindahan yang tidak cocok atau track terkunci.", color = CsMuted, fontSize = 12.sp, lineHeight = 17.sp)
            val compatibleTypes = when (clip.optString("clip_type")) {
                "video" -> setOf("video", "graphics")
                "audio" -> setOf("audio")
                "image" -> setOf("video", "image", "graphics")
                "text" -> setOf("text", "graphics", "captions")
                "graphic" -> setOf("video", "image", "graphics")
                else -> emptySet()
            }
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                selectedEdit?.optJSONObject("data")?.optJSONArray("tracks").objects()
                    .filter { it.optString("track_type") in compatibleTypes && !it.optBoolean("locked") }
                    .forEach { target ->
                        CsPill(target.optString("name"), selected = moveTargetTrackId == target.optString("id"), onClick = {
                            moveTargetTrackId = target.optString("id")
                            if (moveTargetTrackId != moveTrackId) movePosition = "0"
                        })
                    }
            }
            CsField(movePosition, { movePosition = it }, "Indeks posisi", singleLine = true)
        }
    }

    trimTarget?.let { clip ->
        CsDialog(
            "Trim clip", "Simpan trim", { trimTarget = null },
            {
                perform {
                    execute(
                        "editing.clip.trim",
                        JSONObject().put("id", selectedEdit?.optString("id"))
                            .put("track_id", trimTrackId).put("clip_id", clip.optString("id"))
                            .put("duration_ms", trimDuration.toLongOrNull() ?: throw IllegalArgumentException("Durasi harus angka"))
                    )
                    selectedEdit = execute("editing.project.get", JSONObject().put("id", selectedEdit?.optString("id")))
                }
                trimTarget = null
            },
            canConfirm = (trimDuration.toLongOrNull() ?: 0L) > 0L,
        ) {
            CsField(trimDuration, { trimDuration = it }, "Durasi baru (milidetik)")
        }
    }
}

@Composable
private fun StageIntro(title: String, body: String) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text(title, color = CsInk, fontSize = 20.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp)
        Text(body, color = CsMuted, fontSize = 12.sp, lineHeight = 17.sp)
    }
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
