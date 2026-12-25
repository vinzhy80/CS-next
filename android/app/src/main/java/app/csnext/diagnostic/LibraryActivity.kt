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
    var renderMode by remember { mutableStateOf("trim") }
    var renderSpeed by remember { mutableStateOf("1.5") }
    var renderStatus by remember { mutableStateOf("") }
    var rendering by remember { mutableStateOf(false) }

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
            if (isImage) {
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

    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Column {
                Text("CONTENT STUDIO", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                Text("Gallery, Jobs & Media", style = MaterialTheme.typography.headlineSmall)
            }
            TextButton(onClick = { loadGallery(); loadJobs(); loadMedia() }, enabled = !loading) { Text("Muat semua") }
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
                                        renderMode = "trim"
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
                                if (asset.kind == "video") {
                                    if (renderMode == "speed") "Render video (ubah kecepatan)" else "Render video (potong durasi)"
                                } else "Render gambar (ubah ukuran)",
                                style = MaterialTheme.typography.titleSmall
                            )
                            Text("Media: ${asset.title}", style = MaterialTheme.typography.bodySmall)
                            if (asset.kind == "video") {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TextButton(
                                        onClick = { renderMode = "trim"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_trim")
                                    ) { Text("Potong") }
                                    TextButton(
                                        onClick = { renderMode = "speed"; renderStatus = "" },
                                        modifier = Modifier.testTag("render_mode_speed")
                                    ) { Text("Kecepatan") }
                                }
                                if (renderMode == "speed") {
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
                            OutlinedTextField(renderWidth, { renderWidth = it }, label = { Text("Lebar (piksel, opsional)") },
                                modifier = Modifier.fillMaxWidth().testTag("render_width"), singleLine = true)
                            OutlinedTextField(renderHeight, { renderHeight = it }, label = { Text("Tinggi (piksel, opsional)") },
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
