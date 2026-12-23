package app.csnext.diagnostic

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
import androidx.compose.runtime.*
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
        val workspaceId = intent.getStringExtra("workspace_id").orEmpty()
        val projectId = intent.getStringExtra("project_id").orEmpty()
        setContent {
            MaterialTheme {
                Surface(Modifier.fillMaxSize()) {
                    ResearchScreen(url, token, workspaceId, projectId)
                }
            }
        }
    }
}

@Composable
private fun ResearchScreen(url: String, token: String, workspaceId: String, projectId: String) {
    val scope = rememberCoroutineScope()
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
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("Research & References", style = MaterialTheme.typography.headlineSmall)
        Text("Sumber, catatan, dan klaim terhubung ke Project aktif.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { load() }, enabled = !loading) { Text("Muat ulang") }
            TextButton(onClick = { (references as? MutableList<*>)?.clear(); (research as? MutableList<*>)?.clear() }) { Text("Bersihkan tampilan") }
        }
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
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(ref.optString("title"), style = MaterialTheme.typography.titleMedium)
                    Text(ref.optString("source_url"), style = MaterialTheme.typography.bodySmall)
                    if (ref.optString("creator").isNotBlank()) Text(ref.optString("creator"), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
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
        Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
    }
}
