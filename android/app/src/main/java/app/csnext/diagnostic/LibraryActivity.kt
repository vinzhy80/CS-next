package app.csnext.diagnostic

import android.os.Bundle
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
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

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
        val workspaceId = intent.getStringExtra("workspace_id").orEmpty()
        val projectId = intent.getStringExtra("project_id").orEmpty()
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    LibraryScreen(url, token, workspaceId, projectId)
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

@Composable
private fun LibraryScreen(url: String, token: String, workspaceId: String, projectId: String) {
    var status by remember { mutableStateOf("Pilih muat data di bawah.") }
    var loading by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    var galleryQuery by remember { mutableStateOf("") }
    var galleryFilter by remember { mutableStateOf("all") }
    val galleryItems = remember { mutableStateListOf<ListRow>() }
    val jobItems = remember { mutableStateListOf<ListRow>() }
    var jobDetail by remember { mutableStateOf("") }
    val projectMedia = remember { mutableStateListOf<ListRow>() }
    val libraryMedia = remember { mutableStateListOf<ListRow>() }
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

    val performanceAccounts = remember { mutableStateListOf<ListRow>() }
    val performanceContents = remember { mutableStateListOf<ListRow>() }
    var selectedPerformanceAccount by remember { mutableStateOf<ListRow?>(null) }
    var selectedPerformanceContent by remember { mutableStateOf<ListRow?>(null) }
    var performanceContentVariant by remember { mutableStateOf("") }
    var performanceStart by remember { mutableStateOf("") }
    var performanceEnd by remember { mutableStateOf("") }
    var performanceViews by remember { mutableStateOf("") }
    var performanceReach by remember { mutableStateOf("") }
    var performanceLikes by remember { mutableStateOf("") }
    var performanceComments by remember { mutableStateOf("") }
    var performanceShares by remember { mutableStateOf("") }
    var performanceSaves by remember { mutableStateOf("") }
    var performanceAverageViewDuration by remember { mutableStateOf("") }
    var performanceVideoDuration by remember { mutableStateOf("") }
    var performanceSummary by remember { mutableStateOf("") }

    fun client(): CsBridgeClient = CsBridgeClient(url, token)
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
    fun loadAll() = runAsync("Memuat Gallery, Jobs & Media…") { c ->
        val gallery = readGalleryItems(c.execute("gallery.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)
            .put("search", galleryQuery.trim()).apply {
                if (galleryFilter != "all") put("item_type", galleryFilter)
            }).optJSONArray("items"))
        val jobsJson = c.execute("job.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("jobs")
        val jobs = mutableListOf<ListRow>()
        if (jobsJson != null) for (i in 0 until jobsJson.length()) {
            val item = jobsJson.optJSONObject(i) ?: continue
            jobs.add(ListRow(item.optString("id"),
                item.optString("title").ifBlank { item.optString("type") },
                "${item.optString("type")} · ${item.optString("status")}"))
        }
        val media = readAssetRows(c.execute("media.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("assets"))
        "Gallery ${gallery.size} · Jobs ${jobs.size} · Media ${media.size} berhasil dimuat." to {
            galleryItems.clear(); galleryItems.addAll(gallery)
            jobItems.clear(); jobItems.addAll(jobs); jobDetail = ""
            projectMedia.clear(); projectMedia.addAll(media)
        }
    }
    fun loadLibrary() = runAsync("Memuat Media Library Workspace…") { c ->
        val rows = readAssetRows(c.execute("workspace_media.list", JSONObject()
            .put("workspace_id", workspaceId)).optJSONArray("assets"))
        "${rows.size} Media di Library Workspace." to { libraryMedia.clear(); libraryMedia.addAll(rows) }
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
                if (!speed.isFinite() || speed < 0.5 || speed > 2.0) {
                    renderStatus = "Kecepatan harus berupa angka finite antara 0.5× dan 2×."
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
                val startSeconds = if (startText.isBlank()) 0.0 else startText.toDouble()
                val durationSeconds = durationText.toDouble()
                if (!startSeconds.isFinite() || startSeconds < 0.0 || startSeconds > 3600.0) {
                    renderStatus = "Posisi awal harus berupa angka finite antara 0 dan 3600 detik."
                    return
                }
                if (!durationSeconds.isFinite() || durationSeconds < 0.1 || durationSeconds > 3600.0) {
                    renderStatus = "Durasi harus berupa angka finite antara 0.1 dan 3600 detik."
                    return
                }
                options.put("start_seconds", startSeconds)
                options.put("duration_seconds", durationSeconds)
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

    fun loadPerformanceContents() = runAsync("Memuat Content Project…") { c ->
        val source = c.execute("content.list", JSONObject()
            .put("workspace_id", workspaceId).put("project_id", projectId)).optJSONArray("content")
        val rows = mutableListOf<ListRow>()
        if (source != null) for (i in 0 until source.length()) {
            val item = source.optJSONObject(i) ?: continue
            if (item.optString("status") in setOf("rejected", "archived")) continue
            rows.add(ListRow(item.optString("id"), item.optString("title").ifBlank { "Tanpa judul" },
                "${item.optString("content_type")} · ${item.optString("status")}"))
        }
        "${rows.size} Content tersedia untuk atribusi performa." to {
            performanceContents.clear()
            performanceContents.addAll(rows)
            if (selectedPerformanceContent == null || rows.none { it.id == selectedPerformanceContent?.id }) {
                selectedPerformanceContent = null
                performanceContentVariant = ""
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
        val selectedContent = selectedPerformanceContent
        val contentVariant = performanceContentVariant.trim()
        if (performanceVideoDuration.isNotBlank() && (selectedContent == null || contentVariant.isBlank())) {
            status = "Untuk menghitung retention, pilih Content Project dan isi varian kontennya."
            return
        }
        if ((selectedContent != null) != contentVariant.isNotBlank()) {
            status = "Atribusi Content dan varian harus diisi bersama."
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
            listOf(
                "avg_view_duration_seconds" to performanceAverageViewDuration,
                "video_duration_seconds" to performanceVideoDuration,
            ).forEach { (key, raw) ->
                if (raw.isNotBlank()) {
                    val value = raw.trim().toDouble()
                    require(value.isFinite() && value >= 0.0) { "Durasi harus berupa angka finite non-negatif." }
                    if (key == "video_duration_seconds") require(value > 0.0) { "Durasi video harus lebih besar dari nol." }
                    metrics.put(key, value)
                }
            }
        } catch (e: Exception) {
            status = "Metrik harus berupa angka valid dan non-negatif: ${e.message}"
            return
        }
        if (metrics.length() == 0) {
            status = "Isi setidaknya satu metrik sebelum menyimpan."
            return
        }
        runAsync("Menyimpan snapshot performa…") { c ->
            val recordPayload = JSONObject()
                .put("workspace_id", workspaceId).put("account_id", account.id)
                .put("period_start", start).put("period_end", end)
                .put("metrics", metrics).put("source", "manual")
            if (selectedContent != null) {
                recordPayload.put("project_id", projectId)
                    .put("content_id", selectedContent.id)
                    .put("content_variant", contentVariant)
            }
            c.execute("workspace_account.performance.record", recordPayload)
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
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Column {
                Text("CONTENT STUDIO", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                Text("Gallery, Jobs & Media", style = MaterialTheme.typography.headlineSmall)
            }
            TextButton(onClick = { loadAll() }, enabled = !loading) { Text("Muat semua") }
        }
        Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)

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
                    OutlinedTextField(performanceAverageViewDuration, { performanceAverageViewDuration = it },
                        label = { Text("Rata-rata durasi ditonton (detik)") }, modifier = Modifier.fillMaxWidth().testTag("performance_avg_view_duration"), singleLine = true)
                    Button(onClick = { loadPerformanceContents() }, enabled = !loading,
                        modifier = Modifier.testTag("performance_load_contents")) { Text("Muat Content Project untuk atribusi") }
                    performanceContents.forEach { content ->
                        TextButton(onClick = { selectedPerformanceContent = content },
                            modifier = Modifier.fillMaxWidth().testTag("performance_content_${content.id}")) {
                            Text(if (selectedPerformanceContent?.id == content.id) "• ${content.title} · ${content.subtitle}" else "${content.title} · ${content.subtitle}")
                        }
                    }
                    if (selectedPerformanceContent != null) {
                        Text("Content dipilih: ${selectedPerformanceContent?.title}", style = MaterialTheme.typography.bodySmall)
                        OutlinedTextField(performanceContentVariant, { performanceContentVariant = it },
                            label = { Text("Varian konten (mis. Shorts 9:16)") },
                            modifier = Modifier.fillMaxWidth().testTag("performance_content_variant"), singleLine = true)
                        OutlinedTextField(performanceVideoDuration, { performanceVideoDuration = it },
                            label = { Text("Durasi video (detik)") },
                            modifier = Modifier.fillMaxWidth().testTag("performance_video_duration"), singleLine = true)
                    }
                    Text("Persentase rata-rata ditonton hanya dihitung untuk snapshot yang teratribusi ke satu Content dan varian, dengan durasi konten lebih dari nol.",
                        style = MaterialTheme.typography.bodySmall)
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
                        TextButton(onClick = { linkMedia(row) }, enabled = !loading) { Text("Tautkan") }
                    }
                }
            }
        }
    }
}
