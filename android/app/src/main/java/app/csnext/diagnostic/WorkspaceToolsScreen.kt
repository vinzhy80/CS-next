package app.csnext.diagnostic

import android.content.Context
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
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

private enum class WorkspaceArea(val label: String) {
    KNOWLEDGE("Pengetahuan"), REFERENCES("Referensi"), ACCOUNTS("Akun"), PROVIDERS("Info AI")
}

@Composable
fun WorkspaceToolsScreen(
    workspaceId: String,
    onBack: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val prefs = remember(context) { context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE) }
    val client = remember(context) {
        CsBridgeClient("http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}", prefs.getString("bridge_token", "").orEmpty())
    }
    val scope = rememberCoroutineScope()
    var area by remember { mutableStateOf(WorkspaceArea.KNOWLEDGE) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var knowledge by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var references by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var accounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var providers by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedProvider by remember { mutableStateOf("") }

    var showKnowledge by remember { mutableStateOf(false) }
    var knowledgeTitle by remember { mutableStateOf("") }
    var knowledgeStatement by remember { mutableStateOf("") }
    var knowledgeCategory by remember { mutableStateOf("general") }
    var showReference by remember { mutableStateOf(false) }
    var referenceTitle by remember { mutableStateOf("") }
    var referenceUrl by remember { mutableStateOf("") }
    var referenceType by remember { mutableStateOf("website") }
    var referenceCreator by remember { mutableStateOf("") }
    var referenceNotes by remember { mutableStateOf("") }
    var showAccount by remember { mutableStateOf(false) }
    var accountPlatform by remember { mutableStateOf("") }
    var accountName by remember { mutableStateOf("") }
    var accountHandle by remember { mutableStateOf("") }
    var accountUrl by remember { mutableStateOf("") }
    var showProvider by remember { mutableStateOf(false) }
    var providerId by remember { mutableStateOf("") }
    var providerModel by remember { mutableStateOf("") }
    var providerLabel by remember { mutableStateOf("") }
    var providerTier by remember { mutableStateOf("free") }
    var freeTierConfirmed by remember { mutableStateOf(false) }

    fun payload(extra: JSONObject = JSONObject()) =
        JSONObject(extra.toString()).put("workspace_id", workspaceId)

    suspend fun execute(action: String, extra: JSONObject = JSONObject()) =
        withContext(Dispatchers.IO) { client.execute(action, payload(extra)) }

    suspend fun reload() {
        val results = withContext(Dispatchers.IO) {
            listOf(
                client.execute("workspace_knowledge.list", payload()),
                client.execute("workspace_reference.list", payload()),
                client.execute("workspace_account.list", payload()),
                client.execute("runtime_settings.list", payload())
            )
        }
        knowledge = results[0].optJSONArray("knowledge").objects()
        references = results[1].optJSONArray("references").objects()
        accounts = results[2].optJSONArray("accounts").objects()
        providers = results[3].optJSONArray("settings").objects()
        selectedProvider = results[3].optJSONObject("selected")?.optString("id").orEmpty()
    }

    fun perform(block: suspend () -> Unit) {
        scope.launch {
            loading = true
            error = ""
            try {
                block()
                reload()
            } catch (e: Exception) {
                error = e.message ?: "Operasi Workspace gagal"
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(workspaceId) {
        loading = true
        try { reload() } catch (e: Exception) { error = e.message ?: "Data Workspace gagal dimuat" }
        finally { loading = false }
    }

    Column(modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("PENGELOLAAN WORKSPACE", fontSize = 10.sp, letterSpacing = 1.3.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                Text(area.label, fontSize = 22.sp, color = Ink, fontWeight = FontWeight.SemiBold)
                Text("Data ini melekat pada Workspace dan dapat dipakai lintas Project.", fontSize = 12.sp, color = Muted)
            }
            TextButton(onClick = onBack) { Text("Kembali") }
        }
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            WorkspaceArea.entries.forEach { item ->
                FilterChip(
                    selected = area == item,
                    onClick = { area = item },
                    label = { Text(item.label) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = Color(0xFFE5EEE8),
                        selectedLabelColor = Accent
                    )
                )
            }
        }
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Accent)
        if (error.isNotBlank()) Text(error, color = Color(0xFF9B3838), fontSize = 12.sp)

        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                when (area) {
                    WorkspaceArea.KNOWLEDGE -> "${knowledge.size} catatan"
                    WorkspaceArea.REFERENCES -> "${references.size} referensi"
                    WorkspaceArea.ACCOUNTS -> "${accounts.size} akun"
                    WorkspaceArea.PROVIDERS -> "${providers.size} konfigurasi"
                },
                Modifier.weight(1f), color = Muted, fontSize = 11.sp
            )
            TextButton(onClick = { perform { reload() } }, enabled = !loading) { Text("Segarkan") }
            Button(
                onClick = {
                    when (area) {
                        WorkspaceArea.KNOWLEDGE -> { knowledgeTitle = ""; knowledgeStatement = ""; knowledgeCategory = "general"; showKnowledge = true }
                        WorkspaceArea.REFERENCES -> { referenceTitle = ""; referenceUrl = ""; referenceType = "website"; referenceCreator = ""; referenceNotes = ""; showReference = true }
                        WorkspaceArea.ACCOUNTS -> { accountPlatform = ""; accountName = ""; accountHandle = ""; accountUrl = ""; showAccount = true }
                        WorkspaceArea.PROVIDERS -> { providerId = ""; providerModel = ""; providerLabel = ""; providerTier = "free"; freeTierConfirmed = false; showProvider = true }
                    }
                },
                enabled = !loading,
                colors = ButtonDefaults.buttonColors(containerColor = Accent)
            ) { Text(if (area == WorkspaceArea.PROVIDERS) "Tambah catatan" else "Tambah") }
        }

        Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            when (area) {
                WorkspaceArea.KNOWLEDGE -> {
                    if (knowledge.isEmpty()) EmptyWorkspaceMessage("Belum ada pengetahuan tersimpan.", "Tambahkan prinsip, fakta kerja, atau catatan yang ingin dipakai lintas Project.")
                    knowledge.forEach { item ->
                        WorkspaceEntryCard {
                            Text(item.optString("title"), color = Ink, fontWeight = FontWeight.SemiBold)
                            Text(item.optString("statement"), color = Muted, fontSize = 12.sp)
                            Text("${item.optString("category", "general")} · ${item.optString("status", "candidate")}", color = Muted, fontSize = 10.sp)
                        }
                    }
                }
                WorkspaceArea.REFERENCES -> {
                    if (references.isEmpty()) EmptyWorkspaceMessage("Belum ada referensi Workspace.", "Simpan referensi kreator, karya, artikel, atau sumber yang dapat dipakai ulang.")
                    references.forEach { item ->
                        WorkspaceEntryCard {
                            Text(item.optString("title"), color = Ink, fontWeight = FontWeight.SemiBold)
                            Text(item.optString("source_url"), color = Muted, fontSize = 11.sp)
                            Text("${item.optString("source_type", "website")} · ${item.optString("status", "active")}", color = Muted, fontSize = 10.sp)
                            if (item.optString("creator").isNotBlank()) Text("Kreator: ${item.optString("creator")}", color = Muted, fontSize = 11.sp)
                            if (item.optString("notes").isNotBlank()) Text(item.optString("notes"), color = Muted, fontSize = 12.sp)
                        }
                    }
                }
                WorkspaceArea.ACCOUNTS -> {
                    if (accounts.isEmpty()) EmptyWorkspaceMessage("Belum ada akun terhubung.", "Daftarkan akun sosial secara manual. CS menyimpan identitas dan metrik, bukan login atau kata sandi akun.")
                    accounts.forEach { item ->
                        WorkspaceEntryCard {
                            Text(item.optString("display_name"), color = Ink, fontWeight = FontWeight.SemiBold)
                            Text("${item.optString("platform")} · ${item.optString("handle")}", color = Muted, fontSize = 12.sp)
                            if (item.optString("profile_url").isNotBlank()) Text(item.optString("profile_url"), color = Muted, fontSize = 10.sp)
                            Text(item.optString("status", "active"), color = Accent, fontSize = 10.sp)
                        }
                    }
                }
                WorkspaceArea.PROVIDERS -> {
                    if (providers.isEmpty()) EmptyWorkspaceMessage("Tidak perlu diisi untuk memakai Agent.", "Koneksi Agent diatur dari tab Agent dan tersedia pilihan awal Kilo Auto Free. Area ini hanya katalog/catatan model, bukan konfigurasi koneksi.")
                    providers.forEach { item ->
                        WorkspaceEntryCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(item.optString("label").ifBlank { item.optString("provider") }, color = Ink, fontWeight = FontWeight.SemiBold)
                                    Text("${item.optString("provider")} / ${item.optString("model")}", color = Muted, fontSize = 11.sp)
                                    Text("Tier: ${item.optString("tier")} · ${if (item.optString("id") == selectedProvider) "Dipilih" else "Belum dipilih"}", color = if (item.optString("id") == selectedProvider) Accent else Muted, fontSize = 10.sp)
                                }
                                if (item.optString("id") != selectedProvider) TextButton(onClick = { perform { execute("runtime_settings.select", JSONObject().put("id", item.optString("id"))) } }) { Text("Pilih") }
                            }
                            if (item.optString("notes").isNotBlank()) Text(item.optString("notes"), color = Muted, fontSize = 11.sp)
                        }
                    }
                    Text("Catatan ini tidak mengaktifkan Agent dan tidak diperlukan untuk mulai membuat konten. Koneksi sebenarnya dikelola dari tab Agent; API key dan OAuth tidak dibuat oleh formulir ini.", color = Muted, fontSize = 11.sp)
                }
            }
        }
    }

    if (showKnowledge) WorkspaceFormDialog("Pengetahuan Workspace", "Simpan catatan", { showKnowledge = false }, knowledgeTitle.isNotBlank() && knowledgeStatement.isNotBlank(), {
        perform {
            execute("workspace_knowledge.create", JSONObject().put("title", knowledgeTitle.trim()).put("statement", knowledgeStatement.trim()).put("category", knowledgeCategory).put("status", "candidate"))
            showKnowledge = false
        }
    }) {
        OutlinedTextField(knowledgeTitle, { knowledgeTitle = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Judul") })
        OutlinedTextField(knowledgeStatement, { knowledgeStatement = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Isi / prinsip / fakta kerja") }, minLines = 4)
        OutlinedTextField(knowledgeCategory, { knowledgeCategory = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Kategori") })
        Text("Catatan baru disimpan sebagai candidate sampai ditinjau.", color = Muted, fontSize = 11.sp)
    }
    if (showReference) WorkspaceFormDialog("Referensi Workspace", "Simpan referensi", { showReference = false }, referenceTitle.isNotBlank(), {
        perform {
            execute("workspace_reference.create", JSONObject().put("title", referenceTitle.trim()).put("source_url", referenceUrl.trim()).put("source_type", referenceType).put("creator", referenceCreator.trim()).put("notes", referenceNotes.trim()))
            showReference = false
        }
    }) {
        OutlinedTextField(referenceTitle, { referenceTitle = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Judul referensi") })
        OutlinedTextField(referenceUrl, { referenceUrl = it }, modifier = Modifier.fillMaxWidth(), label = { Text("URL sumber (opsional)") })
        OutlinedTextField(referenceType, { referenceType = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Jenis sumber") })
        OutlinedTextField(referenceCreator, { referenceCreator = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Kreator / penerbit") })
        OutlinedTextField(referenceNotes, { referenceNotes = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Catatan analisis") }, minLines = 3)
    }
    if (showAccount) WorkspaceFormDialog("Akun sosial Workspace", "Simpan akun", { showAccount = false }, accountPlatform.isNotBlank() && accountName.isNotBlank(), {
        perform {
            execute("workspace_account.create", JSONObject().put("platform", accountPlatform.trim()).put("display_name", accountName.trim()).put("handle", accountHandle.trim()).put("profile_url", accountUrl.trim()).put("account_kind", "brand").put("status", "active"))
            showAccount = false
        }
    }) {
        OutlinedTextField(accountPlatform, { accountPlatform = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Platform (mis. YouTube)") })
        OutlinedTextField(accountName, { accountName = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Nama akun") })
        OutlinedTextField(accountHandle, { accountHandle = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Handle") })
        OutlinedTextField(accountUrl, { accountUrl = it }, modifier = Modifier.fillMaxWidth(), label = { Text("URL profil") })
        Text("Jangan masukkan kata sandi atau token akun ke sini.", color = Muted, fontSize = 11.sp)
    }
    if (showProvider) WorkspaceFormDialog("Catatan provider AI", "Simpan catatan", { showProvider = false }, providerId.isNotBlank() && providerModel.isNotBlank() && (providerTier != "free" || freeTierConfirmed), {
        perform {
            execute("runtime_settings.create", JSONObject().put("provider", providerId.trim()).put("model", providerModel.trim()).put("label", providerLabel.trim()).put("tier", providerTier).put("free_tier_confirmed", freeTierConfirmed))
            showProvider = false
        }
    }) {
        Text("Pilih provider", color = Muted, fontSize = 12.sp)
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            listOf("groq", "openrouter", "google", "z.ai", "kilo").forEach { value ->
                FilterChip(selected = providerId == value, onClick = { providerId = value }, label = { Text(value) })
            }
        }
        OutlinedTextField(providerModel, { providerModel = it }, modifier = Modifier.fillMaxWidth(), label = { Text("ID model") })
        OutlinedTextField(providerLabel, { providerLabel = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Nama tampilan") })
        Text("Provider yang didukung: groq, openrouter, google, z.ai, kilo. Tier berbayar tidak ditawarkan di sini.", color = Muted, fontSize = 11.sp)
        Text("Model gratis tertentu memiliki format ID khusus: OpenRouter harus berakhiran :free, Kilo :free atau /free, dan Z.AI menggunakan model GLM Flash.", color = Muted, fontSize = 11.sp)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = freeTierConfirmed, onCheckedChange = { freeTierConfirmed = it })
            Text("Saya sudah memastikan batas dan ketentuan tier gratis provider ini.", fontSize = 11.sp, color = Muted)
        }
        Text("Ini hanya menyimpan catatan metadata; bukan koneksi Agent. Tidak ada API key, OAuth, autentikasi, atau penggunaan berbayar yang dibuat otomatis. Untuk mulai bekerja, gunakan koneksi Agent di tab Agent.", color = Muted, fontSize = 11.sp)
    }
}

@Composable
private fun WorkspaceEntryCard(content: @Composable ColumnScope.() -> Unit) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(10.dp),
        color = Color.White,
        border = BorderStroke(1.dp, Color(0xFFE5E9E5))
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp), content = content)
    }
}

@Composable
private fun EmptyWorkspaceMessage(title: String, description: String) {
    Column(Modifier.fillMaxWidth().padding(vertical = 18.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Text(title, color = Ink, fontWeight = FontWeight.Medium)
        Text(description, color = Muted, fontSize = 12.sp)
    }
}

@Composable
private fun WorkspaceFormDialog(
    title: String,
    action: String,
    dismiss: () -> Unit,
    canConfirm: Boolean,
    confirm: () -> Unit,
    fields: @Composable ColumnScope.() -> Unit
) {
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title, color = Ink, fontWeight = FontWeight.SemiBold) },
        text = { Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(9.dp), content = fields) },
        confirmButton = { Button(onClick = confirm, enabled = canConfirm, colors = ButtonDefaults.buttonColors(containerColor = Accent)) { Text(action) } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Batal") } },
        containerColor = Color.White
    )
}

private fun org.json.JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
