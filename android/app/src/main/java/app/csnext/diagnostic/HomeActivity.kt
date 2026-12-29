package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.io.File
import java.io.FileOutputStream

internal val Ink = Color(0xFF202522)
internal val Muted = Color(0xFF69736D)
private val Paper = Color(0xFFF7F8F5)
internal val Accent = Color(0xFF315C4A)

class HomeActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(247, 248, 245)
        window.navigationBarColor = android.graphics.Color.rgb(247, 248, 245)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility =
            android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or
            android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        ensureBridgeToken(this)
        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = Accent, onPrimary = Color.White,
                    background = Paper, surface = Color.White,
                    onSurface = Ink, onBackground = Ink
                )
            ) {
                ConversationHome(
                    onStartRuntime = { RuntimeProvisioningService.requestStart(this) },
                    onStartBridge = { startBridge() }
                )
            }
        }
        if (!RuntimeSetup.isRuntimeReady(this)) RuntimeProvisioningService.requestStart(this)
        else startBridge()
    }

    private fun startBridge() {
        ensureBridgeToken(this)
        ContextCompat.startForegroundService(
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
private fun ConversationHome(onStartRuntime: () -> Unit, onStartBridge: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState()
    var runtime by remember { mutableStateOf(RuntimeStatusStore.read(context)) }
    var bridge by remember { mutableStateOf(RuntimeStatusStore.readBridge(context)) }
    var conversations by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var artifacts by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var jobs by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var selectedArtifact by remember { mutableStateOf<JSONObject?>(null) }
    var artifactPayloadDraft by remember { mutableStateOf("{}") }
    var active by remember { mutableStateOf<JSONObject?>(null) }
    var draft by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var showHistory by remember { mutableStateOf(false) }
    var historyQuery by remember { mutableStateOf("") }
    var renameConversationId by remember { mutableStateOf("") }
    var renameTitle by remember { mutableStateOf("") }
    var archiveTarget by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var showProviderSetup by remember { mutableStateOf(false) }
    var provider by remember { mutableStateOf(ProviderSecretStore.readProvider(context)) }
    var model by remember { mutableStateOf(ProviderSecretStore.readModel(context)) }
    var apiKey by remember { mutableStateOf(ProviderSecretStore.read(context).orEmpty()) }
    var pendingAttachments by remember { mutableStateOf<List<JSONObject>>(emptyList()) }

    fun client(): CsBridgeClient {
        val prefs = context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE)
        return CsBridgeClient(
            "http://127.0.0.1:${prefs.getInt("bridge_port", 8765)}",
            prefs.getString("bridge_token", "").orEmpty()
        )
    }

    suspend fun openConversation(id: String) {
        val loaded = withContext(Dispatchers.IO) {
            val record = client().execute("conversation.get", JSONObject().put("conversation_id", id))
            val saved = client().execute("conversation.artifact.list", JSONObject().put("conversation_id", id))
            val work = client().execute("conversation.job.list", JSONObject().put("conversation_id", id))
            Triple(record, saved, work)
        }
        if (active?.optString("id") != id) pendingAttachments = emptyList()
        active = loaded.first
        artifacts = loaded.second.optJSONArray("artifacts").objects()
        jobs = loaded.third.optJSONArray("jobs").objects()
        error = ""
    }

    suspend fun createConversation() {
        val record = withContext(Dispatchers.IO) {
            client().execute("conversation.create", JSONObject())
        }
        pendingAttachments = emptyList()
        artifacts = emptyList()
        jobs = emptyList()
        active = record
        conversations = listOf(record) + conversations
        showHistory = false
        error = ""
    }

    suspend fun refreshConversations(selectId: String? = active?.optString("id")) {
        val data = withContext(Dispatchers.IO) {
            client().execute("conversation.list", JSONObject().put("status", "active").put("limit", 100))
        }
        conversations = data.optJSONArray("conversations").objects()
        val target = conversations.firstOrNull { it.optString("id") == selectId }
        if (target != null) openConversation(target.optString("id"))
        else if (active == null && conversations.isNotEmpty()) openConversation(conversations.first().optString("id"))
        else if (active == null && conversations.isEmpty()) createConversation()
    }

    fun runTask(block: suspend () -> Unit) {
        scope.launch {
            busy = true
            error = ""
            try { block() }
            catch (e: Exception) { error = e.message ?: "Operasi gagal" }
            finally { busy = false; loading = false }
        }
    }

    val attachmentPicker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris: List<Uri> ->
        if (uris.isNotEmpty()) {
            runTask {
                val current = active ?: run { createConversation(); active!! }
                var remainingBytes = (512L * 1024L * 1024L) -
                    pendingAttachments.sumOf { it.optLong("size_bytes", 0L) }
                for (uri in uris.take(20 - pendingAttachments.size)) {
                    if (remainingBytes <= 0L) error("Total lampiran per pesan maksimal 512 MB.")
                    var staged: File? = null
                    try {
                        val name = queryAttachmentName(context, uri)
                        val suffix = name.substringAfterLast('.', "").lowercase()
                            .takeIf { it.matches(Regex("[a-z0-9]{1,12}")) }?.let { ".$it" } ?: ".bin"
                        staged = File.createTempFile("csnext-attachment-", suffix, context.cacheDir)
                        withContext(Dispatchers.IO) {
                            val source = context.contentResolver.openInputStream(uri)
                                ?: error("File yang dipilih tidak dapat dibuka")
                            source.use { input ->
                                FileOutputStream(staged!!).use { output ->
                                    val buffer = ByteArray(64 * 1024)
                                    var total = 0L
                                    while (true) {
                                        val count = input.read(buffer)
                                        if (count < 0) break
                                        total += count
                                        require(total <= remainingBytes) {
                                            "Total lampiran per pesan maksimal 512 MB."
                                        }
                                        output.write(buffer, 0, count)
                                    }
                                }
                            }
                            require(staged!!.length() > 0L) { "File yang dipilih kosong." }
                            val mime = context.contentResolver.getType(uri) ?: "application/octet-stream"
                            client().uploadConversationAttachment(current.optString("id"), name, mime, staged!!)
                        }.also { attachment ->
                            pendingAttachments = pendingAttachments + attachment
                            remainingBytes -= attachment.optLong("size_bytes", 0L)
                        }
                    } finally {
                        staged?.delete()
                    }
                }
            }
        }
    }

    fun sendDraft() {
        val text = draft.trim()
        if (text.isEmpty() || busy) return
        draft = ""
        runTask {
            val current = active ?: run { createConversation(); active!! }
            if (apiKey.isBlank() || model.isBlank()) {
                withContext(Dispatchers.IO) {
                    client().execute(
                        "conversation.message.append",
                        JSONObject().put("conversation_id", current.optString("id"))
                            .put("message", JSONObject().put("role", "user").put("content", text)
                                .put("attachments", JSONArray().apply { pendingAttachments.forEach { put(it) } }))
                    )
                }
                openConversation(current.optString("id"))
                pendingAttachments = emptyList()
                error = "Pesan tersimpan. Hubungkan provider melalui tombol AI untuk memperoleh jawaban."
                return@runTask
            }
            try {
                withContext(Dispatchers.IO) {
                    client().execute(
                        "agent.respond",
                        JSONObject()
                            .put("conversation_id", current.optString("id"))
                            .put("message", text)
                            .put("provider", provider.trim())
                            .put("model", model.trim())
                            .put("api_key", apiKey)
                            .put("attachments", JSONArray().apply { pendingAttachments.forEach { put(it) } })
                    )
                }
            } catch (e: Exception) {
                openConversation(current.optString("id"))
                throw e
            }
            openConversation(current.optString("id"))
            pendingAttachments = emptyList()
        }
    }

    LaunchedEffect(Unit) {
        while (true) {
            runtime = RuntimeStatusStore.read(context)
            bridge = RuntimeStatusStore.readBridge(context)
            if (RuntimeSetup.isRuntimeReady(context) && bridge.first != "running" && !CsBridgeService.isRunning) {
                onStartBridge()
            }
            delay(1500)
        }
    }

    LaunchedEffect(bridge.first) {
        if (bridge.first == "running" && active == null && loading) {
            try {
                refreshConversations()
                loading = false
            } catch (e: Exception) {
                error = e.message ?: "Percakapan belum dapat dimuat"
                loading = false
            }
        }
    }

    LaunchedEffect(active?.optString("id")) {
        val id = active?.optString("id").orEmpty()
        if (id.isNotBlank() && bridge.first == "running") {
            while (true) {
                delay(2500)
                try { openConversation(id) } catch (_: Exception) { }
            }
        }
    }

    val messages = active?.optJSONArray("messages").objects()
    val visibleMessages = messages.filter { it.optString("role") != "tool" }

    LaunchedEffect(active?.optJSONArray("messages")?.length(), artifacts.size) {
        val count = visibleMessages.size + artifacts.size
        if (count > 0) listState.animateScrollToItem(count - 1)
    }
    val engineReady = bridge.first == "running"

    Surface(Modifier.fillMaxSize(), color = Paper) {
        Column(Modifier.fillMaxSize().imePadding()) {
            Row(
                Modifier.fillMaxWidth().background(Paper).padding(horizontal = 18.dp, vertical = 13.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Text("CS-next", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                    Text(
                        active?.optString("title").orEmpty().ifBlank { "Percakapan baru" },
                        fontSize = 12.sp, color = Muted, maxLines = 1
                    )
                }
                TextButton(onClick = { showProviderSetup = true }) { Text("AI") }
                TextButton(onClick = { showHistory = !showHistory }) { Text(if (showHistory) "Tutup" else "Riwayat") }
                TextButton(
                    enabled = engineReady && !busy,
                    onClick = { runTask { createConversation() } }
                ) { Text("Baru") }
            }
            Divider(color = Color(0xFFE5E8E3))
            if (!engineReady) {
                Column(
                    Modifier.fillMaxWidth().weight(1f).padding(22.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.Start
                ) {
                    Text("Menyiapkan ruang kerja lokal", fontSize = 19.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                    Spacer(Modifier.height(8.dp))
                    Text(
                        runtime.error.ifBlank { runtime.message.ifBlank { "CS-next menjalankan engine privat di perangkat ini." } },
                        color = Muted, fontSize = 13.sp, lineHeight = 19.sp
                    )
                    Spacer(Modifier.height(14.dp))
                    Button(onClick = onStartRuntime, colors = ButtonDefaults.buttonColors(containerColor = Accent)) {
                        Text(if (runtime.phase == RuntimeStatusStore.Phase.FAILED) "Coba lagi" else "Siapkan engine")
                    }
                    if (runtime.phase == RuntimeStatusStore.Phase.READY) {
                        TextButton(onClick = onStartBridge) { Text("Mulai layanan") }
                    }
                }
            } else if (showHistory) {
                Column(Modifier.weight(1f).fillMaxWidth()) {
                    OutlinedTextField(
                        value = historyQuery,
                        onValueChange = { historyQuery = it },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                        singleLine = true,
                        placeholder = { Text("Cari percakapan") }
                    )
                    LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp)) {
                        items(
                            conversations.filter {
                                val preview = it.optJSONObject("last_message")?.optString("content").orEmpty()
                                it.optString("title").contains(historyQuery, ignoreCase = true) ||
                                    preview.contains(historyQuery, ignoreCase = true)
                            },
                            key = { it.optString("id") }
                        ) { item ->
                            Row(Modifier.fillMaxWidth().padding(vertical = 11.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(
                                    Modifier.weight(1f).clickable {
                                        runTask { openConversation(item.optString("id")); showHistory = false }
                                    }
                                ) {
                                    Text(item.optString("title", "Percakapan"), color = Ink, fontWeight = FontWeight.Medium)
                                    Text(item.optJSONObject("last_message")?.optString("content").orEmpty().ifBlank { "Belum ada pesan" },
                                        color = Muted, fontSize = 12.sp, maxLines = 2)
                                }
                                TextButton(onClick = {
                                    renameConversationId = item.optString("id")
                                    renameTitle = item.optString("title")
                                }) { Text("Ubah") }
                                TextButton(onClick = { archiveTarget = item }) { Text("Arsip") }
                            }
                            Divider(color = Color(0xFFE8EBE7))
                        }
                    }
                }
            } else {
                if (messages.isEmpty()) {
                    Column(
                        Modifier.weight(1f).fillMaxWidth().padding(horizontal = 25.dp),
                        verticalArrangement = Arrangement.Center
                    ) {
                        Text("Apa yang ingin dibuat?", fontSize = 25.sp, lineHeight = 31.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                        Spacer(Modifier.height(9.dp))
                        Text(
                            "Mulai dari ide, referensi, riset, naskah, video, visual, atau kebutuhan konten lainnya. Jelaskan dengan bahasa biasa.",
                            fontSize = 14.sp, lineHeight = 21.sp, color = Muted
                        )
                    }
                } else {
                    LazyColumn(
                        state = listState,
                        modifier = Modifier.weight(1f).fillMaxWidth(),
                        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 18.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        items(visibleMessages, key = { it.optString("id") }) { message ->
                            val user = message.optString("role") == "user"
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = if (user) Arrangement.End else Arrangement.Start) {
                                Surface(
                                    color = if (user) Color(0xFFE8EEE9) else Color.White,
                                    shape = RoundedCornerShape(13.dp),
                                    tonalElevation = 0.dp,
                                    modifier = Modifier.widthIn(max = 310.dp)
                                ) {
                                    Column(Modifier.padding(horizontal = 14.dp, vertical = 11.dp)) {
                                        Text(message.optString("content"), color = Ink, fontSize = 14.sp, lineHeight = 20.sp)
                                        val attached = message.optJSONArray("attachments").objects()
                                        attached.forEach { file ->
                                            Text(
                                                "Lampiran: ${file.optString("name")}",
                                                color = Muted, fontSize = 11.sp,
                                                modifier = Modifier.padding(top = 5.dp)
                                            )
                                        }
                                        if (!user) Text("CS-next", color = Muted, fontSize = 10.sp, modifier = Modifier.padding(top = 7.dp))
                                    }
                                }
                            }
                        }
                        items(jobs, key = { "job-${it.optString("id")}" }) { job ->
                            Surface(
                                modifier = Modifier.fillMaxWidth(),
                                color = Color(0xFFF0F3F0),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Column(Modifier.padding(12.dp)) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text("Pekerjaan", color = Muted, fontSize = 10.sp, modifier = Modifier.weight(1f))
                                        Text(job.optString("status").replace('_', ' '), color = if (job.optString("status") == "failed") Color(0xFF9B3838) else Accent, fontSize = 11.sp)
                                    }
                                    Text(job.optString("title"), color = Ink, fontWeight = FontWeight.Medium, fontSize = 13.sp)
                                    if (job.optString("error").isNotBlank()) {
                                        Text(job.optString("error"), color = Color(0xFF9B3838), fontSize = 11.sp, maxLines = 3)
                                    }
                                    if (job.optString("status") == "failed" && job.optString("type") == "agent.respond") {
                                        TextButton(
                                            enabled = !busy && apiKey.isNotBlank() && model.isNotBlank(),
                                            onClick = {
                                                runTask {
                                                    withContext(Dispatchers.IO) {
                                                        client().execute(
                                                            "agent.retry",
                                                            JSONObject().put("conversation_id", active?.optString("id"))
                                                                .put("job_id", job.optString("id"))
                                                                .put("api_key", apiKey)
                                                        )
                                                    }
                                                    openConversation(active?.optString("id").orEmpty())
                                                }
                                            }
                                        ) { Text("Coba ulang") }
                                    }
                                }
                            }
                        }
                        items(artifacts, key = { "artifact-${it.optString("id")}" }) { artifact ->
                            Surface(
                                modifier = Modifier.fillMaxWidth().clickable {
                                    selectedArtifact = artifact
                                    artifactPayloadDraft = artifact.optJSONObject("payload")?.toString(2) ?: "{}"
                                },
                                color = Color.White,
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Column(Modifier.padding(13.dp)) {
                                    Text("Hasil tersimpan", color = Muted, fontSize = 10.sp)
                                    Text(artifact.optString("title"), color = Ink, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                                    Text(artifact.optString("type").replace('_', ' '), color = Muted, fontSize = 11.sp)
                                }
                            }
                        }
                    }
                }
            }

            if (error.isNotBlank()) {
                Text(error, color = Color(0xFF9B3838), fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
            }
            if (engineReady && !showHistory) {
                Column(Modifier.fillMaxWidth().background(Color.White).padding(horizontal = 12.dp, vertical = 10.dp)) {
                    if (pendingAttachments.isNotEmpty()) {
                        pendingAttachments.forEachIndexed { index, item ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text(item.optString("name"), color = Muted, fontSize = 11.sp, modifier = Modifier.weight(1f), maxLines = 1)
                                TextButton(onClick = { pendingAttachments = pendingAttachments.filterIndexed { i, _ -> i != index } }) {
                                    Text("Hapus", color = Muted)
                                }
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        TextButton(
                            enabled = !busy && pendingAttachments.size < 20,
                            onClick = { attachmentPicker.launch(arrayOf("*/*")) }
                        ) { Text("Lampirkan") }
                        Spacer(Modifier.weight(1f))
                        if (busy) Text("Memproses…", color = Muted, fontSize = 11.sp)
                    }
                    OutlinedTextField(
                        value = draft,
                        onValueChange = { draft = it },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("Kirim pesan ke CS-next…", color = Muted) },
                        shape = RoundedCornerShape(16.dp),
                        minLines = 1,
                        maxLines = 5,
                        enabled = !busy,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                        keyboardActions = KeyboardActions(onSend = { sendDraft() }),
                        trailingIcon = {
                            TextButton(
                                enabled = draft.isNotBlank() && !busy,
                                onClick = { sendDraft() }
                            ) { Text("Kirim", color = Accent, fontWeight = FontWeight.SemiBold) }
                        }
                    )
                    Text(
                        "Jawaban dibuat melalui provider yang Anda pilih. Kunci tersimpan terenkripsi di perangkat.",
                        color = Muted, fontSize = 10.sp, modifier = Modifier.padding(start = 4.dp, top = 5.dp)
                    )
                }
            }
        }
    }
    if (renameConversationId.isNotBlank()) {
        AlertDialog(
            onDismissRequest = { renameConversationId = "" },
            title = { Text("Ubah judul") },
            text = {
                OutlinedTextField(
                    value = renameTitle,
                    onValueChange = { renameTitle = it },
                    singleLine = true,
                    label = { Text("Judul percakapan") }
                )
            },
            confirmButton = {
                TextButton(
                    enabled = renameTitle.isNotBlank() && !busy,
                    onClick = {
                        val id = renameConversationId
                        val title = renameTitle.trim()
                        runTask {
                            client().execute(
                                "conversation.update",
                                JSONObject().put("conversation_id", id).put("title", title)
                            )
                            conversations = conversations.map { item ->
                                if (item.optString("id") == id) JSONObject(item.toString()).put("title", title) else item
                            }
                            if (active?.optString("id") == id) {
                                active = active?.let { JSONObject(it.toString()).put("title", title) }
                            }
                            renameConversationId = ""
                        }
                    }
                ) { Text("Simpan") }
            },
            dismissButton = { TextButton(onClick = { renameConversationId = "" }) { Text("Batal") } }
        )
    }
    archiveTarget?.let { item ->
        AlertDialog(
            onDismissRequest = { archiveTarget = null },
            title = { Text("Arsipkan percakapan?") },
            text = { Text("Percakapan ini akan disembunyikan dari riwayat aktif. Data tetap tersimpan.") },
            confirmButton = {
                TextButton(
                    enabled = !busy,
                    onClick = {
                        val id = item.optString("id")
                        runTask {
                            client().execute(
                                "conversation.update",
                                JSONObject().put("conversation_id", id).put("status", "archived")
                            )
                            if (active?.optString("id") == id) {
                                active = null
                                artifacts = emptyList()
                                jobs = emptyList()
                            }
                            archiveTarget = null
                            refreshConversations(selectId = null)
                        }
                    }
                ) { Text("Arsipkan") }
            },
            dismissButton = { TextButton(onClick = { archiveTarget = null }) { Text("Batal") } }
        )
    }
    selectedArtifact?.let { artifact ->
        AlertDialog(
            onDismissRequest = { selectedArtifact = null },
            title = { Text(artifact.optString("title")) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "Status: ${artifact.optString("status", "draft")}. Perubahan disimpan sebagai versi baru.",
                        color = Muted, fontSize = 11.sp
                    )
                    OutlinedTextField(
                        value = artifactPayloadDraft,
                        onValueChange = { artifactPayloadDraft = it },
                        modifier = Modifier.fillMaxWidth(),
                        minLines = 8,
                        maxLines = 14,
                        label = { Text("Payload JSON") }
                    )
                }
            },
            confirmButton = {
                Row {
                    TextButton(
                        enabled = !busy && artifactPayloadDraft.isNotBlank(),
                        onClick = {
                            runTask {
                                val payload = JSONObject(artifactPayloadDraft)
                                withContext(Dispatchers.IO) {
                                    client().execute(
                                        "conversation.artifact.update",
                                        JSONObject().put("conversation_id", active?.optString("id"))
                                            .put("artifact_id", artifact.optString("id"))
                                            .put("payload", payload)
                                    )
                                }
                                openConversation(active?.optString("id").orEmpty())
                                selectedArtifact = null
                            }
                        }
                    ) { Text("Simpan revisi") }
                    TextButton(onClick = { selectedArtifact = null }) { Text("Tutup") }
                }
            }
        )
    }
    if (showProviderSetup) {
        AlertDialog(
            onDismissRequest = { showProviderSetup = false },
            title = { Text("Koneksi AI") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = provider,
                        onValueChange = { provider = it },
                        label = { Text("Provider") },
                        supportingText = { Text("groq, openrouter, google, atau z.ai") },
                        singleLine = true
                    )
                    OutlinedTextField(
                        value = model,
                        onValueChange = { model = it },
                        label = { Text("ID model") },
                        singleLine = true
                    )
                    OutlinedTextField(
                        value = apiKey,
                        onValueChange = { apiKey = it },
                        label = { Text("API key") },
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true
                    )
                    Text(
                        "Kunci dienkripsi dengan Android Keystore. Teks asli tidak disimpan di preferensi, riwayat percakapan, atau log.",
                        color = Muted, fontSize = 11.sp, lineHeight = 15.sp
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = provider.isNotBlank() && model.isNotBlank() && apiKey.isNotBlank(),
                    onClick = {
                        try {
                            ProviderSecretStore.save(context, apiKey, provider.trim(), model.trim())
                            showProviderSetup = false
                            error = ""
                        } catch (_: Exception) {
                            error = "Kunci AI tidak dapat disimpan dengan aman di perangkat ini."
                        }
                    }
                ) { Text("Simpan aman") }
            },
            dismissButton = {
                Row {
                    TextButton(onClick = {
                        ProviderSecretStore.clear(context)
                        apiKey = ""
                        showProviderSetup = false
                    }) { Text("Hapus kunci") }
                    TextButton(onClick = { showProviderSetup = false }) { Text("Tutup") }
                }
            }
        )
    }
}

private fun queryAttachmentName(context: Context, uri: Uri): String {
    val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
    val clean = (name ?: uri.lastPathSegment ?: "attachment.bin")
        .replace('\\', '_').replace('/', '_').trim()
    return clean.take(240).ifBlank { "attachment.bin" }
}

private fun JSONArray?.objects(): List<JSONObject> {
    if (this == null) return emptyList()
    return (0 until length()).mapNotNull { optJSONObject(it) }
}
