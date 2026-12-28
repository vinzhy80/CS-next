package app.csnext.diagnostic

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** Working reference and research register backed by the existing Bridge domain. */
class ResearchActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val url = prefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        val token = prefs.getString("bridge_token", "") ?: ""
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
                Surface(Modifier.fillMaxSize()) {
                    ResearchScreen(url, token, workspaceId, projectId, workspaceName, projectTitle)
                }
            }
        }
    }
}

@Composable
private fun ResearchScreen(url: String, token: String, workspaceId: String, projectId: String, workspaceName: String, projectTitle: String) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val references = remember { mutableStateListOf<JSONObject>() }
    val research = remember { mutableStateListOf<JSONObject>() }
    var title by remember { mutableStateOf("") }
    var sourceUrl by remember { mutableStateOf("") }
    var creator by remember { mutableStateOf("") }
    var notes by remember { mutableStateOf("") }
    var claim by remember { mutableStateOf("") }
    var assessment by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("Referensi dan Research Project.") }
    var loading by remember { mutableStateOf(false) }
    var selectedResearchTab by remember { mutableStateOf("Referensi") }

    fun base() = JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
    fun load() {
        scope.launch {
            loading = true
            try {
                val c = CsBridgeClient(url, token)
                val pair = withContext(Dispatchers.IO) {
                    Pair(c.execute("reference.list", base()), c.execute("research.list", base()))
                }
                references.clear()
                val refs = pair.first.optJSONArray("references")
                if (refs != null) for (i in 0 until refs.length()) refs.optJSONObject(i)?.let { references.add(it) }
                research.clear()
                val items = pair.second.optJSONArray("research")
                if (items != null) for (i in 0 until items.length()) items.optJSONObject(i)?.let { research.add(it) }
                status = "${references.size} referensi · ${research.size} klaim Research"
            } catch (e: Exception) { status = "Gagal memuat data: ${e.message}" }
            finally { loading = false }
        }
    }
    fun captureMedia(referenceId: String) {
        scope.launch {
            loading = true
            try {
                val c = CsBridgeClient(url, token)
                val capture = withContext(Dispatchers.IO) {
                    c.execute("reference.capture_media", base().put("id", referenceId))
                }
                val inspection = capture.optJSONObject("inspection")
                val prepared = inspection?.optString("state") == "prepared_for_multimodal_agent"
                val refreshed = withContext(Dispatchers.IO) {
                    c.execute("reference.get", base().put("id", referenceId))
                }
                val index = references.indexOfFirst { it.optString("id") == referenceId }
                if (index >= 0) references[index] = refreshed
                status = if (prepared) {
                    "Media berhasil disiapkan. Analisis semantik visual/audio masih menunggu agent."
                } else {
                    "Capture selesai, tetapi media belum siap untuk analisis multimodal."
                }
            } catch (e: Exception) {
                status = "Gagal menyiapkan media: ${e.message}"
            } finally { loading = false }
        }
    }
    LaunchedEffect(Unit) { load() }
    DisposableEffect(context) {
        val owner = context as? LifecycleOwner
        var hasObservedResume = false
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                if (hasObservedResume) load() else hasObservedResume = true
            }
        }
        owner?.lifecycle?.addObserver(observer)
        onDispose { owner?.lifecycle?.removeObserver(observer) }
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        TextButton(onClick = { (context as? Activity)?.finish() }) { Text("‹ Kembali ke Project") }
        if (projectTitle.isNotBlank()) {
            Text(
                listOf(workspaceName, projectTitle).filter { it.isNotBlank() }.joinToString(" · "),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.secondary
            )
        }
                Text("Research", style = MaterialTheme.typography.headlineMedium)
        Text("Kumpulkan sumber dan verifikasi klaim dalam satu ruang kerja.", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.secondary)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("Referensi", "Klaim").forEach { tab ->
                if (selectedResearchTab == tab) Button(onClick = { selectedResearchTab = tab }) { Text(tab) }
                else TextButton(onClick = { selectedResearchTab = tab }) { Text(tab) }
            }
            TextButton(onClick = { load() }, enabled = !loading) { Text("Perbarui") }
        }
        if (loading) Text("Memuat data…", style = MaterialTheme.typography.bodySmall)
        if (selectedResearchTab == "Referensi") {
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Tambah referensi", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(title, { title = it }, label = { Text("Judul sumber") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(sourceUrl, { sourceUrl = it }, label = { Text("URL sumber") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(creator, { creator = it }, label = { Text("Kreator / penerbit") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(notes, { notes = it }, label = { Text("Catatan") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                Button(onClick = {
                    scope.launch {
                        loading = true
                        try {
                            val input = base().put("title", title.trim()).put("source_url", sourceUrl.trim())
                                .put("creator", creator.trim()).put("notes", notes.trim())
                            withContext(Dispatchers.IO) { CsBridgeClient(url, token).execute("reference.create", input) }
                            title = ""; sourceUrl = ""; creator = ""; notes = ""
                            load()
                            status = "Referensi disimpan."
                        } catch (e: Exception) { status = "Gagal menyimpan referensi: ${e.message}" }
                        finally { loading = false }
                    }
                }, enabled = title.isNotBlank() && !loading) { Text("Simpan referensi") }
            }
        }
        Text("Daftar referensi", style = MaterialTheme.typography.titleLarge)
        if (references.isEmpty()) Text("Belum ada referensi.")
        references.forEach { ref ->
            val analysis = ref.optJSONObject("analysis")
            val inspection = analysis?.optJSONObject("media_inspection")
            val coverage = inspection?.optJSONObject("coverage")
            val visual = coverage?.optJSONObject("visual")
            val frames = visual?.optJSONArray("frames")
            val frameCount = frames?.length() ?: 0
            val audio = coverage?.optJSONObject("audio")
            val mediaState = inspection?.optString("state").orEmpty()
            val semanticState = inspection?.optString("semantic_analysis_state").orEmpty()
            val payloadDelivery = inspection?.optJSONObject("payload_delivery")
            val visualDelivery = payloadDelivery?.optJSONObject("visual")
            val audioDelivery = payloadDelivery?.optJSONObject("audio")
            val sections = analysis?.optJSONObject("sections")
            var showAnalysis by remember(ref.optString("id")) { mutableStateOf(false) }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    Text(ref.optString("title"), style = MaterialTheme.typography.titleMedium)
                    Text(ref.optString("source_url"), style = MaterialTheme.typography.bodySmall)
                    if (ref.optString("creator").isNotBlank()) Text(ref.optString("creator"), style = MaterialTheme.typography.bodySmall)
                    if (inspection != null) {
                        Text("Persiapan media: ${mediaState.ifBlank { "status tidak tersedia" }}", style = MaterialTheme.typography.bodySmall)
                        Text("Visual: $frameCount frame · Audio: ${audio?.optString("state") ?: "belum diperiksa"}", style = MaterialTheme.typography.bodySmall)
                        Text("Analisis AI: ${semanticState.ifBlank { "belum dimulai" }}", style = MaterialTheme.typography.bodySmall)
                        if (payloadDelivery != null) {
                            Text(
                                "Payload ke model: visual ${visualDelivery?.optInt("delivered_assets", 0) ?: 0}/${visualDelivery?.optInt("expected_assets", 0) ?: 0} · audio ${audioDelivery?.optInt("delivered_assets", 0) ?: 0}/${audioDelivery?.optInt("expected_assets", 0) ?: 0} · ${payloadDelivery.optString("overall_state", "unknown")}",
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                    } else {
                        Text("Media belum disiapkan untuk analisis.", style = MaterialTheme.typography.bodySmall)
                    }
                    if (ref.optString("source_url").isNotBlank()) {
                        TextButton(onClick = { captureMedia(ref.optString("id")) }, enabled = !loading) {
                            Text(if (mediaState == "prepared_for_multimodal_agent") "Siapkan ulang media" else "Siapkan media untuk analisis")
                        }
                    }
                    if (semanticState in setOf("completed", "partial") && sections != null) {
                        Text(
                            if (semanticState == "partial") "HASIL ANALISIS PARSIAL — cakupan media tidak lengkap"
                            else "HASIL ANALISIS",
                            style = MaterialTheme.typography.labelMedium,
                            color = if (semanticState == "partial") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
                        )
                        TextButton(onClick = { showAnalysis = !showAnalysis }) {
                            Text(if (showAnalysis) "Tutup hasil analisis" else "Lihat hasil analisis")
                        }
                        if (showAnalysis) {
                            if (payloadDelivery != null) {
                                Text("Status pengiriman bukti ke model", style = MaterialTheme.typography.titleSmall)
                                Text(payloadDelivery.toString(2), style = MaterialTheme.typography.bodySmall)
                            }
                            val sectionLabels = listOf(
                                "coverage_and_limitations" to "Cakupan dan batasan",
                                "visual_observations" to "Observasi visual",
                                "audio_observations" to "Observasi audio",
                                "timeline_and_av_relationship" to "Timeline dan hubungan audio-visual",
                                "editing_and_pacing" to "Editing dan pacing",
                                "story_structure_and_delivery" to "Struktur cerita dan penyampaian",
                                "interpretations_with_evidence" to "Interpretasi dan bukti",
                                "unknowns_and_confidence" to "Hal yang belum diketahui dan tingkat keyakinan",
                                "transferable_techniques" to "Teknik yang dapat diterapkan"
                            )
                            sectionLabels.forEach { (key, label) ->
                                if (sections.has(key)) {
                                    Text(label, style = MaterialTheme.typography.titleSmall)
                                    Text(
                                        sections.opt(key)?.let { value ->
                                            when (value) {
                                                is JSONObject -> value.toString(2)
                                                is org.json.JSONArray -> value.toString(2)
                                                else -> value.toString()
                                            }
                                        }.orEmpty(),
                                        style = MaterialTheme.typography.bodySmall
                                    )
                                }
                            }
                        }
                    }
                    if (mediaState == "prepared_for_multimodal_agent" && semanticState != "completed") {
                        TextButton(onClick = {
                            val selectedId = ref.optString("id")
                            val saved = context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit()
                                .putString("workspace_id", workspaceId)
                                .putString("project_id", projectId)
                                .putString("reference_id", selectedId)
                                .commit()
                            if (saved) {
                                context.startActivity(Intent(context, StudioActivity::class.java))
                            } else {
                                status = "Tidak dapat menyimpan referensi aktif untuk Studio."
                            }
                        }, enabled = !loading) {
                            Text("Buka Studio untuk analisis AI")
                        }
                    }
                }
            }
        }
        }
        if (selectedResearchTab == "Klaim") {
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Catat klaim Research", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(claim, { claim = it }, label = { Text("Klaim / fakta yang perlu diverifikasi") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                OutlinedTextField(assessment, { assessment = it }, label = { Text("Penilaian / temuan") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                Button(onClick = {
                    scope.launch {
                        loading = true
                        try {
                            val input = base().put("claim", claim.trim()).put("assessment", assessment.trim()).put("verdict", "unverified")
                            withContext(Dispatchers.IO) { CsBridgeClient(url, token).execute("research.create", input) }
                            claim = ""; assessment = ""
                            load()
                            status = "Klaim Research disimpan sebagai belum terverifikasi."
                        } catch (e: Exception) { status = "Gagal menyimpan Research: ${e.message}" }
                        finally { loading = false }
                    }
                }, enabled = claim.isNotBlank() && !loading) { Text("Simpan klaim") }
            }
        }
        Text("Daftar Research", style = MaterialTheme.typography.titleLarge)
        if (research.isEmpty()) Text("Belum ada klaim Research.")
        research.forEach { item ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(item.optString("claim"), style = MaterialTheme.typography.titleMedium)
                    Text("Status: ${item.optString("verdict", "unverified")}", style = MaterialTheme.typography.bodySmall)
                    if (item.optString("assessment").isNotBlank()) Text(item.optString("assessment"))
                }
            }
        }
        }
        Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
    }
}
