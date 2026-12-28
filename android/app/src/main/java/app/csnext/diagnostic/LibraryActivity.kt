package app.csnext.diagnostic

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.URLEncoder

/**
 * Product screens for the read-only Gallery index, persistent Jobs and the
 * Project/Workspace Media libraries. All data comes from the authenticated
 * loopback Bridge; Gallery remains an index, not proof that media was rendered.
 */
class LibraryActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val url = prefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        val token = prefs.getString("bridge_token", "").orEmpty()
        val studioPrefs = getSharedPreferences("studio-settings", MODE_PRIVATE)
        val workspaceId = intent.getStringExtra("workspace_id").orEmpty()
            .ifBlank { studioPrefs.getString("workspace_id", "").orEmpty() }
        val projectId = intent.getStringExtra("project_id").orEmpty()
            .ifBlank { studioPrefs.getString("project_id", "").orEmpty() }
        val workspaceName = intent.getStringExtra("workspace_name").orEmpty()
        val projectTitle = intent.getStringExtra("project_title").orEmpty()
        if (workspaceId.isNotBlank() && projectId.isNotBlank()) {
            studioPrefs.edit()
                .putString("workspace_id", workspaceId)
                .putString("project_id", projectId)
                .apply()
        }
        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = Color(0xFF202020),
                    onPrimary = Color(0xFFFFFFFF),
                    secondary = Color(0xFF686868),
                    background = Color(0xFFF7F7F5),
                    surface = Color(0xFFFFFFFF),
                    onSurface = Color(0xFF202020),
                    onBackground = Color(0xFF171717)
                )
            ) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    LibraryScreen(url, token, workspaceId, projectId, workspaceName, projectTitle)
                }
            }
        }
    }
}

private data class ListRow(val id: String, val title: String, val subtitle: String, val kind: String = "")

private fun readGalleryItems(source: JSONArray?): List<ListRow> {
    val rows = mutableListOf<ListRow>()
    if (source != null) for (i in 0 until source.length()) {
        val o = source.optJSONObject(i) ?: continue
        val type = o.optString("resource_type")
        val state = if (type == "content") o.optString("status") else o.optString("asset_type")
        rows.add(ListRow(o.optString("resource_id"), o.optString("title").ifBlank { "Tanpa judul" }, "$type · $state"))
    }
    return rows
}

private fun readAssetRows(source: JSONArray?): List<ListRow> {
    val rows = mutableListOf<ListRow>()
    if (source != null) for (i in 0 until source.length()) {
        val o = source.optJSONObject(i) ?: continue
        rows.add(ListRow(
            o.optString("id"),
            o.optString("title").ifBlank { o.optString("file_name") },
            "${o.optString("asset_type")} · ${o.optLong("size_bytes")} bytes · ${o.optString("source_scope", "project")}",
            o.optString("asset_type")
        ))
    }
    return rows
}

private fun clipFitsTrack(clipType: String, trackType: String): Boolean = when (trackType) {
    "video" -> clipType in setOf("video", "image", "graphic")
    "audio" -> clipType == "audio"
    "image" -> clipType in setOf("image", "graphic")
    "text", "captions" -> clipType == "text"
    "graphics" -> clipType in setOf("graphic", "image", "text")
    else -> false
}

