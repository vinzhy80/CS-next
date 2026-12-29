package app.csnext.diagnostic

import android.content.Context
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.LinearProgressIndicator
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

private enum class LibraryArea(val label: String) {
    DNA("DNA"), KNOWLEDGE("Pengetahuan"), REFERENCES("Referensi"), ACCOUNTS("Akun"), PROVIDERS("AI")
}

@Composable
fun WorkspaceToolsScreen(
    workspaceId: String,
    onBack: (() -> Unit)? = null,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val prefs = remember(context) { context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE) }
    val client = remember(context) {
        CsBridgeClient(
            "http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}",
            prefs.getString("bridge_token", "").orEmpty(),
        )
    }
    val scope = rememberCoroutineScope()
    var area by remember { mutableStateOf(LibraryArea.DNA) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var knowledge by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var references by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var accounts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var providers by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedProvider by remember { mutableStateOf("") }
    var workspaceName by remember { mutableStateOf("") }
    var workspaceDescription by remember { mutableStateOf("") }
    var originalDna by remember { mutableStateOf(JSONObject()) }
    var dnaPurpose by remember { mutableStateOf("") }
    var dnaAudience by remember { mutableStateOf("") }
    var dnaPositioning by remember { mutableStateOf("") }
    var dnaVoice by remember { mutableStateOf("") }
    var dnaStandards by remember { mutableStateOf("") }
    var dnaConstraints by remember { mutableStateOf("") }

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

    suspend fun execute(action: String, extra: JSONObject = JSONObject()): JSONObject =
        withContext(Dispatchers.IO) { client.execute(action, payload(extra)) }

    suspend fun reload() {
        val results = withContext(Dispatchers.IO) {
            listOf(
                client.execute("workspace_knowledge.list", payload()),
                client.execute("workspace_reference.list", payload()),
                client.execute("workspace_account.list", payload()),
                client.execute("runtime_settings.list", payload()),
                client.execute("workspace.list", JSONObject()),
            )
        }
        knowledge = results[0].optJSONArray("knowledge").objects()
        references = results[1].optJSONArray("references").objects()
        accounts = results[2].optJSONArray("accounts").objects()
        providers = results[3].optJSONArray("settings").objects()
        selectedProvider = results[3].optJSONObject("selected")?.optString("id").orEmpty()
        val ws = results[4].optJSONArray("workspaces").objects().firstOrNull { it.optString("id") == workspaceId }
        if (ws != null) {
            workspaceName = ws.optString("name")
            workspaceDescription = ws.optString("description")
            val dna = ws.optJSONObject("dna") ?: JSONObject()
            originalDna = dna
            dnaPurpose = dna.optString("purpose")
            dnaAudience = dna.optString("audience")
            dnaPositioning = dna.optString("positioning")
            dnaVoice = dna.optString("voice")
            dnaStandards = dna.optString("content_standards")
            dnaConstraints = dna.optString("constraints")
        }
    }

    fun perform(block: suspend () -> Unit) {
        scope.launch {
            loading = true
            error = ""
            try { block(); reload() } catch (e: Exception) { error = e.message ?: "Operasi Workspace gagal" } finally { loading = false }
        }
    }

    LaunchedEffect(workspaceId) {
        loading = true
        try { reload() } catch (e: Exception) { error = e.message ?: "Data Workspace gagal dimuat" } finally { loading = false }
    }

    Column(modifier.fillMaxSize().padding(horizontal = 18.dp, vertical = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        CsScreenHeader(
            title = workspaceName.ifBlank { "Pustaka" },
            subtitle = workspaceDescription.ifBlank { "DNA, pengetahuan, referensi, akun, dan catatan AI yang melekat pada Workspace." },
            leading = onBack?.let { back -> @Composable { CsGhostButton("‹", onClick = back) } },
        )
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            LibraryArea.entries.forEach { item ->
                CsPill(item.label, selected = area == item, onClick = { area = item })
            }
        }
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth(), color = CsAccent, trackColor = CsCardHigh)
        if (error.isNotBlank()) Text(error, color = CsDanger, fontSize = 12.sp)

        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            when (area) {
                LibraryArea.DNA -> {
                    CsCard {
                        CsSectionLabel("DNA Workspace")
                        Text("Identitas dan batasan kreatif yang dipakai lintas Project. Agent dapat mengusulkan perubahan, tetapi penyimpanan akhir tetap lewat persetujuan Anda.", color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp)
                    }
                    CsField(dnaPurpose, { dnaPurpose = it }, "Tujuan")
                    CsField(dnaAudience, { dnaAudience = it }, "Audiens")
                    CsField(dnaPositioning, { dnaPositioning = it }, "Arah / positioning")
                    CsField(dnaVoice, { dnaVoice = it }, "Karakter dan gaya suara")
                    CsField(dnaStandards, { dnaStandards = it }, "Standar konten")
                    CsField(dnaConstraints, { dnaConstraints = it }, "Batasan dan larangan")
                    CsPrimaryButton(
                        "Simpan DNA",
                        onClick = {
                            perform {
                                val dna = JSONObject(originalDna.toString())
                                    .put("purpose", dnaPurpose.trim()).put("audience", dnaAudience.trim())
                                    .put("positioning", dnaPositioning.trim()).put("voice", dnaVoice.trim())
                                    .put("content_standards", dnaStandards.trim()).put("constraints", dnaConstraints.trim())
                                execute("workspace.update_dna", JSONObject().put("dna", dna))
                            }
                        },
                        enabled = !loading,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                LibraryArea.KNOWLEDGE -> {
                    LibraryRowHeader("${knowledge.size} catatan", loading) { perform { reload() } }
                    CsGhostButton("+ Catatan", onClick = { knowledgeTitle = ""; knowledgeStatement = ""; knowledgeCategory = "general"; showKnowledge = true }, enabled = !loading)
                    if (knowledge.isEmpty()) CsEmptyState("Belum ada pengetahuan", "Tambahkan prinsip, fakta kerja, atau catatan yang dipakai lintas Project.")
                    knowledge.forEach { item ->
                        CsCard {
                            Text(item.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                            Text(item.optString("statement"), color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp)
                            CsBadge("${item.optString("category", "general")} · ${item.optString("status", "candidate")}", color = CsBlue)
                        }
                    }
                }
                LibraryArea.REFERENCES -> {
                    LibraryRowHeader("${references.size} referensi", loading) { perform { reload() } }
                    CsGhostButton("+ Referensi", onClick = { referenceTitle = ""; referenceUrl = ""; referenceType = "website"; referenceCreator = ""; referenceNotes = ""; showReference = true }, enabled = !loading)
                    if (references.isEmpty()) CsEmptyState("Belum ada referensi", "Simpan referensi kreator, karya, artikel, atau sumber yang dapat dipakai ulang.")
                    references.forEach { item ->
                        CsCard {
                            Text(item.optString("title"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                            if (item.optString("source_url").isNotBlank()) Text(item.optString("source_url"), color = CsBlue, fontSize = 11.sp, maxLines = 1)
                            CsBadge("${item.optString("source_type", "website")} · ${item.optString("status", "active")}", color = CsBlue)
                            if (item.optString("creator").isNotBlank()) Text("Kreator: ${item.optString("creator")}", color = CsMuted, fontSize = 11.sp)
                            if (item.optString("notes").isNotBlank()) Text(item.optString("notes"), color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp)
                        }
                    }
                }
                LibraryArea.ACCOUNTS -> {
                    LibraryRowHeader("${accounts.size} akun", loading) { perform { reload() } }
                    CsGhostButton("+ Akun", onClick = { accountPlatform = ""; accountName = ""; accountHandle = ""; accountUrl = ""; showAccount = true }, enabled = !loading)
                    if (accounts.isEmpty()) CsEmptyState("Belum ada akun", "Daftarkan akun sosial secara manual. CS menyimpan identitas dan metrik, bukan login atau kata sandi.")
                    accounts.forEach { item ->
                        CsCard {
                            Text(item.optString("display_name"), color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                            Text("${item.optString("platform")} · ${item.optString("handle")}", color = CsMuted, fontSize = 12.sp)
                            if (item.optString("profile_url").isNotBlank()) Text(item.optString("profile_url"), color = CsBlue, fontSize = 11.sp, maxLines = 1)
                            CsBadge(item.optString("status", "active"), color = CsSuccess)
                        }
                    }
                }
                LibraryArea.PROVIDERS -> {
                    LibraryRowHeader("${providers.size} catatan", loading) { perform { reload() } }
                    CsGhostButton("+ Catatan provider", onClick = { providerId = ""; providerModel = ""; providerLabel = ""; providerTier = "free"; freeTierConfirmed = false; showProvider = true }, enabled = !loading)
                    Text(
                        "Catatan ini hanya katalog model. Koneksi Agent sebenarnya diatur dari tab Agent di dalam Project.",
                        color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp,
                    )
                    if (providers.isEmpty()) CsEmptyState("Belum ada catatan", "Tidak perlu diisi untuk memakai Agent.")
                    providers.forEach { item ->
                        CsCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(item.optString("label").ifBlank { item.optString("provider") }, color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                                    Text("${item.optString("provider")} / ${item.optString("model")}", color = CsMuted, fontSize = 11.sp)
                                    CsBadge("Tier ${item.optString("tier")} · ${if (item.optString("id") == selectedProvider) "Dipilih" else "Belum dipilih"}", color = if (item.optString("id") == selectedProvider) CsAccent else CsBlue)
                                }
                                if (item.optString("id") != selectedProvider) {
                                    CsTextAction("Pilih", onClick = { perform { execute("runtime_settings.select", JSONObject().put("id", item.optString("id"))) } })
                                }
                            }
                            if (item.optString("notes").isNotBlank()) Text(item.optString("notes"), color = CsMuted, fontSize = 11.sp)
                        }
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
        }
    }

    if (showKnowledge) CsDialog(
        "Pengetahuan Workspace", "Simpan catatan",
        { showKnowledge = false },
        {
            perform {
                execute("workspace_knowledge.create", JSONObject().put("title", knowledgeTitle.trim()).put("statement", knowledgeStatement.trim()).put("category", knowledgeCategory).put("status", "candidate"))
                showKnowledge = false
            }
        },
        canConfirm = knowledgeTitle.isNotBlank() && knowledgeStatement.isNotBlank(),
    ) {
        CsField(knowledgeTitle, { knowledgeTitle = it }, "Judul")
        CsField(knowledgeStatement, { knowledgeStatement = it }, "Isi / prinsip / fakta kerja", minLines = 4)
        CsField(knowledgeCategory, { knowledgeCategory = it }, "Kategori")
        Text("Catatan baru disimpan sebagai candidate sampai ditinjau.", color = CsMuted, fontSize = 11.sp)
    }

    if (showReference) CsDialog(
        "Referensi Workspace", "Simpan referensi",
        { showReference = false },
        {
            perform {
                execute("workspace_reference.create", JSONObject().put("title", referenceTitle.trim()).put("source_url", referenceUrl.trim()).put("source_type", referenceType).put("creator", referenceCreator.trim()).put("notes", referenceNotes.trim()))
                showReference = false
            }
        },
        canConfirm = referenceTitle.isNotBlank(),
    ) {
        CsField(referenceTitle, { referenceTitle = it }, "Judul referensi")
        CsField(referenceUrl, { referenceUrl = it }, "URL sumber (opsional)")
        CsField(referenceType, { referenceType = it }, "Jenis sumber")
        CsField(referenceCreator, { referenceCreator = it }, "Kreator / penerbit")
        CsField(referenceNotes, { referenceNotes = it }, "Catatan analisis", minLines = 3)
    }

    if (showAccount) CsDialog(
        "Akun sosial Workspace", "Simpan akun",
        { showAccount = false },
        {
            perform {
                execute("workspace_account.create", JSONObject().put("platform", accountPlatform.trim()).put("display_name", accountName.trim()).put("handle", accountHandle.trim()).put("profile_url", accountUrl.trim()).put("account_kind", "brand").put("status", "active"))
                showAccount = false
            }
        },
        canConfirm = accountPlatform.isNotBlank() && accountName.isNotBlank(),
    ) {
        CsField(accountPlatform, { accountPlatform = it }, "Platform (mis. YouTube)")
        CsField(accountName, { accountName = it }, "Nama akun")
        CsField(accountHandle, { accountHandle = it }, "Handle")
        CsField(accountUrl, { accountUrl = it }, "URL profil")
        Text("Jangan masukkan kata sandi atau token akun ke sini.", color = CsMuted, fontSize = 11.sp)
    }

    if (showProvider) CsDialog(
        "Catatan provider AI", "Simpan catatan",
        { showProvider = false },
        {
            perform {
                execute("runtime_settings.create", JSONObject().put("provider", providerId.trim()).put("model", providerModel.trim()).put("label", providerLabel.trim()).put("tier", providerTier).put("free_tier_confirmed", freeTierConfirmed))
                showProvider = false
            }
        },
        canConfirm = providerId.isNotBlank() && providerModel.isNotBlank() && (providerTier != "free" || freeTierConfirmed),
    ) {
        Text("Pilih provider", color = CsMuted, fontSize = 12.sp)
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("groq", "openrouter", "google", "z.ai", "kilo").forEach { value ->
                CsPill(value, selected = providerId == value, onClick = { providerId = value })
            }
        }
        CsField(providerModel, { providerModel = it }, "ID model")
        CsField(providerLabel, { providerLabel = it }, "Nama tampilan")
        Text("Model gratis tertentu memiliki format ID khusus: OpenRouter harus berakhiran :free, Kilo :free atau /free, dan Z.AI menggunakan model GLM Flash.", color = CsMuted, fontSize = 11.sp, lineHeight = 16.sp)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(
                checked = freeTierConfirmed,
                onCheckedChange = { freeTierConfirmed = it },
                colors = CheckboxDefaults.colors(checkedColor = CsAccent, uncheckedColor = CsMuted, checkmarkColor = CsAccentInk),
            )
            Text("Saya sudah memastikan batas dan ketentuan tier gratis provider ini.", fontSize = 11.sp, color = CsMuted)
        }
        Text("Ini hanya menyimpan catatan metadata; bukan koneksi Agent.", color = CsMuted, fontSize = 11.sp)
    }
}

@Composable
private fun LibraryRowHeader(countText: String, loading: Boolean, onRefresh: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(countText, color = CsMuted, fontSize = 12.sp, modifier = Modifier.weight(1f))
        CsTextAction("Segarkan", onClick = onRefresh, enabled = !loading)
    }
}