@Composable
private fun LibraryScreen(url: String, token: String, workspaceId: String, projectId: String, workspaceName: String, projectTitle: String) {
    var status by remember { mutableStateOf("Pilih muat data di bawah.") }
    var loading by remember { mutableStateOf(false) }
    var activeLibraryTab by remember { mutableStateOf("Gallery") }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val settings = context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE)
    val outputAssetKey = "edit_output_asset_id_$projectId"
    val outputMimeKey = "edit_output_mime_$projectId"

    var galleryQuery by remember { mutableStateOf("") }
    var galleryFilter by remember { mutableStateOf("all") }
    val galleryItems = remember { mutableStateListOf<ListRow>() }
    val jobItems = remember { mutableStateListOf<ListRow>() }
    var jobDetail by remember { mutableStateOf("") }
    val projectMedia = remember { mutableStateListOf<ListRow>() }
    val libraryMedia = remember { mutableStateListOf<ListRow>() }
    var rightsTarget by remember { mutableStateOf<ListRow?>(null) }
    var rightsDecision by remember { mutableStateOf("partially_verified") }
    var rightsLicense by remember { mutableStateOf("") }
    var rightsAttribution by remember { mutableStateOf("") }
    var rightsEvidence by remember { mutableStateOf("") }
    var rightsReviewer by remember { mutableStateOf("Studio user") }
    var rightsStatus by remember { mutableStateOf("") }
    var renderTarget by remember { mutableStateOf<ListRow?>(null) }
    var renderWidth by remember { mutableStateOf("") }
    var renderHeight by remember { mutableStateOf("") }
    var renderStart by remember { mutableStateOf("") }
    var renderDuration by remember { mutableStateOf("") }
    var renderX by remember { mutableStateOf("") }
    var renderY by remember { mutableStateOf("") }
    var renderMode by remember { mutableStateOf("trim") }
    var renderSpeed by remember { mutableStateOf("") }
    var renderStatus by remember { mutableStateOf("") }
    var rendering by remember { mutableStateOf(false) }
    val editProjects = remember { mutableStateListOf<JSONObject>() }
    val editRevisions = remember { mutableStateListOf<JSONObject>() }
    var editAsset by remember { mutableStateOf<ListRow?>(null) }
    var editTitle by remember { mutableStateOf("Edit Project") }
    var editDuration by remember { mutableStateOf("5") }
    var selectedEditId by remember { mutableStateOf(settings.getString("edit_project_id", "").orEmpty()) }
    var editRecoveryChecked by remember { mutableStateOf(false) }
    var editSummary by remember { mutableStateOf("") }
    var editRendering by remember { mutableStateOf(false) }
    var editRenderStatus by remember { mutableStateOf("") }
    var editTimeline by remember { mutableStateOf<JSONObject?>(null) }
    var editSelectedTrackId by remember { mutableStateOf("") }
    var editSelectedClipId by remember { mutableStateOf("") }
    var editSelectedClipType by remember { mutableStateOf("") }
    var editSplitAt by remember { mutableStateOf("") }
    var editTrimDuration by remember { mutableStateOf("") }
    var editClipGain by remember { mutableStateOf("") }
    var editClipFadeIn by remember { mutableStateOf("") }
    var editClipFadeOut by remember { mutableStateOf("") }
    var editNewTrackType by remember { mutableStateOf("audio") }
    var editBuildSummary by remember { mutableStateOf("") }
    var editBuildHistory by remember { mutableStateOf("") }
    var editOutputAssetId by remember { mutableStateOf(settings.getString(outputAssetKey, "").orEmpty()) }
    var editOutputMime by remember { mutableStateOf(settings.getString(outputMimeKey, "").orEmpty()) }
    var editOutputStatus by remember { mutableStateOf("") }
    var editOutputOpening by remember { mutableStateOf(false) }
    var editOverlayStart by remember { mutableStateOf("") }
    var editOverlayDuration by remember { mutableStateOf("") }
    var editOverlayScale by remember { mutableStateOf("") }
    var editOverlayX by remember { mutableStateOf("") }
    var editOverlayY by remember { mutableStateOf("") }
    var editOverlayOpacity by remember { mutableStateOf("") }
    var editTextContent by remember { mutableStateOf("") }
    var editTextStart by remember { mutableStateOf("") }
    var editTextDuration by remember { mutableStateOf("") }
    var editTextFontSize by remember { mutableStateOf("") }
    var editTextColor by remember { mutableStateOf("") }
    var editTextX by remember { mutableStateOf("") }
    var editTextY by remember { mutableStateOf("") }
    var editTextOpacity by remember { mutableStateOf("") }
    var editTransitionType by remember { mutableStateOf("fade") }
    var editTransitionDuration by remember { mutableStateOf("") }
    var editKeyframeProperty by remember { mutableStateOf("x") }
    var editKeyframeTime by remember { mutableStateOf("") }
    var editKeyframeValue by remember { mutableStateOf("") }
    var editKeyframeInterpolation by remember { mutableStateOf("linear") }
    var editLoudnessTarget by remember { mutableStateOf("") }
    var editAdaptivePlan by remember { mutableStateOf<JSONObject?>(null) }
    var editAdaptiveSummary by remember { mutableStateOf("") }
    var editVariantDestination by remember { mutableStateOf("youtube_shorts") }
    val editVariants = remember { mutableStateListOf<JSONObject>() }
    var editVariantSummary by remember { mutableStateOf("") }
    val editQueueJobs = remember { mutableStateListOf<JSONObject>() }
    var editQueueStatus by remember { mutableStateOf("") }
    var editCaptionStatus by remember { mutableStateOf("") }
    var editCaptionExporting by remember { mutableStateOf(false) }

    val performanceAccounts = remember { mutableStateListOf<ListRow>() }
    var selectedPerformanceAccount by remember { mutableStateOf<ListRow?>(null) }
    var performanceStart by remember { mutableStateOf("") }
    var performanceEnd by remember { mutableStateOf("") }
    var performanceViews by remember { mutableStateOf("") }
    var performanceReach by remember { mutableStateOf("") }
    var performanceLikes by remember { mutableStateOf("") }
    var performanceComments by remember { mutableStateOf("") }
    var performanceShares by remember { mutableStateOf("") }
    var performanceSaves by remember { mutableStateOf("") }
    var performanceSummary by remember { mutableStateOf("") }

    fun client(): CsBridgeClient = CsBridgeClient(url, token)
    fun rememberEditProject(id: String) {
        selectedEditId = id
        settings.edit().putString("edit_project_id", id).apply()
    }
    fun runAsync(
        description: String,
        fetch: suspend (CsBridgeClient) -> Pair<String, () -> Unit>,
    ) {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            status = "Workspace atau Project belum dipilih."
            return
        }
        scope.launch {
            loading = true
            status = description
            try {
                val (message, apply) = withContext(Dispatchers.IO) { fetch(client()) }
                apply()
                status = message
            } catch (e: Exception) {
                status = "Gagal: ${e.message ?: e.javaClass.simpleName}"
            } finally { loading = false }
        }
    }
    fun loadGallery() = runAsync("Memuat Gallery…") { c ->
        val payload = JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
            .put("search", galleryQuery.trim())
        if (galleryFilter != "all") payload.put("item_type", galleryFilter)
        val rows = readGalleryItems(c.execute("gallery.list", payload).optJSONArray("items"))
        "${rows.size} item Gallery. Gallery adalah indeks, bukan bukti render/ekspor." to {
            galleryItems.clear(); galleryItems.addAll(rows)
        }
    }
    fun loadJobs() = runAsync("Memuat Jobs…") { c ->
        val jobs = c.execute("job.list", JSONObject().put("workspace_id", workspaceId).put("project_id", projectId))
            .optJSONArray("jobs")
        val rows = mutableListOf<ListRow>()
        if (jobs != null) for (i in 0 until jobs.length()) {
            val o = jobs.optJSONObject(i) ?: continue
            rows.add(ListRow(o.optString("id"), o.optString("title").ifBlank { o.optString("type") },
                "${o.optString("type")} · ${o.optString("status")}"))
        }
        "${rows.size} Job tersimpan." to {
            jobItems.clear(); jobItems.addAll(rows); jobDetail = ""
        }
    }
    fun openJob(job: ListRow) = runAsync("Memuat detail Job…") { c ->
        val data = c.execute("job.get", JSONObject().put("workspace_id", workspaceId)
            .put("project_id", projectId).put("id", job.id))
        val detail = buildString {
            appendLine("Job: ${data.optString("title").ifBlank { data.optString("type") }}")
            appendLine("Status: ${data.optString("status")}")
            appendLine("Tipe: ${data.optString("type")}")
            if (data.optString("error").isNotBlank()) appendLine("Error: ${data.optString("error")}")
            val outputs = data.optJSONArray("outputs")
            if (outputs != null && outputs.length() > 0) appendLine("Output: ${outputs.length()} asset tertaut")
        }.trim()
        "Detail Job dimuat." to { jobDetail = detail }
    }
    fun loadMedia() = runAsync("Memuat Media Project…") { c ->
        val rows = readAssetRows(c.execute("media.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
        "${rows.size} Media tertaut ke Project." to { projectMedia.clear(); projectMedia.addAll(rows) }
    }
    fun loadEditTimeline(id: String) = runAsync("Memuat timeline…") { c ->
        val record = c.execute("editing.project.get", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
        "Timeline dimuat." to {
            rememberEditProject(id)
            editTimeline = JSONObject(record.toString())
            editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
            editRevisions.clear()
        }
    }
    fun loadEditProjects() = runAsync("Memuat Edit Project…") { c ->
        val source = c.execute("editing.project.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
        val rows = mutableListOf<JSONObject>()
        if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
        "${rows.size} Edit Project." to {
            editProjects.clear(); editProjects.addAll(rows)
            val saved = selectedEditId
            if (!editRecoveryChecked && saved.isNotBlank()) {
                editRecoveryChecked = true
                if (rows.any { it.optString("id") == saved }) {
                    loadEditTimeline(saved)
                } else {
                    selectedEditId = ""
                    settings.edit().remove("edit_project_id").apply()
                }
            }
        }
    }
    fun createEditProject() {
        val asset = editAsset
        val seconds = editDuration.toDoubleOrNull()
        if (asset == null || asset.kind !in setOf("video", "image", "audio")) {
            editSummary = "Pilih media video, gambar, atau audio dari Media Project."
            return
        }
        if (seconds == null || !seconds.isFinite() || seconds <= 0.0 || seconds > 86400.0) {
            editSummary = "Durasi clip harus lebih dari 0 dan maksimal 86.400 detik."
            return
        }
        val type = asset.kind
        val clip = JSONObject().put("clip_type", type).put("asset_id", asset.id)
            .put("title", asset.title).put("start_ms", 0).put("duration_ms", (seconds * 1000).toLong())
            .put("source_in_ms", 0)
        val track = JSONObject().put("name", "Track 1").put("track_type", type)
            .put("clips", JSONArray().put(clip))
        runAsync("Membuat Edit Project…") { c ->
            val created = c.execute("editing.project.create", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("title", editTitle.trim().ifBlank { "Edit Project" })
                .put("data", JSONObject().put("deliverable_type", type).put("tracks", JSONArray().put(track))))
            val source = c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
            val rows = mutableListOf<JSONObject>()
            if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
            "Edit Project tersimpan. Data timeline belum dirender." to {
                editProjects.clear(); editProjects.addAll(rows)
                rememberEditProject(created.optString("id"))
                editTimeline = null
                editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
                editSummary = "Tersimpan · 1 track · 1 clip · revisi 1. Belum ada preview/render."
            }
        }
    }
    fun appendEditClip(editId: String) {
        val asset = editAsset
        val seconds = editDuration.toDoubleOrNull()
        if (asset == null || asset.kind !in setOf("video", "image", "audio") ||
            seconds == null || !seconds.isFinite() || seconds <= 0.0 || seconds > 86400.0) {
            editSummary = "Pilih media yang didukung dan isi durasi clip yang valid."
            return
        }
        runAsync("Menambahkan clip ke timeline…") { c ->
            val record = c.execute("editing.project.get", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId).put("id", editId))
            val data = record.optJSONObject("data") ?: throw IllegalStateException("Data timeline tidak ditemukan.")
            val deliverable = data.optString("deliverable_type", "video")
            if ((deliverable == "audio" && asset.kind != "audio") ||
                (deliverable == "image" && asset.kind != "image")) {
                throw IllegalArgumentException("Jenis media tidak cocok dengan deliverable Edit Project.")
            }
            val tracks = data.optJSONArray("tracks") ?: JSONArray()
            val trackType = if (asset.kind == "audio") "audio" else if (deliverable == "image") "image" else "video"
            var target: JSONObject? = null
            var targetIndex = -1
            var nextStart = 0L
            for (index in 0 until tracks.length()) {
                val track = tracks.optJSONObject(index) ?: continue
                if (track.optString("track_type") == trackType) {
                    target = track
                    targetIndex = index
                    val clips = track.optJSONArray("clips") ?: JSONArray()
                    for (clipIndex in 0 until clips.length()) {
                        val clip = clips.optJSONObject(clipIndex) ?: continue
                        nextStart = maxOf(nextStart, clip.optLong("start_ms") + clip.optLong("duration_ms"))
                    }
                    break
                }
            }
            val clip = JSONObject().put("clip_type", asset.kind).put("asset_id", asset.id)
                .put("title", asset.title).put("start_ms", nextStart)
                .put("duration_ms", (seconds * 1000.0).toLong()).put("source_in_ms", 0)
            if (target == null) {
                val track = JSONObject().put("name", if (trackType == "audio") "Audio" else "Visual")
                    .put("track_type", trackType).put("order", tracks.length())
                    .put("clips", JSONArray().put(clip))
                tracks.put(track)
            } else {
                target.put("clips", (target.optJSONArray("clips") ?: JSONArray()).put(clip))
                tracks.put(targetIndex, target)
            }
            data.put("tracks", tracks)
            val updated = c.execute("editing.project.update", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("id", editId).put("data", data))
            val source = c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
            val rows = mutableListOf<JSONObject>()
            if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
            "Clip ditambahkan sebagai revisi ${updated.optInt("revision")}." to {
                editProjects.clear(); editProjects.addAll(rows)
                editSummary = "Clip ditambahkan pada posisi ${nextStart} ms. Tersimpan sebagai revisi ${updated.optInt("revision")}; belum dirender."
                editRevisions.clear(); editTimeline = null
                editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
            }
        }
    }

    fun compareEditRevision(id: String, from: Int, to: Int) = runAsync("Membandingkan revisi…") { c ->
        val diff = c.execute("editing.revisions.compare", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)
            .put("id", id).put("from_revision", from).put("to_revision", to))
        val totals = diff.optJSONObject("totals") ?: JSONObject()
        val duration = diff.optJSONObject("duration") ?: JSONObject()
        val text = if (!diff.optBoolean("changed")) "Tidak ada perubahan antara revisi $from dan $to."
            else "Revisi $from → $to: +${totals.optInt("clips_added")} clip, -${totals.optInt("clips_removed")} clip, " +
                "${totals.optInt("clips_changed")} clip berubah · track +${totals.optInt("tracks_added")}/" +
                "-${totals.optInt("tracks_removed")}/${totals.optInt("tracks_changed")} berubah · " +
                "setelan ${totals.optInt("settings_changed")} berubah · durasi ${duration.optLong("delta_ms")} ms."
        text to { editSummary = text }
    }
    fun loadEditRevisions(id: String) = runAsync("Memuat riwayat revisi…") { c ->
        val source = c.execute("editing.revisions.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id)).optJSONArray("revisions")
        val rows = mutableListOf<JSONObject>()
        if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
        "Riwayat revisi dimuat." to {
            rememberEditProject(id)
            editRevisions.clear(); editRevisions.addAll(rows)
        }
    }
    fun restoreEditRevision(id: String, revision: Int) = runAsync("Memulihkan revisi…") { c ->
        val restored = c.execute("editing.revision.restore", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id).put("revision", revision))
        val source = c.execute("editing.project.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
        val rows = mutableListOf<JSONObject>()
        if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
        "Revisi dipulihkan sebagai revisi ${restored.optInt("revision")}." to {
            editProjects.clear(); editProjects.addAll(rows); editRevisions.clear()
            editTimeline = null
            editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
            editSummary = "Revisi ${revision} dipulihkan."
        }
    }

    fun runEditOp(description: String, action: String, payload: JSONObject, describe: (JSONObject) -> String) {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editSummary = "Workspace atau Project belum dipilih."
            return
        }
        scope.launch {
            loading = true
            status = description
            try {
                val (message, apply) = withContext(Dispatchers.IO) {
                    val c = client()
                    val updated = c.execute(action, payload
                        .put("workspace_id", workspaceId).put("project_id", projectId))
                    val source = c.execute("editing.project.list", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
                    val rows = mutableListOf<JSONObject>()
                    if (source != null) for (i in 0 until source.length()) {
                        source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
                    }
                    val done: () -> Unit = {
                        editProjects.clear(); editProjects.addAll(rows)
                        rememberEditProject(updated.optString("id"))
                        editTimeline = JSONObject(updated.toString())
                        editRevisions.clear()
                    }
                    "${describe(updated)} · revisi ${updated.optInt("revision")}" to done
                }
                apply()
                editSummary = message
            } catch (e: Exception) {
                editSummary = "Gagal: ${e.message ?: e.javaClass.simpleName}"
            } finally { loading = false }
        }
    }
    fun updateEditTrackField(trackId: String, field: String, value: Boolean) = runEditOp(
        "Memperbarui track…", "editing.track.update",
        JSONObject().put("id", selectedEditId).put("track_id", trackId).put(field, value),
    ) {
        "Track diperbarui: $field=${if (value) "ya" else "tidak"}"
    }
    fun addEditTrack() = runEditOp(
        "Menambah track kosong…", "editing.track.add",
        JSONObject().put("id", selectedEditId).put("track_type", editNewTrackType),
    ) {
        "Track kosong ${editNewTrackType} ditambahkan."
    }
    fun splitEditClip() {
        val atSeconds = editSplitAt.trim().toDoubleOrNull()
        if (atSeconds == null || !atSeconds.isFinite() || atSeconds <= 0.0) {
            editSummary = "Isi posisi split (detik dari awal clip) lebih dari 0."
            return
        }
        val atMs = (atSeconds * 1000).toLong()
        if (atMs < 1) {
            editSummary = "Posisi split minimal 0,001 detik."
            return
        }
        runEditOp(
            "Memotong clip…", "editing.clip.split",
            JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
                .put("clip_id", editSelectedClipId).put("at_ms", atMs),
        ) { "Clip dipecah $atMs ms dari awal clip." }
    }
    fun trimEditClip() {
        val seconds = editTrimDuration.trim().toDoubleOrNull()
        if (seconds == null || !seconds.isFinite() || seconds <= 0.0) {
            editSummary = "Isi durasi baru clip (detik) lebih dari 0."
            return
        }
        val durationMs = (seconds * 1000).toLong()
        if (durationMs < 1) {
            editSummary = "Durasi clip minimal 0,001 detik."
            return
        }
        runEditOp(
            "Memangkas clip…", "editing.clip.trim",
            JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
                .put("clip_id", editSelectedClipId).put("duration_ms", durationMs).put("ripple", true),
        ) { "Durasi clip menjadi $durationMs ms; clip setelahnya dirapatkan." }
    }
    fun moveEditClip(position: Int) = runEditOp(
        "Memindahkan clip…", "editing.clip.move",
        JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
            .put("clip_id", editSelectedClipId).put("position", position),
    ) { "Clip dipindah ke posisi ${position + 1} di track ini." }
    fun moveEditClipToTrack(targetTrackId: String) = runEditOp(
        "Memindahkan clip ke track lain…", "editing.clip.move",
        JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
            .put("clip_id", editSelectedClipId).put("target_track_id", targetTrackId),
    ) { "Clip dipindah ke track lain; celah di track asal dirapatkan." }
    fun removeEditClip() = runEditOp(
        "Menghapus clip…", "editing.clip.remove",
        JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
            .put("clip_id", editSelectedClipId).put("ripple", true),
    ) {
        editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
        editClipGain = ""; editClipFadeIn = ""; editClipFadeOut = ""
        "Clip dihapus; clip setelahnya dirapatkan."
    }
    fun selectEditClip(trackId: String, clip: JSONObject) {
        editSelectedTrackId = trackId
        editSelectedClipId = clip.optString("id")
        editSelectedClipType = clip.optString("clip_type")
        val props = clip.optJSONObject("properties") ?: JSONObject()
        editClipGain = if (props.has("gain_db")) props.optDouble("gain_db").toString() else ""
        editClipFadeIn = if (props.has("fade_in_ms")) (props.optLong("fade_in_ms") / 1000.0).toString() else ""
        editClipFadeOut = if (props.has("fade_out_ms")) (props.optLong("fade_out_ms") / 1000.0).toString() else ""
        editOverlayScale = if (props.has("scale")) props.optDouble("scale").toString() else ""
        editOverlayX = if (props.has("x")) props.optDouble("x").toString() else ""
        editOverlayY = if (props.has("y")) props.optDouble("y").toString() else ""
        editOverlayOpacity = if (props.has("opacity")) props.optDouble("opacity").toString() else ""
        editTextContent = props.optString("text")
        editTextFontSize = if (props.has("font_size")) props.optInt("font_size").toString() else ""
        editTextColor = props.optString("font_color")
        editTextX = if (props.has("x")) props.optDouble("x").toString() else ""
        editTextY = if (props.has("y")) props.optDouble("y").toString() else ""
        editTextOpacity = if (props.has("opacity")) props.optDouble("opacity").toString() else ""
        val transition = clip.optJSONObject("transition_out")
        editTransitionType = transition?.optString("type")?.ifBlank { "fade" } ?: "fade"
        editTransitionDuration = transition?.optInt("duration_ms", 0)?.takeIf { it > 0 }?.toString() ?: ""
    }
    fun parseSecondsField(text: String, label: String, defaultSeconds: Double): Long? {
        if (text.isBlank()) return (defaultSeconds * 1000.0).toLong()
        val seconds = text.trim().toDoubleOrNull()
        if (seconds == null || !seconds.isFinite() || seconds < 0.0 || seconds > 86400.0) {
            editSummary = "$label harus berupa angka detik 0 sampai 86.400."
            return null
        }
        return (seconds * 1000.0).toLong()
    }
    fun parseUnitField(text: String, label: String, minimum: Double, maximum: Double, default: Double): Double? {
        if (text.isBlank()) return default
        val value = text.trim().toDoubleOrNull()
        if (value == null || !value.isFinite() || value < minimum || value > maximum) {
            editSummary = "$label harus berupa angka $minimum sampai $maximum."
            return null
        }
        return value
    }
    fun addEditTextLayer() {
        val text = editTextContent.trim()
        if (text.isEmpty() || text.length > 500 || text.any { it in "{}\\" }) {
            editSummary = "Isi teks 1–500 karakter tanpa { } atau \\."
            return
        }
        val startMs = parseSecondsField(editTextStart, "Waktu mulai teks", 0.0) ?: return
        val durationMs = parseSecondsField(editTextDuration, "Durasi teks", 3.0) ?: return
        if (durationMs < 1) { editSummary = "Durasi teks minimal 0,001 detik."; return }
        val fontSize = if (editTextFontSize.isBlank()) 32 else editTextFontSize.trim().toIntOrNull()
        if (fontSize == null || fontSize < 8 || fontSize > 300) { editSummary = "Ukuran font harus 8 sampai 300."; return }
        val textColor = editTextColor.trim().ifBlank { "#ffffff" }
        if (!Regex("^#[0-9a-fA-F]{6}$").matches(textColor)) { editSummary = "Warna teks harus #RRGGBB."; return }
        val x = parseUnitField(editTextX, "Posisi X teks", 0.0, 1.0, 0.08) ?: return
        val y = parseUnitField(editTextY, "Posisi Y teks", 0.0, 1.0, 0.8) ?: return
        val opacity = parseUnitField(editTextOpacity, "Opacity teks", 0.0, 1.0, 1.0) ?: return
        scope.launch {
            loading = true; status = "Menambah teks ke timeline…"
            try {
                val (message, apply) = withContext(Dispatchers.IO) {
                    val c = client()
                    var record = c.execute("editing.project.get", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", selectedEditId))
                    val tracks = record.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                    var targetType = ""
                    var targetId = ""
                    for (i in 0 until tracks.length()) {
                        val track = tracks.optJSONObject(i) ?: continue
                        if (track.optString("track_type") in setOf("text", "captions")) {
                            targetType = track.optString("track_type"); targetId = track.optString("id"); break
                        }
                    }
                    if (targetId.isBlank()) {
                        var maxOrder = -1
                        for (i in 0 until tracks.length()) maxOrder = maxOf(maxOrder, tracks.optJSONObject(i)?.optInt("order", i) ?: i)
                        val added = c.execute("editing.track.add", JSONObject()
                            .put("workspace_id", workspaceId).put("project_id", projectId)
                            .put("id", selectedEditId).put("name", "Teks overlay")
                            .put("track_type", "text").put("order", maxOrder + 1))
                        val addedTracks = added.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                        val track = addedTracks.optJSONObject(addedTracks.length() - 1)
                            ?: throw IllegalStateException("Track teks baru tidak ditemukan.")
                        targetType = track.optString("track_type"); targetId = track.optString("id")
                        record = added
                    }
                    val props = JSONObject().put("text", text).put("font_size", fontSize)
                        .put("font_color", textColor.lowercase()).put("box", true)
                        .put("box_color", "#000000").put("align", "left")
                        .put("x", x).put("y", y).put("opacity", opacity)
                    val updated = c.execute("editing.clip.add", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("id", selectedEditId).put("track_id", targetId)
                        .put("clip_type", "text").put("title", text.take(40))
                        .put("start_ms", startMs).put("duration_ms", durationMs)
                        .put("properties", props))
                    val source = c.execute("editing.project.list", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
                    val rows = mutableListOf<JSONObject>()
                    if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
                    "Teks ditambahkan ke track $targetType." to {
                        editProjects.clear(); editProjects.addAll(rows)
                        rememberEditProject(updated.optString("id"))
                        editTimeline = JSONObject(updated.toString()); editRevisions.clear()
                    }
                }
                apply(); editSummary = "$message · revisi ${editTimeline?.optInt("revision") ?: 0}"
            } catch (e: Exception) {
                editSummary = "Gagal: ${e.message ?: e.javaClass.simpleName}"
            } finally { loading = false }
        }
    }
    fun addEditOverlayLayer() {
        val asset = editAsset
        if (asset == null || asset.kind !in setOf("video", "image")) {
            editSummary = "Pilih media video atau gambar untuk overlay."
            return
        }
        val startMs = parseSecondsField(editOverlayStart, "Waktu mulai overlay", 0.0) ?: return
        val durationMs = parseSecondsField(editOverlayDuration, "Durasi overlay", 3.0) ?: return
        if (durationMs < 1) { editSummary = "Durasi overlay minimal 0,001 detik."; return }
        val scale = parseUnitField(editOverlayScale, "Skala overlay", 0.05, 1.0, 0.35) ?: return
        val x = parseUnitField(editOverlayX, "Posisi X overlay", 0.0, 1.0, 0.6) ?: return
        val y = parseUnitField(editOverlayY, "Posisi Y overlay", 0.0, 1.0, 0.6) ?: return
        val opacity = parseUnitField(editOverlayOpacity, "Opacity overlay", 0.0, 1.0, 1.0) ?: return
        scope.launch {
            loading = true; status = "Menambah overlay media…"
            try {
                val (message, apply) = withContext(Dispatchers.IO) {
                    val c = client()
                    val record = c.execute("editing.project.get", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", selectedEditId))
                    val tracks = record.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                    var maxOrder = -1
                    for (i in 0 until tracks.length()) maxOrder = maxOf(maxOrder, tracks.optJSONObject(i)?.optInt("order", i) ?: i)
                    val trackType = if (asset.kind == "video") "video" else "graphics"
                    val added = c.execute("editing.track.add", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("id", selectedEditId).put("name", if (asset.kind == "video") "Overlay video" else "Overlay gambar")
                        .put("track_type", trackType).put("order", maxOrder + 1))
                    val addedTracks = added.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                    val track = addedTracks.optJSONObject(addedTracks.length() - 1)
                        ?: throw IllegalStateException("Track overlay baru tidak ditemukan.")
                    val props = JSONObject().put("scale", scale).put("x", x).put("y", y).put("opacity", opacity)
                    val updated = c.execute("editing.clip.add", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("id", selectedEditId).put("track_id", track.optString("id"))
                        .put("clip_type", asset.kind).put("asset_id", asset.id).put("title", asset.title)
                        .put("start_ms", startMs).put("duration_ms", durationMs).put("source_in_ms", 0)
                        .put("properties", props))
                    val source = c.execute("editing.project.list", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
                    val rows = mutableListOf<JSONObject>()
                    if (source != null) for (i in 0 until source.length()) source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
                    "Overlay ${asset.kind} ditambahkan pada track $trackType." to {
                        editProjects.clear(); editProjects.addAll(rows)
                        rememberEditProject(updated.optString("id"))
                        editTimeline = JSONObject(updated.toString()); editRevisions.clear()
                    }
                }
                apply(); editSummary = "$message · revisi ${editTimeline?.optInt("revision") ?: 0}"
            } catch (e: Exception) {
                editSummary = "Gagal: ${e.message ?: e.javaClass.simpleName}"
            } finally { loading = false }
        }
    }
    fun updateEditVisualProps() {
        val payload = JSONObject().put("id", selectedEditId)
            .put("track_id", editSelectedTrackId).put("clip_id", editSelectedClipId)
        val props = JSONObject()
        if (editSelectedClipType == "text") {
            val text = editTextContent.trim()
            if (text.isEmpty() || text.length > 500 || text.any { it in "{}\\" }) {
                editSummary = "Isi teks 1–500 karakter tanpa { } atau \\."; return
            }
            val fontSize = if (editTextFontSize.isBlank()) 32 else editTextFontSize.trim().toIntOrNull()
            if (fontSize == null || fontSize < 8 || fontSize > 300) { editSummary = "Ukuran font harus 8 sampai 300."; return }
            val textColor = editTextColor.trim().ifBlank { "#ffffff" }
            if (!Regex("^#[0-9a-fA-F]{6}$").matches(textColor)) { editSummary = "Warna teks harus #RRGGBB."; return }
            val x = parseUnitField(editTextX, "Posisi X teks", 0.0, 1.0, 0.08) ?: return
            val y = parseUnitField(editTextY, "Posisi Y teks", 0.0, 1.0, 0.8) ?: return
            val opacity = parseUnitField(editTextOpacity, "Opacity teks", 0.0, 1.0, 1.0) ?: return
            props.put("text", text).put("font_size", fontSize).put("font_color", textColor.lowercase())
                .put("x", x).put("y", y).put("opacity", opacity)
        } else if (editSelectedClipType in setOf("video", "image", "graphic")) {
            val scale = parseUnitField(editOverlayScale, "Skala overlay", 0.05, 1.0, 0.35) ?: return
            val x = parseUnitField(editOverlayX, "Posisi X overlay", 0.0, 1.0, 0.6) ?: return
            val y = parseUnitField(editOverlayY, "Posisi Y overlay", 0.0, 1.0, 0.6) ?: return
            val opacity = parseUnitField(editOverlayOpacity, "Opacity overlay", 0.0, 1.0, 1.0) ?: return
            props.put("scale", scale).put("x", x).put("y", y).put("opacity", opacity)
        } else {
            editSummary = "Properti visual hanya berlaku untuk clip video, gambar, grafis, atau teks."; return
        }
        payload.put("properties", props)
        runEditOp("Memperbarui lapisan visual…", "editing.clip.update", payload) {
            if (editSelectedClipType == "text") "Properti teks diperbarui." else "Properti overlay diperbarui."
        }
    }
    fun updateEditTransition() {
        if (editSelectedTrackId.isBlank() || editSelectedClipId.isBlank()) { editSummary = "Pilih clip terlebih dahulu."; return }
        val payload = JSONObject().put("id", selectedEditId)
            .put("track_id", editSelectedTrackId).put("clip_id", editSelectedClipId)
        val durationMs = if (editTransitionDuration.isBlank()) 0 else {
            val seconds = editTransitionDuration.trim().toDoubleOrNull()
            if (seconds == null || !seconds.isFinite() || seconds < 0.0) { editSummary = "Durasi transisi harus angka detik 0 atau lebih."; return }
            (seconds * 1000).toLong()
        }
        if (durationMs <= 0) {
            payload.put("transition_out", JSONObject.NULL)
        } else {
            payload.put("transition_out", JSONObject().put("type", editTransitionType.ifBlank { "fade" })
                .put("duration_ms", durationMs).put("alignment", "center"))
        }
        runEditOp("Memperbarui transisi…", "editing.clip.update", payload) { "Transisi diperbarui." }
    }
    fun updateEditClipAudio() {
        val payload = JSONObject().put("id", selectedEditId)
            .put("track_id", editSelectedTrackId).put("clip_id", editSelectedClipId)
        var count = 0
        if (editClipGain.isNotBlank()) {
            val gain = editClipGain.trim().toDoubleOrNull()
            if (gain == null || !gain.isFinite() || gain < -60.0 || gain > 24.0) {
                editSummary = "Gain harus berupa angka -60 sampai 24 dB."
                return
            }
            payload.put("gain_db", gain); count++
        }
        fun fadeMs(text: String, label: String): Long? {
            if (text.isBlank()) return null
            val seconds = text.trim().toDoubleOrNull()
            if (seconds == null || !seconds.isFinite() || seconds < 0.0) {
                editSummary = "$label harus berupa angka detik 0 atau lebih."
                return -1L
            }
            return (seconds * 1000).toLong()
        }
        val fadeIn = fadeMs(editClipFadeIn, "Fade masuk")
        if (fadeIn == -1L) return
        if (fadeIn != null) { payload.put("fade_in_ms", fadeIn); count++ }
        val fadeOut = fadeMs(editClipFadeOut, "Fade keluar")
        if (fadeOut == -1L) return
        if (fadeOut != null) { payload.put("fade_out_ms", fadeOut); count++ }
        if (count == 0) {
            editSummary = "Isi minimal satu nilai audio clip."
            return
        }
        runEditOp("Memperbarui audio clip…", "editing.clip.update", payload) {
            "Audio clip diperbarui: gain ${payload.optDouble("gain_db", 0.0)} dB, " +
                "fade masuk ${payload.optLong("fade_in_ms")} ms, fade keluar ${payload.optLong("fade_out_ms")} ms."
        }
    }
    fun addEditKeyframe() {
        if (editSelectedTrackId.isBlank() || editSelectedClipId.isBlank()) {
            editSummary = "Pilih clip terlebih dahulu."; return
        }
        val property = editKeyframeProperty.trim()
        if (property !in setOf("x", "y", "opacity", "gain_db")) {
            editSummary = "Properti keyframe harus x, y, opacity, atau gain_db."; return
        }
        if (editSelectedClipType !in setOf("video", "audio", "image", "graphic")) {
            editSummary = "Keyframe hanya untuk clip media atau audio, bukan teks."; return
        }
        if (property == "gain_db" && editSelectedClipType !in setOf("video", "audio")) {
            editSummary = "Keyframe gain_db hanya untuk clip video atau audio."; return
        }
        val seconds = editKeyframeTime.trim().toDoubleOrNull()
        if (seconds == null || !seconds.isFinite() || seconds < 0.0) {
            editSummary = "Waktu keyframe harus berupa angka detik 0 atau lebih."; return
        }
        val timeMs = (seconds * 1000).toLong()
        val value = editKeyframeValue.trim().toDoubleOrNull()
        if (value == null || !value.isFinite()) {
            editSummary = "Nilai keyframe harus berupa angka."; return
        }
        val low = if (property == "gain_db") -60.0 else 0.0
        val high = if (property == "gain_db") 24.0 else 1.0
        if (value < low || value > high) {
            editSummary = "Nilai $property harus $low sampai $high."; return
        }
        val interpolation = editKeyframeInterpolation.trim().ifBlank { "linear" }
        if (interpolation !in setOf("hold", "linear", "ease_in", "ease_out", "ease_in_out")) {
            editSummary = "Interpolasi harus hold, linear, ease_in, ease_out, atau ease_in_out."; return
        }
        val tracks = editTimeline?.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
        val frames = JSONArray()
        for (ti in 0 until tracks.length()) {
            val track = tracks.optJSONObject(ti) ?: continue
            if (track.optString("id") != editSelectedTrackId) continue
            val clips = track.optJSONArray("clips") ?: JSONArray()
            for (ci in 0 until clips.length()) {
                val clip = clips.optJSONObject(ci) ?: continue
                if (clip.optString("id") != editSelectedClipId) continue
                val existing = clip.optJSONArray("keyframes") ?: JSONArray()
                for (fi in 0 until existing.length()) {
                    existing.optJSONObject(fi)?.let { frames.put(JSONObject(it.toString())) }
                }
            }
        }
        frames.put(
            JSONObject().put("property", property).put("time_ms", timeMs)
                .put("value", value).put("interpolation", interpolation)
        )
        runEditOp(
            "Menambah keyframe…", "editing.clip.update",
            JSONObject().put("id", selectedEditId).put("track_id", editSelectedTrackId)
                .put("clip_id", editSelectedClipId).put("keyframes", frames),
        ) { "Keyframe $property ditambahkan pada $timeMs ms; total ${frames.length()} keyframe." }
    }
    fun applyEditLoudnessTarget() {
        val target = editLoudnessTarget.trim().toDoubleOrNull()
        if (target == null || !target.isFinite() || target < -40.0 || target > -5.0) {
            editSummary = "Target loudness harus angka -40 sampai -5 LUFS."; return
        }
        if (selectedEditId.isBlank()) {
            editSummary = "Muat Edit Project terlebih dahulu."; return
        }
        runAsync("Menyimpan target loudness…") { c ->
            val record = c.execute("editing.project.get", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId).put("id", selectedEditId))
            val data = record.optJSONObject("data") ?: throw IllegalStateException("Data timeline tidak ditemukan.")
            val settings = data.optJSONObject("settings") ?: JSONObject()
            settings.put("loudness_target_lufs", target)
            data.put("settings", settings)
            val updated = c.execute("editing.project.update", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("id", selectedEditId).put("data", data))
            val source = c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
            val rows = mutableListOf<JSONObject>()
            if (source != null) for (i in 0 until source.length()) {
                source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
            }
            val message = "Target loudness $target LUFS disimpan pada revisi ${updated.optInt("revision")}."
            message to {
                editProjects.clear(); editProjects.addAll(rows)
                editTimeline = JSONObject(updated.toString()); editRevisions.clear()
            }
        }
    }

    fun buildEditFromScenePlan() {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editBuildSummary = "Workspace atau Project belum dipilih."
            return
        }
        val title = editTitle.trim().ifBlank { "Edit Project" }
        runAsync("Menyusun Edit Project dari Scene Plan…") { c ->
            val built = c.execute("editing.project.from_scene_plan", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("edit_title", title))
            val manifest = built.optJSONObject("scene_plan") ?: JSONObject()
            val totals = manifest.optJSONObject("totals") ?: JSONObject()
            val build = built.optJSONObject("build") ?: JSONObject()
            val source = c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
            val rows = mutableListOf<JSONObject>()
            if (source != null) for (i in 0 until source.length()) {
                source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
            }
            val message = "Build dari Scene Plan revisi ${built.optInt("scene_plan_revision")}: " +
                "${manifest.optInt("scene_count")} scene · ${totals.optInt("accepted")} media diterima · " +
                "${totals.optInt("rejected")} ditolak · build ke-${build.optInt("build_count")} · " +
                "revisi Edit ${built.optInt("revision")}."
            message to {
                editProjects.clear(); editProjects.addAll(rows)
                rememberEditProject(built.optString("id"))
                editTimeline = JSONObject(built.toString())
                editRevisions.clear()
                editSelectedTrackId = ""; editSelectedClipId = ""; editSelectedClipType = ""
                editBuildSummary = message
                editBuildHistory = ""
                editOutputStatus = ""; editOutputAssetId = ""; editOutputMime = ""
                settings.edit().remove(outputAssetKey).remove(outputMimeKey).apply()
            }
        }
    }
    fun planAdaptiveEdit() {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editAdaptiveSummary = "Workspace atau Project belum dipilih."
            return
        }
        val title = editTitle.trim().ifBlank { "Rencana edit" }
        runAsync("Menyusun rencana edit adaptif…") { c ->
            val plan = c.execute("editing.project.plan_adaptive", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("edit_title", title))
            val source = plan.optJSONObject("source") ?: JSONObject()
            val rationale = plan.optJSONArray("rationale") ?: JSONArray()
            val gaps = plan.optJSONArray("gaps") ?: JSONArray()
            val summary = buildString {
                append("Rencana ${plan.optString("deliverable_type")} · ${source.optInt("scene_count")} scene · ")
                append("${source.optInt("planned_duration_ms")} ms · ${source.optInt("tracks")} track · ")
                append("${source.optInt("accepted_media")} media diterima · ${source.optInt("rejected_media")} ditolak.")
                if (rationale.length() > 0) append("\nAlasan: " + (0 until rationale.length()).joinToString("; ") { rationale.optString(it) })
                if (gaps.length() > 0) append("\nCatatan: " + (0 until gaps.length()).joinToString("; ") { gaps.optString(it) })
                append("\nBelum disimpan. Tekan \"Simpan rencana edit\" untuk membuat Edit Project.")
            }
            summary to { editAdaptivePlan = JSONObject(plan.toString()); editAdaptiveSummary = summary }
        }
    }
    fun saveAdaptivePlan() {
        val plan = editAdaptivePlan
        if (plan == null) {
            editAdaptiveSummary = "Susun rencana edit adaptif dulu."
            return
        }
        val payload = plan.optJSONObject("plan")
        if (payload == null) {
            editAdaptiveSummary = "Payload rencana tidak ditemukan."
            return
        }
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editAdaptiveSummary = "Workspace atau Project belum dipilih."
            return
        }
        val title = plan.optString("title").ifBlank { "Rencana edit" }
        runAsync("Menyimpan rencana edit…") { c ->
            val created = c.execute("editing.project.create", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("title", title).put("data", payload))
            val source = c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects")
            val rows = mutableListOf<JSONObject>()
            if (source != null) for (i in 0 until source.length()) {
                source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
            }
            val message = "Rencana edit tersimpan sebagai Edit Project revisi ${created.optInt("revision")}."
            message to {
                editProjects.clear(); editProjects.addAll(rows)
                rememberEditProject(created.optString("id"))
                editTimeline = JSONObject(created.toString())
                editRevisions.clear(); editAdaptivePlan = null
                editAdaptiveSummary = message; editSummary = message
            }
        }
    }
    fun loadEditBuilds(id: String) = runAsync("Memuat riwayat build…") { c ->
        val source = c.execute("editing.project.builds.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
            .optJSONArray("builds")
        val lines = mutableListOf<String>()
        if (source != null) for (i in 0 until source.length()) {
            val item = source.optJSONObject(i) ?: continue
            val totals = item.optJSONObject("manifest")?.optJSONObject("totals") ?: JSONObject()
            lines.add("${item.optString("id")} · Scene Plan revisi ${item.optInt("scene_plan_revision")} · " +
                "${totals.optInt("scenes")} scene · ${totals.optInt("accepted")} diterima · " +
                "${totals.optInt("rejected")} ditolak")
        }
        val text = if (lines.isEmpty()) "Belum ada build dari Scene Plan untuk Edit Project ini."
            else lines.joinToString("\n")
        "${lines.size} build dari Scene Plan." to {
            rememberEditProject(id)
            editBuildHistory = text
        }
    }
    fun readNestedRows(source: JSONArray?): List<JSONObject> {
        val rows = mutableListOf<JSONObject>()
        if (source != null) for (i in 0 until source.length()) {
            source.optJSONObject(i)?.let { rows.add(JSONObject(it.toString())) }
        }
        return rows
    }
    fun variantSummary(rows: List<JSONObject>): String {
        if (rows.isEmpty()) return "Belum ada varian platform untuk Edit Project ini."
        return rows.joinToString("\n") { variant ->
            val label = variant.optString("destination_label").ifBlank { variant.optString("destination") }
            val warnings = variant.optJSONArray("warnings")?.length() ?: 0
            val state = if (variant.optBoolean("stale")) "perlu tinjau ulang"
                else "sesuai master revisi ${variant.optInt("captured_master_revision")}"
            "$label · ${variant.optString("variant_edit_id").take(8)}… · $state" +
                (if (warnings > 0) " · $warnings catatan" else "")
        }
    }
    fun queueRenderJob(id: String, preview: Boolean = false) {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editQueueStatus = "Workspace atau Project belum dipilih."
            return
        }
        runAsync(if (preview) "Mengantrikan preview…" else "Mengantrikan render…") { c ->
            val payload = JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
                .put("job_kind", "timeline").put("edit_project_id", id)
            if (preview) payload.put("preview", true).put("preview_duration_ms", 5000)
            val job = c.execute("render.queue.submit", payload)
            val rows = readNestedRows(c.execute("render.queue.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("edit_project_id", id).put("limit", 10)).optJSONArray("jobs"))
            val message = "Render job ${job.optString("id").take(8)}… diantrikan (${job.optString("status")}). ${rows.size} job di antrean."
            message to {
                editQueueJobs.clear(); editQueueJobs.addAll(rows)
                editQueueStatus = message
            }
        }
    }
    fun loadRenderQueue(id: String = "") = runAsync("Memuat antrean render…") { c ->
        val payload = JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
            .put("limit", 10)
        if (id.isNotBlank()) payload.put("edit_project_id", id)
        val rows = readNestedRows(c.execute("render.queue.list", payload).optJSONArray("jobs"))
        val message = if (rows.isEmpty()) "Antrean render kosong." else "${rows.size} render job dimuat."
        message to {
            editQueueJobs.clear(); editQueueJobs.addAll(rows)
            editQueueStatus = message
        }
    }
    fun cancelRenderJob(id: String) = runAsync("Membatalkan render…") { c ->
        val job = c.execute("render.queue.cancel", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
        val rows = readNestedRows(c.execute("render.queue.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("limit", 10))
            .optJSONArray("jobs"))
        val message = "Render job ${id.take(8)}…: ${job.optString("status")}."
        message to {
            editQueueJobs.clear(); editQueueJobs.addAll(rows)
            editQueueStatus = message
        }
    }
    fun retryRenderJob(id: String) = runAsync("Mengulang render…") { c ->
        val job = c.execute("render.queue.retry", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
        val rows = readNestedRows(c.execute("render.queue.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("limit", 10))
            .optJSONArray("jobs"))
        val message = "Render job ${id.take(8)}… diulang: ${job.optString("status")}."
        message to {
            editQueueJobs.clear(); editQueueJobs.addAll(rows)
            editQueueStatus = message
        }
    }
    fun createEditVariant(id: String) {
        val destination = editVariantDestination.trim().lowercase()
        if (destination.isBlank()) {
            editVariantSummary = "Isi destinasi platform (contoh: youtube_shorts)."
            return
        }
        runAsync("Membuat varian platform…") { c ->
            val created = c.execute("variant.create", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("master_edit_id", id).put("destination", destination))
            val variants = readNestedRows(c.execute("variant.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)
                .put("master_edit_id", id)).optJSONArray("variants"))
            val projects = readNestedRows(c.execute("editing.project.list", JSONObject()
                .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects"))
            val label = created.optString("destination_label").ifBlank { destination }
            val message = "Varian $label dibuat sebagai Edit Project ${created.optString("variant_edit_id").take(8)}… (${variants.size} varian)."
            message to {
                editProjects.clear(); editProjects.addAll(projects)
                editVariants.clear(); editVariants.addAll(variants)
                editVariantSummary = message + "\n" + variantSummary(variants)
            }
        }
    }
    fun loadEditVariants(id: String) = runAsync("Memuat varian platform…") { c ->
        val variants = readNestedRows(c.execute("variant.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)
            .put("master_edit_id", id)).optJSONArray("variants"))
        val text = variantSummary(variants)
        "${variants.size} varian platform." to {
            rememberEditProject(id)
            editVariants.clear(); editVariants.addAll(variants)
            editVariantSummary = text
        }
    }
    fun generateEditCaptions(id: String) = runAsync("Membuat caption dari Script…") { c ->
        val generated = c.execute("editing.captions.generate", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
        val updated = c.execute("editing.project.get", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
        val projects = readNestedRows(c.execute("editing.project.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("edit_projects"))
        val warnings = generated.optJSONArray("warnings")?.length() ?: 0
        val source = generated.optString("source_type").ifBlank { "script" }
        val message = "${generated.optInt("caption_count")} caption dari $source " +
            "\"${generated.optString("source_title")}\" · waktu perkiraan, perlu ditinjau." +
            (if (warnings > 0) " $warnings catatan." else "")
        message to {
            rememberEditProject(id)
            editProjects.clear(); editProjects.addAll(projects)
            editTimeline = JSONObject(updated.toString()); editRevisions.clear()
            editCaptionStatus = message
        }
    }
    fun exportEditSrt(id: String) {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editCaptionStatus = "Workspace atau Project belum dipilih."
            return
        }
        scope.launch {
            editCaptionExporting = true
            editCaptionStatus = "Menyiapkan SRT…"
            try {
                val file = withContext(Dispatchers.IO) {
                    val exported = client().execute("editing.captions.export_srt", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
                    val srt = exported.optString("srt")
                    check(srt.isNotBlank()) { "SRT kosong" }
                    val dir = File(context.cacheDir, "renders/captions").apply { mkdirs() }
                    val target = File(dir, "$id.srt")
                    target.writeText(srt, Charsets.UTF_8)
                    target
                }
                val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
                val intent = Intent(Intent.ACTION_SEND)
                    .setType("application/x-subrip")
                    .putExtra(Intent.EXTRA_STREAM, uri)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                context.startActivity(Intent.createChooser(intent, "Bagikan caption SRT"))
                editCaptionStatus = "SRT siap dibagikan: ${file.name} (${file.length()} bytes)."
            } catch (e: Exception) {
                editCaptionStatus = "Gagal ekspor SRT: ${e.message ?: e.javaClass.simpleName}"
            } finally { editCaptionExporting = false }
        }
    }

    fun openEditOutput() {
        val assetId = editOutputAssetId
        if (assetId.isBlank()) {
            editOutputStatus = "Render timeline dulu untuk membuka hasil."
            return
        }
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editOutputStatus = "Workspace atau Project belum dipilih."
            return
        }
        scope.launch {
            editOutputOpening = true
            editOutputStatus = "Mengunduh hasil render…"
            try {
                val mime = editOutputMime.ifBlank { "video/mp4" }
                val file = withContext(Dispatchers.IO) {
                    val c = client()
                    val extension = when {
                        mime.startsWith("audio/") -> "m4a"
                        mime == "image/png" -> "png"
                        mime == "application/zip" -> "zip"
                        mime.startsWith("text/") -> "md"
                        else -> "mp4"
                    }
                    val target = File(context.cacheDir, "renders/$assetId/output.$extension")
                    fun encoded(value: String): String = URLEncoder.encode(value, Charsets.UTF_8.name())
                    val bytes = c.downloadToFile(
                        "/v1/media/download?workspace_id=${encoded(workspaceId)}&" +
                            "project_id=${encoded(projectId)}&asset_id=${encoded(assetId)}", target)
                    check(bytes > 0) { "File hasil render kosong" }
                    target
                }
                val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
                val intent = Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, mime)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                context.startActivity(Intent.createChooser(intent, "Putar hasil render"))
                editOutputStatus = "Hasil render siap diputar (${file.length()} bytes)."
            } catch (e: Exception) {
                editOutputStatus = "Gagal membuka hasil render: ${e.message ?: e.javaClass.simpleName}"
            } finally { editOutputOpening = false }
        }
    }

    fun renderEditTimeline(id: String, preview: Boolean = false) {
        if (workspaceId.isBlank() || projectId.isBlank()) {
            editRenderStatus = "Workspace atau Project belum dipilih."
            return
        }
        scope.launch {
            editRendering = true
            editRenderStatus = if (preview) "Membuat preview timeline…" else "Merender timeline…"
            try {
                val (detail, fresh, output) = withContext(Dispatchers.IO) {
                    val c = client()
                    val edit = c.execute("editing.project.get", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", id))
                    val deliverable = edit.optJSONObject("data")?.optString("deliverable_type", "video") ?: "video"
                    val payload = JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("edit_project_id", id)
                    if (deliverable == "audio") payload.put("output_kind", "audio")
                    if (preview) payload.put("preview", true).put("preview_duration_ms", 5000)
                    val record = c.execute("render.timeline", payload)
                    val renderId = record.optString("id")
                    check(renderId.isNotBlank()) { "Bridge tidak mengembalikan ID render" }
                    val verification = c.execute("render.timeline.verify", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", renderId))
                    val qc = record.optJSONObject("qc") ?: JSONObject()
                    val output = record.optJSONObject("output") ?: JSONObject()
                    val audioOnly = record.optString("deliverable_type") == "audio" || deliverable == "audio"
                    val audioText = if (qc.optBoolean("has_audio")) {
                        "audio ${qc.optString("audio_codec", "ada")} dari ${qc.optInt("audio_source_count")} sumber" +
                            (if (qc.has("audio_peak_dbfs")) " · puncak ${qc.optDouble("audio_peak_dbfs")} dBFS" else "") +
                            (if (qc.has("audio_integrated_lufs") && !qc.isNull("audio_integrated_lufs"))
                                " · loudness ${qc.optDouble("audio_integrated_lufs")} LUFS" +
                                    (if (qc.has("audio_loudness_target_lufs") && !qc.isNull("audio_loudness_target_lufs"))
                                        " (target ${qc.optDouble("audio_loudness_target_lufs")} LUFS)" else "")
                            else "") +
                            (if (record.optJSONObject("audio_mix")?.optJSONObject("ducking")?.optBoolean("applied") == true)
                                " · ducking aktif" else "")
                    } else "tanpa audio"
                    val deliverableType = record.optString("deliverable_type").ifBlank { deliverable }
                    val formatText = when {
                        audioOnly -> "audio-only"
                        deliverableType == "document" -> "dokumen Markdown"
                        deliverableType == "carousel" -> "${qc.optInt("slide_count")} slide · ${qc.optInt("width")}×${qc.optInt("height")}"
                        deliverableType == "image" -> "still ${qc.optInt("width")}×${qc.optInt("height")} · ${record.optLong("still_time_ms")} ms"
                        else -> "${qc.optInt("width")}×${qc.optInt("height")}"
                    }
                    val detail = (if (preview) "Preview 5 dtk · " else "") +
                        "QC ${if (qc.optBoolean("passed")) "lulus" else "gagal"} · " +
                        "$formatText · ${qc.optLong("size_bytes")} bytes · " +
                        "durasi ${qc.optDouble("duration_seconds", 0.0)} dtk · " +
                        "${qc.optInt("clip_count")} clip · overlay ${qc.optInt("overlay_count", 0)} · " +
                        "teks ${qc.optInt("text_count", 0)} · $audioText · " +
                        "verifikasi ${if (verification.optBoolean("verified")) "OK" else "gagal"} · " +
                        "media baru: ${output.optString("asset_id")}" +
                        (if (verification.optBoolean("stale")) " · revisi berubah setelah render" else "")
                    val rows = readAssetRows(c.execute("media.list", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
                    Triple(detail, rows, output)
                }
                editRenderStatus = detail
                projectMedia.clear(); projectMedia.addAll(fresh)
                editOutputAssetId = output.optString("asset_id")
                editOutputMime = output.optString("mime_type").ifBlank {
                    if (output.optString("asset_type") == "audio") "audio/mp4" else "video/mp4"
                }
                settings.edit().putString(outputAssetKey, editOutputAssetId)
                    .putString(outputMimeKey, editOutputMime).apply()
                editOutputStatus = ""
            } catch (e: Exception) {
                editRenderStatus = if (preview) "Gagal preview timeline: ${e.message ?: e.javaClass.simpleName}"
                    else "Gagal render timeline: ${e.message ?: e.javaClass.simpleName}"
            } finally { editRendering = false }
        }
    }

    fun loadLibrary() = runAsync("Memuat Media Library Workspace…") { c ->
        val rows = readAssetRows(c.execute("workspace_media.list", JSONObject()
            .put("workspace_id", workspaceId)).optJSONArray("assets"))
        "${rows.size} Media di Library Workspace." to { libraryMedia.clear(); libraryMedia.addAll(rows) }
    }
    fun reviewAssetRights(row: ListRow) {
        if (rightsDecision == "verified" && (rightsLicense.isBlank() || rightsEvidence.isBlank())) {
            rightsStatus = "Status verified membutuhkan lisensi dan bukti review."
            return
        }
        runAsync("Menyimpan review hak pakai…") { c ->
            val payload = JSONObject()
                .put("workspace_id", workspaceId).put("id", row.id)
                .put("decision", rightsDecision)
                .put("reviewer", rightsReviewer.trim().ifBlank { "Studio user" })
                .put("license", rightsLicense.trim())
                .put("attribution", rightsAttribution.trim())
                .put("evidence", rightsEvidence.trim())
            val updated = c.execute("workspace_media.rights.review", payload)
            val rows = readAssetRows(c.execute("workspace_media.list", JSONObject()
                .put("workspace_id", workspaceId)).optJSONArray("assets"))
            val decision = updated.optString("rights_state")
            "${row.title}: hak pakai disimpan sebagai $decision." to {
                libraryMedia.clear(); libraryMedia.addAll(rows)
                rightsStatus = "Hak pakai ${row.title}: $decision"
            }
        }
    }
    fun linkMedia(row: ListRow) = runAsync("Menautkan media…") { c ->
        c.execute("project.media.link", JSONObject().put("workspace_id", workspaceId)
            .put("project_id", projectId).put("id", row.id))
        val rows = readAssetRows(c.execute("media.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
        "Media ditautkan ke Project: ${row.title}" to { projectMedia.clear(); projectMedia.addAll(rows) }
    }
    fun unlinkMedia(row: ListRow) = runAsync("Melepas media…") { c ->
        c.execute("project.media.unlink", JSONObject().put("workspace_id", workspaceId)
            .put("project_id", projectId).put("id", row.id))
        val rows = readAssetRows(c.execute("media.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
        "Media dilepas dari Project: ${row.title}" to { projectMedia.clear(); projectMedia.addAll(rows) }
    }
    fun renderSelected() {
        val asset = renderTarget ?: return
        if (workspaceId.isBlank() || projectId.isBlank()) {
            renderStatus = "Workspace atau Project belum dipilih."
            return
        }
        val isImage = asset.kind == "image"
        if (!isImage && asset.kind != "video") {
            renderStatus = "Render hanya untuk media bertipe image atau video."
            return
        }
        val payload = JSONObject()
            .put("workspace_id", workspaceId)
            .put("project_id", projectId)
            .put("asset_id", asset.id)
        val options = JSONObject()
        try {
            if (renderMode == "crop") {
                val xText = renderX.trim()
                val yText = renderY.trim()
                val widthText = renderWidth.trim()
                val heightText = renderHeight.trim()
                if (xText.isBlank() || yText.isBlank() || widthText.isBlank() || heightText.isBlank()) {
                    renderStatus = "Isi posisi X/Y dan lebar/tinggi area crop."
                    return
                }
                options.put("x", xText.toInt())
                options.put("y", yText.toInt())
                options.put("width", widthText.toInt())
                options.put("height", heightText.toInt())
                payload.put("operation", if (isImage) "image_crop" else "video_crop")
            } else if (isImage) {
                val widthText = renderWidth.trim()
                val heightText = renderHeight.trim()
                if (widthText.isBlank() && heightText.isBlank()) {
                    renderStatus = "Isi lebar atau tinggi untuk image_scale."
                    return
                }
                if (widthText.isNotBlank()) options.put("width", widthText.toInt())
                if (heightText.isNotBlank()) options.put("height", heightText.toInt())
                payload.put("operation", "image_scale")
            } else if (renderMode == "speed") {
                val speedText = renderSpeed.trim()
                if (speedText.isBlank()) {
                    renderStatus = "Isi kecepatan video antara 0.5× dan 2×."
                    return
                }
                val speed = speedText.toDouble()
                if (speed < 0.5 || speed > 2.0) {
                    renderStatus = "Kecepatan harus antara 0.5× dan 2×."
                    return
                }
                options.put("speed_factor", speed)
                val widthText = renderWidth.trim()
                val heightText = renderHeight.trim()
                if (widthText.isNotBlank()) options.put("width", widthText.toInt())
                if (heightText.isNotBlank()) options.put("height", heightText.toInt())
                payload.put("operation", "video_speed")
            } else {
                val durationText = renderDuration.trim()
                if (durationText.isBlank()) {
                    renderStatus = "Isi durasi (detik) untuk video_trim."
                    return
                }
                val startText = renderStart.trim()
                if (startText.isNotBlank()) options.put("start_seconds", startText.toDouble())
                options.put("duration_seconds", durationText.toDouble())
                val widthText = renderWidth.trim()
                val heightText = renderHeight.trim()
                if (widthText.isNotBlank()) options.put("width", widthText.toInt())
                if (heightText.isNotBlank()) options.put("height", heightText.toInt())
                payload.put("operation", "video_trim")
            }
        } catch (_: NumberFormatException) {
            renderStatus = "Nilai render harus berupa angka."
            return
        }
        payload.put("options", options)
        scope.launch {
            rendering = true
            renderStatus = "Merender ${asset.title}…"
            try {
                val (message, rows) = withContext(Dispatchers.IO) {
                    val c = client()
                    val record = c.execute("render.create", payload)
                    val renderId = record.optString("id")
                    check(renderId.isNotBlank()) { "Bridge tidak mengembalikan ID render" }
                    val verification = c.execute("render.verify", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId).put("id", renderId))
                    val qc = record.optJSONObject("qc") ?: JSONObject()
                    val output = record.optJSONObject("output") ?: JSONObject()
                    val detail = "QC ${if (qc.optBoolean("passed")) "lulus" else "gagal"} · " +
                        "${qc.optInt("width")}×${qc.optInt("height")} · ${qc.optLong("size_bytes")} bytes · " +
                        "durasi ${qc.optDouble("duration_seconds", 0.0)} dtk · " +
                        "verifikasi ${if (verification.optBoolean("verified")) "OK" else "gagal"} · " +
                        "media baru: ${output.optString("asset_id")}"
                    val fresh = readAssetRows(c.execute("media.list", JSONObject()
                        .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
                    detail to fresh
                }
                renderStatus = message
                projectMedia.clear(); projectMedia.addAll(rows)
            } catch (e: Exception) {
                renderStatus = "Gagal render: ${e.message ?: e.javaClass.simpleName}"
            } finally {
                rendering = false
            }
        }
    }

    fun loadPerformanceAccounts() = runAsync("Memuat akun sosial Project…") { c ->
        val source = c.execute("project.account.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("accounts")
        val rows = mutableListOf<ListRow>()
        if (source != null) for (i in 0 until source.length()) {
            val account = source.optJSONObject(i)?.optJSONObject("account") ?: continue
            if (account.optString("status") == "archived") continue
            rows.add(ListRow(
                account.optString("id"),
                account.optString("display_name").ifBlank { account.optString("platform") },
                "${account.optString("platform")} · ${account.optString("handle")}",
            ))
        }
        "${rows.size} akun tertaut tersedia untuk pencatatan performa." to {
            performanceAccounts.clear()
            performanceAccounts.addAll(rows)
            if (selectedPerformanceAccount == null || rows.none { it.id == selectedPerformanceAccount?.id }) {
                selectedPerformanceAccount = rows.firstOrNull()
                performanceSummary = ""
            }
        }
    }

    fun loadPerformanceData() {
        val account = selectedPerformanceAccount ?: return
        runAsync("Memuat histori performa…") { c ->
            val payload = JSONObject().put("workspace_id", workspaceId)
                .put("account_id", account.id).put("limit", 12)
            val snapshots = c.execute("workspace_account.performance.list", payload)
                .optJSONArray("snapshots") ?: JSONArray()
            val trend = c.execute("workspace_account.performance.trend", payload)
            val summary = buildString {
                append("Snapshot tersimpan: ${snapshots.length()}\n")
                for (index in 0 until minOf(snapshots.length(), 5)) {
                    val snapshot = snapshots.optJSONObject(index) ?: continue
                    append("• ${snapshot.optString("period_start")} – ${snapshot.optString("period_end")} · ${snapshot.optString("source")}\n")
                    val values = snapshot.optJSONObject("metrics") ?: JSONObject()
                    val keys = values.keys()
                    val entries = mutableListOf<String>()
                    while (keys.hasNext()) {
                        val key = keys.next()
                        entries.add("$key=${values.opt(key)}")
                    }
                    if (entries.isNotEmpty()) append("  ${entries.joinToString(" · ")}\n")
                }
                val metrics = trend.optJSONObject("metrics") ?: JSONObject()
                val names = metrics.keys()
                while (names.hasNext()) {
                    val name = names.next()
                    val item = metrics.optJSONObject(name) ?: continue
                    if (item.optString("status") == "comparable") {
                        append("$name: arah ${item.optString("direction")} · ")
                        append("perubahan ${item.optString("delta", "—")}\n")
                    } else {
                        append("$name: arah tren ditahan (${item.optString("status")})\n")
                    }
                }
                if (snapshots.length() < 3) append("Minimal 3 periode dibutuhkan untuk membaca tren.\n")
                append("Ringkasan deskriptif; bukan prediksi atau bukti sebab-akibat.")
            }.trim()
            "Histori performa dimuat." to { performanceSummary = summary }
        }
    }

    fun savePerformanceSnapshot() {
        val account = selectedPerformanceAccount ?: run {
            status = "Pilih akun sosial yang tertaut ke Project."
            return
        }
        val start = performanceStart.trim()
        val end = performanceEnd.trim()
        if (start.isBlank() || end.isBlank()) {
            status = "Isi tanggal awal dan akhir periode (YYYY-MM-DD)."
            return
        }
        val metrics = JSONObject()
        val inputs = listOf(
            "views" to performanceViews, "reach" to performanceReach,
            "likes" to performanceLikes, "comments" to performanceComments,
            "shares" to performanceShares, "saves" to performanceSaves,
        )
        try {
            inputs.forEach { (key, raw) ->
                if (raw.isNotBlank()) {
                    val value = raw.trim().toLong()
                    require(value >= 0) { "Metrik tidak boleh negatif." }
                    metrics.put(key, value)
                }
            }
        } catch (e: Exception) {
            status = "Metrik harus berupa bilangan bulat non-negatif: ${e.message}"
            return
        }
        if (metrics.length() == 0) {
            status = "Isi setidaknya satu metrik sebelum menyimpan."
            return
        }
        runAsync("Menyimpan snapshot performa…") { c ->
            c.execute("workspace_account.performance.record", JSONObject()
                .put("workspace_id", workspaceId).put("account_id", account.id)
                .put("period_start", start).put("period_end", end)
                .put("metrics", metrics).put("source", "manual"))
            val payload = JSONObject().put("workspace_id", workspaceId)
                .put("account_id", account.id).put("limit", 12)
            val snapshots = c.execute("workspace_account.performance.list", payload)
                .optJSONArray("snapshots") ?: JSONArray()
            val trend = c.execute("workspace_account.performance.trend", payload)
            val summary = buildString {
                append("Snapshot tersimpan: ${snapshots.length()}\n")
                for (index in 0 until minOf(snapshots.length(), 5)) {
                    val snapshot = snapshots.optJSONObject(index) ?: continue
                    append("• ${snapshot.optString("period_start")} – ${snapshot.optString("period_end")} · ${snapshot.optString("source")}\n")
                    val values = snapshot.optJSONObject("metrics") ?: JSONObject()
                    val keys = values.keys()
                    val entries = mutableListOf<String>()
                    while (keys.hasNext()) {
                        val key = keys.next()
                        entries.add("$key=${values.opt(key)}")
                    }
                    if (entries.isNotEmpty()) append("  ${entries.joinToString(" · ")}\n")
                }
                val trendMetrics = trend.optJSONObject("metrics") ?: JSONObject()
                val names = trendMetrics.keys()
                while (names.hasNext()) {
                    val name = names.next()
                    val item = trendMetrics.optJSONObject(name) ?: continue
                    if (item.optString("status") == "comparable") {
                        append("$name: arah ${item.optString("direction")} · ")
                        append("perubahan ${item.optString("delta", "—")}\n")
                    } else {
                        append("$name: arah tren ditahan (${item.optString("status")})\n")
                    }
                }
                if (snapshots.length() < 3) append("Minimal 3 periode dibutuhkan untuk membaca tren.\n")
                append("Sumber: input manual; belum diverifikasi otomatis oleh platform.")
            }.trim()
            "Snapshot performa tersimpan." to { performanceSummary = summary }
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        TextButton(onClick = { (context as? Activity)?.finish() }) { Text("‹ Kembali ke Project") }
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Column {
                Text("CONTENT STUDIO", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                        Text("Galeri & aktivitas", style = MaterialTheme.typography.titleLarge)
                if (projectTitle.isNotBlank()) {
                    Text(
                        listOf(workspaceName, projectTitle).filter { it.isNotBlank() }.joinToString(" · "),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.secondary
                    )
                }
            }
            TextButton(onClick = { loadGallery(); loadJobs(); loadMedia() }, enabled = !loading) { Text("Muat semua") }
        }
        Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)

        Text("Ruang media", style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.onSurface)
        Text("Temukan hasil, kelola media, dan lanjutkan editing. Tampilkan satu kelompok alat pada satu waktu.",
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.secondary)
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            listOf(
                "Gallery" to "Galeri",
                "Jobs" to "Antrean",
                "Media" to "Media",
                "Editing" to "Edit",
                "Performa" to "Akun"
            ).forEach { (tab, label) ->
                if (activeLibraryTab == tab) Button(onClick = { activeLibraryTab = tab }) { Text(label) }
                else TextButton(onClick = { activeLibraryTab = tab }) { Text(label) }
            }
        }
        if (activeLibraryTab == "Gallery") {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Gallery", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(galleryQuery, { galleryQuery = it }, label = { Text("Cari") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    TextButton(onClick = { galleryFilter = "all" }, enabled = !loading) { Text(if (galleryFilter == "all") "• Semua" else "Semua") }
                    TextButton(onClick = { galleryFilter = "content" }, enabled = !loading) { Text(if (galleryFilter == "content") "• Content" else "Content") }
                    TextButton(onClick = { galleryFilter = "media" }, enabled = !loading) { Text(if (galleryFilter == "media") "• Media" else "Media") }
                }
                Button(onClick = { loadGallery() }, enabled = !loading) { Text("Muat Gallery") }
                Text("Indeks hasil kerja Project. Bukan bukti render atau ekspor.", style = MaterialTheme.typography.bodySmall)
                galleryItems.forEach { row ->
                    Column(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
                        Text(row.title, style = MaterialTheme.typography.bodyMedium)
                        Text(row.subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                    }
                }
            }
        }

        }
        if (activeLibraryTab == "Jobs") {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Jobs", style = MaterialTheme.typography.titleMedium)
                Button(onClick = { loadJobs() }, enabled = !loading) { Text("Muat Jobs") }
                jobItems.forEach { row ->
                    Column(Modifier.fillMaxWidth().clickable { openJob(row) }.padding(vertical = 2.dp)) {
                        Text(row.title, style = MaterialTheme.typography.bodyMedium)
                        Text(row.subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                    }
                }
                if (jobDetail.isNotBlank()) Text(jobDetail, style = MaterialTheme.typography.bodySmall)
            }
        }

        }
        if (activeLibraryTab == "Performa") {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Performa akun", style = MaterialTheme.typography.titleMedium)
                Text("Catat metrik dari dashboard atau ekspor platform. Sistem tidak mengambil data akun secara otomatis.",
                    style = MaterialTheme.typography.bodySmall)
                Button(onClick = { loadPerformanceAccounts() }, enabled = !loading) { Text("Muat akun tertaut") }
                performanceAccounts.forEach { account ->
                    TextButton(
                        onClick = { selectedPerformanceAccount = account; performanceSummary = "" },
                        modifier = Modifier.fillMaxWidth().testTag("performance_account_${account.id}")
                    ) {
                        Text(if (selectedPerformanceAccount?.id == account.id) "• ${account.title} · ${account.subtitle}" else "${account.title} · ${account.subtitle}")
                    }
                }
                if (selectedPerformanceAccount != null) {
                    Text("Akun dipilih: ${selectedPerformanceAccount?.title}", style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(performanceStart, { performanceStart = it }, label = { Text("Awal periode (YYYY-MM-DD)") },
                        modifier = Modifier.fillMaxWidth().testTag("performance_period_start"), singleLine = true)
                    OutlinedTextField(performanceEnd, { performanceEnd = it }, label = { Text("Akhir periode (YYYY-MM-DD)") },
                        modifier = Modifier.fillMaxWidth().testTag("performance_period_end"), singleLine = true)
                    OutlinedTextField(performanceViews, { performanceViews = it }, label = { Text("Views") }, modifier = Modifier.fillMaxWidth().testTag("performance_views"), singleLine = true)
                    OutlinedTextField(performanceReach, { performanceReach = it }, label = { Text("Reach") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    OutlinedTextField(performanceLikes, { performanceLikes = it }, label = { Text("Likes") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    OutlinedTextField(performanceComments, { performanceComments = it }, label = { Text("Comments") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    OutlinedTextField(performanceShares, { performanceShares = it }, label = { Text("Shares") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    OutlinedTextField(performanceSaves, { performanceSaves = it }, label = { Text("Saves") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { savePerformanceSnapshot() }, enabled = !loading,
                            modifier = Modifier.testTag("performance_save")) { Text("Simpan snapshot") }
                        TextButton(onClick = { loadPerformanceData() }, enabled = !loading && selectedPerformanceAccount != null,
                            modifier = Modifier.testTag("performance_load")) { Text("Lihat tren") }
                    }
                    if (performanceSummary.isNotBlank()) {
                        Text(performanceSummary, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("performance_summary"))
                    }
                }
            }
        }

        }
        if (activeLibraryTab == "Media") {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Media Project", style = MaterialTheme.typography.titleMedium)
                Button(onClick = { loadMedia() }, enabled = !loading) { Text("Muat Media Project") }
                projectMedia.forEach { row ->
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Column(Modifier.weight(1f)) {
                            Text(row.title, style = MaterialTheme.typography.bodyMedium)
                            Text(row.subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                        }
                        Row {
                            if (row.kind == "image" || row.kind == "video") {
                                TextButton(
                                    onClick = {
                                        renderTarget = row
                                        renderMode = if (row.kind == "image") "scale" else "trim"
                                        renderWidth = ""
                                        renderHeight = ""
                                        renderStart = ""
                                        renderDuration = ""
                                        renderSpeed = ""
                                        renderX = ""
                                        renderY = ""
                                        renderStatus = ""
                                    },
                                    enabled = !loading && !rendering,
                                    modifier = Modifier.testTag("render_button_${row.id}")
                                ) { Text("Render") }
                            }
                            TextButton(onClick = { unlinkMedia(row) }, enabled = !loading) { Text("Lepas") }
                        }
                    }
                }
                renderTarget?.let { asset ->
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(
                                if (renderMode == "crop") {
                                    if (asset.kind == "video") "Render video (crop/framing)" else "Render gambar (crop/framing)"
                                } else if (asset.kind == "video") {
                                    if (renderMode == "speed") "Render video (ubah kecepatan)" else "Render video (potong durasi)"
                                } else "Render gambar (ubah ukuran)",
                                style = MaterialTheme.typography.titleSmall
                            )
                            Text("Media: ${asset.title}", style = MaterialTheme.typography.bodySmall)
                            if (asset.kind == "image") {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TextButton(onClick = { renderMode = "scale"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_scale")) { Text("Ukuran") }
                                    TextButton(onClick = { renderMode = "crop"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_crop")) { Text("Crop") }
                                }
                            } else {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TextButton(
                                        onClick = { renderMode = "trim"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_trim")
                                    ) { Text("Potong") }
                                    TextButton(
                                        onClick = { renderMode = "speed"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_speed")
                                    ) { Text("Kecepatan") }
                                    TextButton(
                                        onClick = { renderMode = "crop"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_crop")
                                    ) { Text("Crop") }
                                }
                                if (renderMode == "crop") {
                                    OutlinedTextField(renderX, { renderX = it }, label = { Text("Posisi X (piksel)") },
                                        modifier = Modifier.fillMaxWidth().testTag("render_crop_x"), singleLine = true)
                                    OutlinedTextField(renderY, { renderY = it }, label = { Text("Posisi Y (piksel)") },
                                        modifier = Modifier.fillMaxWidth().testTag("render_crop_y"), singleLine = true)
                                } else if (renderMode == "speed") {
                                    OutlinedTextField(renderSpeed, { renderSpeed = it },
                                        label = { Text("Kecepatan (0.5–2.0×)") },
                                        modifier = Modifier.fillMaxWidth().testTag("render_speed"), singleLine = true)
                                } else {
                                    OutlinedTextField(renderStart, { renderStart = it }, label = { Text("Mulai (detik)") },
                                        modifier = Modifier.fillMaxWidth().testTag("render_start"), singleLine = true)
                                    OutlinedTextField(renderDuration, { renderDuration = it }, label = { Text("Durasi (detik)") },
                                        modifier = Modifier.fillMaxWidth().testTag("render_duration"), singleLine = true)
                                }
                            }
                            if (renderMode == "crop" && asset.kind == "image") {
                                OutlinedTextField(renderX, { renderX = it }, label = { Text("Posisi X (piksel)") },
                                    modifier = Modifier.fillMaxWidth().testTag("render_crop_x"), singleLine = true)
                                OutlinedTextField(renderY, { renderY = it }, label = { Text("Posisi Y (piksel)") },
                                    modifier = Modifier.fillMaxWidth().testTag("render_crop_y"), singleLine = true)
                            }
                            OutlinedTextField(renderWidth, { renderWidth = it },
                                label = { Text(if (renderMode == "crop") "Lebar crop (piksel)" else "Lebar (piksel, opsional)") },
                                modifier = Modifier.fillMaxWidth().testTag("render_width"), singleLine = true)
                            OutlinedTextField(renderHeight, { renderHeight = it },
                                label = { Text(if (renderMode == "crop") "Tinggi crop (piksel)" else "Tinggi (piksel, opsional)") },
                                modifier = Modifier.fillMaxWidth().testTag("render_height"), singleLine = true)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Button(onClick = { renderSelected() }, enabled = !loading && !rendering) {
                                    Text(if (rendering) "Merender…" else "Render sekarang")
                                }
                                TextButton(onClick = { renderTarget = null; renderStatus = "" }, enabled = !rendering) { Text("Tutup") }
                            }
                            Text("Hasil render disimpan sebagai media baru di Project ini dan diperiksa ukuran, dimensi, durasi, serta checksum.",
                                style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                if (renderStatus.isNotBlank()) Text(renderStatus, style = MaterialTheme.typography.bodySmall)
                Text("Media Library Workspace", style = MaterialTheme.typography.titleMedium)
                Button(onClick = { loadLibrary() }, enabled = !loading) { Text("Muat Library Workspace") }
                libraryMedia.forEach { row ->
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Column(Modifier.weight(1f)) {
                            Text(row.title, style = MaterialTheme.typography.bodyMedium)
                            Text(row.subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            TextButton(onClick = { rightsTarget = row; rightsStatus = "" }, enabled = !loading,
                                modifier = Modifier.testTag("rights_review_open_${row.id}")) { Text("Tinjau hak") }
                            TextButton(onClick = { linkMedia(row) }, enabled = !loading) { Text("Tautkan") }
                        }
                    }
                }
                rightsTarget?.let { asset ->
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Review hak pakai: ${asset.title}", style = MaterialTheme.typography.titleSmall)
                            Text("Pilih status setelah memeriksa sumber dan lisensinya. Status verified wajib lisensi dan bukti.",
                                style = MaterialTheme.typography.bodySmall)
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                listOf(
                                    "verified" to "Terverifikasi",
                                    "partially_verified" to "Sebagian",
                                    "unknown" to "Belum diketahui",
                                    "restricted" to "Dibatasi",
                                    "not_permitted" to "Tidak diizinkan",
                                ).forEach { (value, label) ->
                                    TextButton(onClick = { rightsDecision = value; rightsStatus = "" },
                                        modifier = Modifier.testTag("rights_decision_$value")) {
                                        Text(if (rightsDecision == value) "• $label" else label)
                                    }
                                }
                            }
                            OutlinedTextField(rightsLicense, { rightsLicense = it },
                                label = { Text("Lisensi") }, modifier = Modifier.fillMaxWidth().testTag("rights_license"), singleLine = true)
                            OutlinedTextField(rightsAttribution, { rightsAttribution = it },
                                label = { Text("Atribusi") }, modifier = Modifier.fillMaxWidth().testTag("rights_attribution"), singleLine = true)
                            OutlinedTextField(rightsEvidence, { rightsEvidence = it },
                                label = { Text("Bukti review (sumber/lisensi)") }, modifier = Modifier.fillMaxWidth().testTag("rights_evidence"))
                            OutlinedTextField(rightsReviewer, { rightsReviewer = it },
                                label = { Text("Reviewer") }, modifier = Modifier.fillMaxWidth().testTag("rights_reviewer"), singleLine = true)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Button(onClick = { reviewAssetRights(asset) }, enabled = !loading,
                                    modifier = Modifier.testTag("rights_save")) { Text("Simpan review hak") }
                                TextButton(onClick = { rightsTarget = null; rightsStatus = "" }, enabled = !loading) { Text("Tutup") }
                            }
                            if (rightsStatus.isNotBlank()) Text(rightsStatus, style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.testTag("rights_status"))
                        }
                    }
                }
            }
        }

        }
        if (activeLibraryTab == "Editing") {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Editing Project", style = MaterialTheme.typography.titleMedium)
                Text("Simpan struktur edit non-destruktif dari satu media. Render timeline menggabungkan track visual dasar, overlay media, lapisan teks/caption, transisi xfade, campuran audio dengan ducking dan target loudness. Preview 5 detik memakai batas durasi dan resolusi 640 px. Keyframe dijalankan untuk x, y, opacity overlay dan gain audio clip.",
                    style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(editTitle, { editTitle = it }, label = { Text("Nama Edit Project") },
                    modifier = Modifier.fillMaxWidth().testTag("editing_title"), singleLine = true)
                Text("Pilih media sumber", style = MaterialTheme.typography.labelMedium)
                projectMedia.filter { it.kind in setOf("video", "image", "audio") }.forEach { row ->
                    TextButton(onClick = { editAsset = row; editSummary = "" },
                        modifier = Modifier.fillMaxWidth().testTag("editing_asset_${row.id}")) {
                        Text(if (editAsset?.id == row.id) "• ${row.title} · ${row.kind}" else "${row.title} · ${row.kind}")
                    }
                }
                OutlinedTextField(editDuration, { editDuration = it }, label = { Text("Durasi clip (detik)") },
                    modifier = Modifier.fillMaxWidth().testTag("editing_duration"), singleLine = true)
                Button(onClick = { createEditProject() }, enabled = !loading && editAsset != null,
                    modifier = Modifier.testTag("editing_create")) { Text("Buat Edit Project") }
                Button(onClick = { loadEditProjects() }, enabled = !loading,
                    modifier = Modifier.testTag("editing_load")) { Text("Muat Edit Project") }
                Button(onClick = { buildEditFromScenePlan() }, enabled = !loading,
                    modifier = Modifier.testTag("editing_build_scene_plan")) { Text("Build dari Scene Plan") }
                Text("Build membuat Edit Project multi-clip baru dari Scene Plan terbaru. Edit Project lama tidak diubah.",
                    style = MaterialTheme.typography.bodySmall)
                Button(onClick = { planAdaptiveEdit() }, enabled = !loading,
                    modifier = Modifier.testTag("editing_plan_adaptive")) { Text("Rencanakan edit adaptif") }
                Button(onClick = { saveAdaptivePlan() }, enabled = !loading && editAdaptivePlan != null,
                    modifier = Modifier.testTag("editing_save_plan")) { Text("Simpan rencana edit") }
                Text("Rencana adaptif memakai Scene Plan terbaru dan jenis konten Concept/treatment. Rencana tidak disimpan otomatis.",
                    style = MaterialTheme.typography.bodySmall)
                if (editAdaptiveSummary.isNotBlank()) Text(editAdaptiveSummary, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_adaptive_summary"))
                if (editBuildSummary.isNotBlank()) Text(editBuildSummary, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_build_summary"))
                OutlinedTextField(
                    editVariantDestination, { editVariantDestination = it },
                    label = { Text("Destinasi platform (youtube_shorts, instagram_reels, tiktok, youtube_long, instagram_feed, instagram_carousel, article_document)") },
                    modifier = Modifier.fillMaxWidth().testTag("editing_variant_destination"), singleLine = true
                )
                if (editVariantSummary.isNotBlank()) Text(editVariantSummary, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_variant_summary"))
                editProjects.forEach { project ->
                    val id = project.optString("id")
                    val tracks = project.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                    val clipCount = (0 until tracks.length()).sumOf { tracks.optJSONObject(it)?.optJSONArray("clips")?.length() ?: 0 }
                    Column(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                        Text(project.optString("title"), style = MaterialTheme.typography.bodyMedium)
                        Text("Revisi ${project.optInt("revision")} · ${tracks.length()} track · ${clipCount} clip",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                        TextButton(onClick = { loadEditRevisions(id) }, enabled = !loading,
                            modifier = Modifier.testTag("editing_history_${id}")) { Text("Riwayat revisi") }
                        TextButton(onClick = { appendEditClip(id) }, enabled = !loading && editAsset != null,
                            modifier = Modifier.testTag("editing_append_${id}")) { Text("Tambah clip terpilih") }
                        TextButton(onClick = { loadEditTimeline(id) }, enabled = !loading,
                            modifier = Modifier.testTag("editing_timeline_${id}")) { Text("Kelola timeline") }
                        TextButton(onClick = { loadEditBuilds(id) }, enabled = !loading,
                            modifier = Modifier.testTag("editing_builds_${id}")) { Text("Riwayat build") }
                        TextButton(onClick = { renderEditTimeline(id) }, enabled = !loading && !editRendering && !rendering,
                            modifier = Modifier.testTag("editing_render_${id}")) {
                            Text(if (editRendering) "Merender timeline…" else "Render timeline")
                        }
                        TextButton(onClick = { renderEditTimeline(id, preview = true) },
                            enabled = !loading && !editRendering && !rendering,
                            modifier = Modifier.testTag("editing_preview_${id}")) {
                            Text("Preview 5 dtk")
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            TextButton(onClick = { queueRenderJob(id) }, enabled = !loading && !rendering,
                                modifier = Modifier.testTag("editing_queue_${id}")) {
                                Text("Antrikan render")
                            }
                            TextButton(onClick = { queueRenderJob(id, preview = true) }, enabled = !loading && !rendering,
                                modifier = Modifier.testTag("editing_queue_preview_${id}")) {
                                Text("Antrikan preview 5 dtk")
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            TextButton(onClick = { createEditVariant(id) }, enabled = !loading,
                                modifier = Modifier.testTag("editing_variant_${id}")) {
                                Text("Buat varian platform")
                            }
                            TextButton(onClick = { loadEditVariants(id) }, enabled = !loading,
                                modifier = Modifier.testTag("editing_variants_${id}")) {
                                Text("Lihat varian")
                            }
                        }
                    }
                }
                Text("Antrean render", style = MaterialTheme.typography.labelMedium)
                Button(onClick = { loadRenderQueue(selectedEditId) }, enabled = !loading,
                    modifier = Modifier.testTag("editing_queue_refresh")) { Text("Muat antrean") }
                editQueueJobs.forEach { job ->
                    val jobId = job.optString("id")
                    val output = job.optJSONObject("output") ?: JSONObject()
                    Column(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
                        Text(
                            "${job.optString("status")} · ${job.optString("job_kind")} · " +
                                "${job.optString("edit_project_id").take(8)}…",
                            style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.testTag("editing_queue_row_$jobId")
                        )
                        if (job.optString("error").isNotBlank()) {
                            Text("Catatan: ${job.optString("error")}", style = MaterialTheme.typography.bodySmall)
                        }
                        if (output.optString("asset_id").isNotBlank()) {
                            Text("Hasil: ${output.optString("asset_id").take(8)}…", style = MaterialTheme.typography.bodySmall)
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (job.optBoolean("cancellable")) {
                                TextButton(onClick = { cancelRenderJob(jobId) }, enabled = !loading,
                                    modifier = Modifier.testTag("editing_queue_cancel_$jobId")) { Text("Batalkan") }
                            }
                            if (job.optBoolean("retryable")) {
                                TextButton(onClick = { retryRenderJob(jobId) }, enabled = !loading,
                                    modifier = Modifier.testTag("editing_queue_retry_$jobId")) { Text("Coba lagi") }
                            }
                        }
                    }
                }
                if (editQueueStatus.isNotBlank()) Text(editQueueStatus, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_queue_status"))
                if (selectedEditId.isNotBlank()) {
                    Text("Caption & SRT", style = MaterialTheme.typography.labelMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Button(onClick = { generateEditCaptions(selectedEditId) }, enabled = !loading,
                            modifier = Modifier.testTag("editing_generate_captions")) { Text("Buat caption dari Script") }
                        TextButton(onClick = { exportEditSrt(selectedEditId) }, enabled = !loading && !editCaptionExporting,
                            modifier = Modifier.testTag("editing_export_srt")) {
                            Text(if (editCaptionExporting) "Menyiapkan…" else "Ekspor SRT")
                        }
                    }
                    if (editCaptionStatus.isNotBlank()) Text(editCaptionStatus, style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.testTag("editing_caption_status"))
                }
                val loadedTimeline = editTimeline?.takeIf { it.optString("id") == selectedEditId }
                val timelineTracks = loadedTimeline?.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                if (timelineTracks.length() > 0) {
                    Text("Timeline · revisi ${loadedTimeline?.optInt("revision") ?: 0}", style = MaterialTheme.typography.labelMedium)
                    for (ti in 0 until timelineTracks.length()) {
                        val track = timelineTracks.optJSONObject(ti) ?: continue
                        val trackId = track.optString("id")
                        val clips = track.optJSONArray("clips") ?: JSONArray()
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(
                                    "${track.optString("name")} · ${track.optString("track_type")} · ${clips.length()} clip" +
                                        (if (track.optBoolean("muted")) " · mute" else "") +
                                        (if (track.optBoolean("locked")) " · terkunci" else ""),
                                    style = MaterialTheme.typography.bodyMedium
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    TextButton(
                                        onClick = { updateEditTrackField(trackId, "muted", !track.optBoolean("muted")) },
                                        enabled = !loading,
                                        modifier = Modifier.testTag("editing_track_mute_$trackId")
                                    ) { Text(if (track.optBoolean("muted")) "Buka mute" else "Mute") }
                                    TextButton(
                                        onClick = { updateEditTrackField(trackId, "locked", !track.optBoolean("locked")) },
                                        enabled = !loading,
                                        modifier = Modifier.testTag("editing_track_lock_$trackId")
                                    ) { Text(if (track.optBoolean("locked")) "Buka kunci" else "Kunci") }
                                    if (editSelectedClipId.isNotBlank() &&
                                        clipFitsTrack(editSelectedClipType, track.optString("track_type"))) {
                                        TextButton(
                                            onClick = { moveEditClipToTrack(trackId) },
                                            enabled = !loading,
                                            modifier = Modifier.testTag("editing_move_to_$trackId")
                                        ) { Text("Pindah ke sini") }
                                    }
                                }
                                for (ci in 0 until clips.length()) {
                                    val clip = clips.optJSONObject(ci) ?: continue
                                    val clipId = clip.optString("id")
                                    val clipStart = clip.optLong("start_ms")
                                    val clipEnd = clipStart + clip.optLong("duration_ms")
                                    Column {
                                        Text(
                                            "${clip.optString("title").ifBlank { clip.optString("clip_type") }} · " +
                                                "${clip.optString("clip_type")} · $clipStart–$clipEnd ms",
                                            style = MaterialTheme.typography.bodySmall
                                        )
                                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                            TextButton(
                                                onClick = { selectEditClip(trackId, clip) },
                                                modifier = Modifier.testTag("editing_clip_$clipId")
                                            ) { Text(if (editSelectedClipId == clipId) "• Dipilih" else "Pilih") }
                                            TextButton(
                                                onClick = { moveEditClip(ci - 1) },
                                                enabled = !loading && ci > 0 && editSelectedClipId == clipId,
                                                modifier = Modifier.testTag("editing_clip_earlier_$clipId")
                                            ) { Text("Mundur") }
                                            TextButton(
                                                onClick = { moveEditClip(ci + 1) },
                                                enabled = !loading && ci < clips.length() - 1 && editSelectedClipId == clipId,
                                                modifier = Modifier.testTag("editing_clip_later_$clipId")
                                            ) { Text("Maju") }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("video" to "Video", "audio" to "Audio", "image" to "Gambar", "graphics" to "Grafis", "text" to "Teks").forEach { (type, label) ->
                            TextButton(
                                onClick = { editNewTrackType = type },
                                enabled = !loading,
                                modifier = Modifier.testTag("editing_new_track_$type")
                            ) { Text(if (editNewTrackType == type) "• $label" else label) }
                        }
                    }
                    Button(
                        onClick = { addEditTrack() },
                        enabled = !loading,
                        modifier = Modifier.testTag("editing_track_add")
                    ) { Text("Tambah track kosong") }
                    Text("Target loudness campuran (LUFS, -40 sampai -5)", style = MaterialTheme.typography.labelMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedTextField(
                            editLoudnessTarget, { editLoudnessTarget = it },
                            label = { Text("Contoh: -16") },
                            modifier = Modifier.weight(1f).testTag("editing_loudness_target"), singleLine = true
                        )
                        Button(
                            onClick = { applyEditLoudnessTarget() },
                            enabled = !loading && selectedEditId.isNotBlank(),
                            modifier = Modifier.testTag("editing_apply_loudness")
                        ) { Text("Simpan") }
                    }
                    Text("Lapisan teks / caption", style = MaterialTheme.typography.labelMedium)
                    OutlinedTextField(
                        editTextContent, { editTextContent = it },
                        label = { Text("Teks overlay") },
                        modifier = Modifier.fillMaxWidth().testTag("editing_text_content")
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            editTextStart, { editTextStart = it },
                            label = { Text("Mulai dtk (default 0)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_start"), singleLine = true
                        )
                        OutlinedTextField(
                            editTextDuration, { editTextDuration = it },
                            label = { Text("Durasi dtk (default 3)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_duration"), singleLine = true
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            editTextFontSize, { editTextFontSize = it },
                            label = { Text("Font (default 32)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_font_size"), singleLine = true
                        )
                        OutlinedTextField(
                            editTextColor, { editTextColor = it },
                            label = { Text("Warna (default #ffffff)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_color"), singleLine = true
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            editTextX, { editTextX = it },
                            label = { Text("X (default 0,08)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_x"), singleLine = true
                        )
                        OutlinedTextField(
                            editTextY, { editTextY = it },
                            label = { Text("Y (default 0,8)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_y"), singleLine = true
                        )
                        OutlinedTextField(
                            editTextOpacity, { editTextOpacity = it },
                            label = { Text("Opacity (default 1)") },
                            modifier = Modifier.weight(1f).testTag("editing_text_opacity"), singleLine = true
                        )
                    }
                    Button(
                        onClick = { addEditTextLayer() },
                        enabled = !loading && selectedEditId.isNotBlank(),
                        modifier = Modifier.testTag("editing_add_text")
                    ) { Text("Tambah teks ke timeline") }
                    if (editAsset?.kind in setOf("video", "image")) {
                        Text("Overlay media terpilih · ${editAsset?.title}", style = MaterialTheme.typography.labelMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            OutlinedTextField(
                                editOverlayStart, { editOverlayStart = it },
                                label = { Text("Mulai dtk (default 0)") },
                                modifier = Modifier.weight(1f).testTag("editing_overlay_start"), singleLine = true
                            )
                            OutlinedTextField(
                                editOverlayDuration, { editOverlayDuration = it },
                                label = { Text("Durasi dtk (default 3)") },
                                modifier = Modifier.weight(1f).testTag("editing_overlay_duration"), singleLine = true
                            )
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            OutlinedTextField(
                                editOverlayScale, { editOverlayScale = it },
                                label = { Text("Skala (default 0,35)") },
                                modifier = Modifier.weight(1f).testTag("editing_overlay_scale"), singleLine = true
                            )
                            OutlinedTextField(
                                editOverlayX, { editOverlayX = it },
                                label = { Text("X (default 0,6)") },
                                modifier = Modifier.weight(1f).testTag("editing_overlay_x"), singleLine = true
                            )
                            OutlinedTextField(
                                editOverlayY, { editOverlayY = it },
                                label = { Text("Y (default 0,6)") },
                                modifier = Modifier.weight(1f).testTag("editing_overlay_y"), singleLine = true
                            )
                        }
                        OutlinedTextField(
                            editOverlayOpacity, { editOverlayOpacity = it },
                            label = { Text("Opacity overlay (default 1)") },
                            modifier = Modifier.fillMaxWidth().testTag("editing_overlay_opacity"), singleLine = true
                        )
                        Button(
                            onClick = { addEditOverlayLayer() },
                            enabled = !loading && selectedEditId.isNotBlank(),
                            modifier = Modifier.testTag("editing_add_overlay")
                        ) { Text("Tambah overlay media") }
                    }
                    if (editSelectedClipId.isNotBlank()) {
                        Text("Clip terpilih: ${editSelectedClipId.take(8)}…", style = MaterialTheme.typography.bodySmall)
                        OutlinedTextField(
                            editSplitAt, { editSplitAt = it },
                            label = { Text("Posisi split (detik dari awal clip)") },
                            modifier = Modifier.fillMaxWidth().testTag("editing_split_at"), singleLine = true
                        )
                        Button(
                            onClick = { splitEditClip() },
                            enabled = !loading && editSelectedTrackId.isNotBlank(),
                            modifier = Modifier.testTag("editing_split")
                        ) { Text("Split clip") }
                        OutlinedTextField(
                            editTrimDuration, { editTrimDuration = it },
                            label = { Text("Durasi baru clip (detik)") },
                            modifier = Modifier.fillMaxWidth().testTag("editing_trim_duration"), singleLine = true
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = { trimEditClip() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_trim")
                            ) { Text("Potong clip") }
                            TextButton(
                                onClick = { removeEditClip() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_remove")
                            ) { Text("Hapus clip") }
                        }
                        if (editSelectedClipType in setOf("video", "audio")) {
                            Text("Audio clip", style = MaterialTheme.typography.labelMedium)
                            OutlinedTextField(
                                editClipGain, { editClipGain = it },
                                label = { Text("Gain (dB, -60 sampai 24)") },
                                modifier = Modifier.fillMaxWidth().testTag("editing_clip_gain"), singleLine = true
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                OutlinedTextField(
                                    editClipFadeIn, { editClipFadeIn = it },
                                    label = { Text("Fade masuk (dtk)") },
                                    modifier = Modifier.weight(1f).testTag("editing_clip_fade_in"), singleLine = true
                                )
                                OutlinedTextField(
                                    editClipFadeOut, { editClipFadeOut = it },
                                    label = { Text("Fade keluar (dtk)") },
                                    modifier = Modifier.weight(1f).testTag("editing_clip_fade_out"), singleLine = true
                                )
                            }
                            Button(
                                onClick = { updateEditClipAudio() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_clip_update")
                            ) { Text("Simpan audio clip") }
                        }
                        if (editSelectedClipType in setOf("video", "image", "graphic", "text")) {
                            Text(
                                if (editSelectedClipType == "text") "Properti teks terpilih" else "Properti overlay terpilih",
                                style = MaterialTheme.typography.labelMedium
                            )
                            if (editSelectedClipType == "text") {
                                OutlinedTextField(
                                    editTextContent, { editTextContent = it },
                                    label = { Text("Teks") },
                                    modifier = Modifier.fillMaxWidth().testTag("editing_visual_text")
                                )
                            } else {
                                OutlinedTextField(
                                    editOverlayScale, { editOverlayScale = it },
                                    label = { Text("Skala (0,05–1)") },
                                    modifier = Modifier.fillMaxWidth().testTag("editing_visual_scale"), singleLine = true
                                )
                            }
                            Button(
                                onClick = { updateEditVisualProps() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_clip_update_visual")
                            ) { Text("Simpan properti lapisan") }
                            Text("Transisi ke clip berikutnya", style = MaterialTheme.typography.labelMedium)
                            OutlinedTextField(
                                editTransitionDuration, { editTransitionDuration = it },
                                label = { Text("Durasi transisi (detik, 0 = hapus)") },
                                modifier = Modifier.fillMaxWidth().testTag("editing_transition_duration"), singleLine = true
                            )
                            Button(
                                onClick = { updateEditTransition() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_clip_update_transition")
                            ) { Text("Simpan transisi") }
                        }
                        if (editSelectedClipType in setOf("video", "audio", "image", "graphic")) {
                            Text("Keyframe properti", style = MaterialTheme.typography.labelMedium)
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                listOf("x" to "X", "y" to "Y", "opacity" to "Opacity", "gain_db" to "Gain dB").forEach { (property, label) ->
                                    TextButton(
                                        onClick = { editKeyframeProperty = property },
                                        enabled = !loading,
                                        modifier = Modifier.testTag("editing_keyframe_prop_$property")
                                    ) { Text(if (editKeyframeProperty == property) "• $label" else label) }
                                }
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                OutlinedTextField(
                                    editKeyframeTime, { editKeyframeTime = it },
                                    label = { Text("Waktu (dtk)") },
                                    modifier = Modifier.weight(1f).testTag("editing_keyframe_time"), singleLine = true
                                )
                                OutlinedTextField(
                                    editKeyframeValue, { editKeyframeValue = it },
                                    label = { Text("Nilai") },
                                    modifier = Modifier.weight(1f).testTag("editing_keyframe_value"), singleLine = true
                                )
                            }
                            OutlinedTextField(
                                editKeyframeInterpolation, { editKeyframeInterpolation = it },
                                label = { Text("Interpolasi (linear/hold/ease_in/ease_out/ease_in_out)") },
                                modifier = Modifier.fillMaxWidth().testTag("editing_keyframe_interpolation"), singleLine = true
                            )
                            Button(
                                onClick = { addEditKeyframe() },
                                enabled = !loading && editSelectedTrackId.isNotBlank(),
                                modifier = Modifier.testTag("editing_add_keyframe")
                            ) { Text("Tambah keyframe") }
                        }
                        Text("Split, potong, dan properti clip menyimpan revisi baru; clip setelahnya dirapatkan. Render timeline memakai track visual dasar berurutan, overlay media, lapisan teks, dan transisi xfade. Preview 5 detik membatasi durasi dan resolusi 640 px. Keyframe dijalankan untuk x, y, opacity overlay media dan gain_db clip audio/video; keyframe scale, teks, dan ducking UI belum ada (ducking tersedia lewat Bridge/MCP).",
                            style = MaterialTheme.typography.bodySmall)
                    }
                }
                if (editRenderStatus.isNotBlank()) Text(editRenderStatus, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_render_status"))
                if (editOutputAssetId.isNotBlank() || editOutputStatus.isNotBlank()) {
                    Button(onClick = { openEditOutput() },
                        enabled = !editOutputOpening && editOutputAssetId.isNotBlank(),
                        modifier = Modifier.testTag("editing_play_output")) {
                        Text(if (editOutputOpening) "Mengunduh hasil…" else "Putar hasil render")
                    }
                }
                if (editOutputStatus.isNotBlank()) Text(editOutputStatus, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_output_status"))
                if (editBuildHistory.isNotBlank()) Text(editBuildHistory, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_build_history"))
                if (selectedEditId.isNotBlank()) editRevisions.forEach { revision ->
                    val number = revision.optInt("revision")
                    val currentRevision = editProjects.firstOrNull { it.optString("id") == selectedEditId }
                        ?.optInt("revision") ?: 0
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        TextButton(onClick = { restoreEditRevision(selectedEditId, number) },
                            enabled = !loading && number > 0,
                            modifier = Modifier.testTag("editing_restore_${number}")) {
                            Text("Pulihkan revisi ${number}")
                        }
                        if (currentRevision > number && number > 0) {
                            TextButton(onClick = { compareEditRevision(selectedEditId, number, currentRevision) },
                                enabled = !loading,
                                modifier = Modifier.testTag("editing_compare_${number}")) {
                                Text("Bandingkan dengan revisi $currentRevision")
                            }
                        }
                    }
                }
                if (editSummary.isNotBlank()) Text(editSummary, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.testTag("editing_summary"))
            }
        }
        }
    }
}
