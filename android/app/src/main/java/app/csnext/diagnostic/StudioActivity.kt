package app.csnext.diagnostic

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.security.SecureRandom
import java.util.UUID
import java.util.concurrent.Executors

/**
 * Native Content Studio shell for the authenticated loopback Bridge.
 *
 * The app owns the Bridge token in private SharedPreferences, starts the
 * PRoot Bridge service, performs the first Workspace/DNA -> Project -> brief
 * -> reference -> research -> planning sequence, and stages user-selected
 * content URIs into the dedicated CSNEXT_IMPORT_DIR.
 */
class StudioActivity : Activity() {
    companion object {
        private const val REQUEST_PICK_MEDIA = 4101
        private const val STUDIO_PREFS = "studio-settings"
        private const val MAX_STAGING_BYTES = 20L * 1024 * 1024 * 1024
        private val LOOPBACK_URL = Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$")
    }

    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var bridgeStatus: TextView
    private lateinit var bridgeUrlInput: EditText
    private lateinit var startBridgeButton: Button
    private lateinit var stopBridgeButton: Button
    private lateinit var checkHealthButton: Button
    private lateinit var workspaceNameInput: EditText
    private lateinit var dnaInput: EditText
    private lateinit var projectTitleInput: EditText
    private lateinit var briefInput: EditText
    private lateinit var referenceTitleInput: EditText
    private lateinit var referenceUrlInput: EditText
    private lateinit var researchClaimInput: EditText
    private lateinit var conceptAngleInput: EditText
    private lateinit var createStarterButton: Button
    private lateinit var workspaceIdInput: EditText
    private lateinit var projectIdInput: EditText
    private lateinit var saveBriefButton: Button
    private lateinit var reloadButton: Button
    private lateinit var pickButton: Button
    private lateinit var stagedStatus: TextView
    private lateinit var output: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bridgePrefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)

        bridgeStatus = TextView(this).apply {
            textSize = 15f
            text = "Bridge: unknown"
            setPadding(0, 0, 0, 12)
        }
        bridgeUrlInput = textField(
            "Bridge loopback URL",
            bridgePrefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        )
        val tokenNote = TextView(this).apply {
            text = "Bridge token: stored privately by this app (not shown)."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        startBridgeButton = Button(this).apply {
            text = "Start CS Bridge"
            setOnClickListener { startBridge() }
        }
        stopBridgeButton = Button(this).apply {
            text = "Stop CS Bridge"
            setOnClickListener {
                stopService(Intent(this@StudioActivity, CsBridgeService::class.java))
                appendLog("Bridge stop requested.")
            }
        }
        checkHealthButton = Button(this).apply {
            text = "Check Bridge health"
            setOnClickListener { checkHealth() }
        }

        workspaceNameInput = textField("Workspace name", "Studio Utama")
        dnaInput = textField("Workspace DNA JSON", "{\"tone\":\"direct\"}")
        projectTitleInput = textField("Project title", "Project Pertama")
        briefInput = textField("Project brief", "Brief awal proyek.")
        referenceTitleInput = textField("Reference title", "Sumber utama")
        referenceUrlInput = textField("Reference URL (optional)", "")
        researchClaimInput = textField("Research claim", "Klaim awal untuk diverifikasi")
        conceptAngleInput = textField("Concept angle", "Sudut pandang utama")
        createStarterButton = Button(this).apply {
            text = "Create workspace + project + research + plan"
            setOnClickListener { createStarterWorkflow() }
        }
        workspaceIdInput = textField("Workspace UUID", studioPrefs.getString("workspace_id", "") ?: "")
        projectIdInput = textField("Project UUID", studioPrefs.getString("project_id", "") ?: "")
        saveBriefButton = Button(this).apply {
            text = "Save project brief changes"
            setOnClickListener { saveBrief() }
        }
        reloadButton = Button(this).apply {
            text = "Reload workspace and project"
            setOnClickListener { reloadStudio() }
        }
        pickButton = Button(this).apply {
            text = "Pick media file and stage"
            setOnClickListener { openDocumentPicker() }
        }
        stagedStatus = TextView(this).apply {
            text = "No media staged yet."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        output = TextView(this).apply {
            textSize = 12f
            setPadding(8, 8, 8, 8)
            text = "CS-next Content Studio shell\n"
            setTextIsSelectable(true)
        }

        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(16, 16, 16, 16)
            addView(TextView(this@StudioActivity).apply {
                text = "CS-next Studio"
                textSize = 22f
                setPadding(0, 0, 0, 12)
            })
            addView(bridgeStatus)
            addView(bridgeUrlInput)
            addView(tokenNote)
            addView(startBridgeButton)
            addView(stopBridgeButton)
            addView(checkHealthButton)
            addView(sectionLabel("Workspace, Project, and first workflow"))
            addView(workspaceNameInput)
            addView(dnaInput)
            addView(projectTitleInput)
            addView(briefInput)
            addView(referenceTitleInput)
            addView(referenceUrlInput)
            addView(researchClaimInput)
            addView(conceptAngleInput)
            addView(createStarterButton)
            addView(sectionLabel("Active Workspace and Project"))
            addView(workspaceIdInput)
            addView(projectIdInput)
            addView(saveBriefButton)
            addView(reloadButton)
            addView(sectionLabel("Media document-picker staging"))
            addView(pickButton)
            addView(stagedStatus)
            addView(sectionLabel("Output"))
            addView(Button(this@StudioActivity).apply {
                text = "Copy output"
                setOnClickListener {
                    val cm = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                    cm.setPrimaryClip(ClipData.newPlainText("CS-next Studio log", output.text))
                    appendLog("Output copied to clipboard.")
                }
            })
            addView(output)
        }
        setContentView(ScrollView(this).apply { addView(form) })
    }

    private fun textField(hintText: String, initial: String = ""): EditText =
        EditText(this).apply {
            hint = hintText
            setText(initial)
            setSingleLine(false)
        }

    private fun sectionLabel(value: String): TextView = TextView(this).apply {
        text = value
        textSize = 16f
        setPadding(0, 16, 0, 4)
    }

    private fun ensureBridgeToken(): String {
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val existing = prefs.getString("bridge_token", "").orEmpty().trim()
        if (existing.length >= 32) return existing
        val bytes = ByteArray(32)
        SecureRandom().nextBytes(bytes)
        val token = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        check(prefs.edit().putString("bridge_token", token).commit()) {
            "Cannot save Bridge token in private storage"
        }
        return token
    }

    private fun saveBridgeUrl(url: String): Int {
        check(LOOPBACK_URL.matches(url)) {
            "Bridge URL must be a loopback http URL such as http://127.0.0.1:8765"
        }
        val port = Uri.parse(url).port
        check(port in 1024..65535) { "Bridge port must be between 1024 and 65535" }
        check(getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE).edit()
            .putString("bridge_url", url)
            .putInt("bridge_port", port)
            .commit()) { "Cannot save Bridge settings" }
        return port
    }

    private fun bridgeClient(url: String): CsBridgeClient = CsBridgeClient(url, ensureBridgeToken())

    private fun startBridge() {
        try {
            val url = bridgeUrlInput.text.toString().trim()
            val port = saveBridgeUrl(url)
            ensureBridgeToken()
            val intent = Intent(this, CsBridgeService::class.java)
                .setAction(CsBridgeService.ACTION_START)
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
                startForegroundService(intent)
            } else {
                startService(intent)
            }
            appendLog("Bridge start requested on 127.0.0.1:$port")
            appendLog("Bridge log: ${File(filesDir, "logs/cs-bridge.log").absolutePath}")
        } catch (e: Exception) {
            appendLog("FAIL bridge start: ${e.javaClass.simpleName}: ${e.message}")
        }
    }

    private fun checkHealth() {
        val url = bridgeUrlInput.text.toString().trim()
        worker.execute {
            try {
                val health = bridgeClient(url).health()
                val ready = health.optBoolean("bridge_ready")
                val productReady = health.optBoolean("product_ready")
                val service = health.optString("service")
                runOnUiThread {
                    bridgeStatus.text = "Bridge: ${if (ready) "ready" else "not ready"} · product: ${if (productReady) "ready" else "not ready"}"
                }
                appendLog("Health: service=$service bridge_ready=$ready product_ready=$productReady")
            } catch (e: Exception) {
                runOnUiThread { bridgeStatus.text = "Bridge: unavailable" }
                appendLog("FAIL health: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun createStarterWorkflow() {
        val url = bridgeUrlInput.text.toString().trim()
        val workspaceName = workspaceNameInput.text.toString().trim()
        val dnaText = dnaInput.text.toString().trim()
        val projectTitle = projectTitleInput.text.toString().trim()
        val brief = briefInput.text.toString().trim()
        val referenceTitle = referenceTitleInput.text.toString().trim()
        val referenceUrl = referenceUrlInput.text.toString().trim()
        val claim = researchClaimInput.text.toString().trim()
        val angle = conceptAngleInput.text.toString().trim()
        if (workspaceName.isEmpty() || projectTitle.isEmpty() || claim.isEmpty()) {
            appendLog("Workspace name, Project title, and Research claim are required.")
            return
        }
        val dna = try {
            if (dnaText.isEmpty()) JSONObject() else JSONObject(dnaText)
        } catch (_: Exception) {
            appendLog("Workspace DNA must be a valid JSON object.")
            return
        }
        worker.execute {
            try {
                val client = bridgeClient(url)
                val workspace = client.execute("workspace.create", JSONObject()
                    .put("name", workspaceName)
                    .put("description", "")
                    .put("dna", dna))
                val workspaceId = workspace.optString("id")
                check(workspaceId.isNotBlank()) { "Bridge did not return a workspace ID" }
                val project = client.execute("project.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("title", projectTitle)
                    .put("brief", brief))
                val projectId = project.optString("id")
                check(projectId.isNotBlank()) { "Bridge did not return a project ID" }
                val referenceInput = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("title", referenceTitle.ifEmpty { "Sumber utama" })
                if (referenceUrl.isNotEmpty()) referenceInput.put("source_url", referenceUrl)
                val reference = client.execute("reference.create", referenceInput)
                val referenceId = reference.optString("id")
                check(referenceId.isNotBlank()) { "Bridge did not return a reference ID" }
                client.execute("research.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("claim", claim)
                    .put("reference_ids", JSONArray().put(referenceId))
                    .put("verdict", "unverified"))
                client.execute("planning.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("concept", JSONObject().put("angle", angle))
                    .put("script", JSONArray().put(JSONObject()
                        .put("label", "Draft")
                        .put("text", claim)))
                    .put("scenes", JSONArray()))
                getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE).edit()
                    .putString("workspace_id", workspaceId)
                    .putString("project_id", projectId)
                    .apply()
                runOnUiThread {
                    workspaceIdInput.setText(workspaceId)
                    projectIdInput.setText(projectId)
                }
                appendLog("PASS starter workflow: workspace=$workspaceId project=$projectId reference=$referenceId")
            } catch (e: Exception) {
                appendLog("FAIL starter workflow: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun saveBrief() {
        val url = bridgeUrlInput.text.toString().trim()
        val workspaceId = workspaceIdInput.text.toString().trim()
        val projectId = projectIdInput.text.toString().trim()
        val brief = briefInput.text.toString().trim()
        if (workspaceId.isEmpty() || projectId.isEmpty()) {
            appendLog("Workspace UUID and Project UUID are required.")
            return
        }
        worker.execute {
            try {
                bridgeClient(url).execute("project.update", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("brief", brief))
                appendLog("PASS project brief updated for project=$projectId")
            } catch (e: Exception) {
                appendLog("FAIL save brief: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun reloadStudio() {
        val url = bridgeUrlInput.text.toString().trim()
        val workspaceId = workspaceIdInput.text.toString().trim()
        val projectId = projectIdInput.text.toString().trim()
        if (workspaceId.isEmpty() || projectId.isEmpty()) {
            appendLog("Workspace UUID and Project UUID are required.")
            return
        }
        worker.execute {
            try {
                val client = bridgeClient(url)
                val workspace = client.execute("workspace.get", JSONObject().put("workspace_id", workspaceId))
                val project = client.execute("project.get", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId))
                val projectBrief = project.optString("brief")
                runOnUiThread { if (projectBrief.isNotEmpty()) briefInput.setText(projectBrief) }
                appendLog("Reloaded workspace=${workspace.optString("name")} project=${project.optString("title")} status=${project.optString("status")}")
            } catch (e: Exception) {
                appendLog("FAIL reload: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun openDocumentPicker() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        @Suppress("DEPRECATION")
        startActivityForResult(intent, REQUEST_PICK_MEDIA)
    }

    @Deprecated("Deprecated in Android API 30; framework Activity is used for minSdk 24 compatibility.")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_PICK_MEDIA || resultCode != RESULT_OK) return
        val uri = data?.data ?: return
        val workspaceId = workspaceIdInput.text.toString().trim()
        val projectId = projectIdInput.text.toString().trim()
        val url = bridgeUrlInput.text.toString().trim()
        pickButton.isEnabled = false
        worker.execute {
            try {
                stageAndMaybeImport(uri, workspaceId, projectId, url)
            } catch (e: Exception) {
                appendLog("FAIL document staging: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { pickButton.isEnabled = true }
            }
        }
    }

    private fun stageAndMaybeImport(uri: Uri, workspaceId: String, projectId: String, url: String) {
        val importDir = File(filesDir, "csdata/import-staging").apply { mkdirs() }
        val displayName = queryDisplayName(uri)?.takeIf { it.isNotBlank() } ?: "media"
        val safeName = displayName
            .replace(Regex("[^A-Za-z0-9._-]+"), "_")
            .trim('_', '.')
            .take(80)
            .ifBlank { "media" }
        val targetName = "${UUID.randomUUID()}-$safeName"
        val target = File(importDir, targetName)
        val temp = File(importDir, ".$targetName.part")
        var total = 0L
        try {
            val input = contentResolver.openInputStream(uri)
                ?: throw IllegalStateException("Cannot open selected document")
            input.use { source ->
                FileOutputStream(temp).use { destination ->
                    val buffer = ByteArray(1 shl 20)
                    while (true) {
                        val count = source.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > MAX_STAGING_BYTES) {
                            throw IllegalStateException("Selected file exceeds the 20 GiB staging limit")
                        }
                        destination.write(buffer, 0, count)
                    }
                }
            }
            if (!temp.renameTo(target)) {
                throw IllegalStateException("Cannot activate staged media file")
            }
        } catch (e: Exception) {
            temp.delete()
            target.delete()
            throw e
        }
        val guestPath = "/mnt/csimport/$targetName"
        runOnUiThread {
            stagedStatus.text = "Staged: $targetName ($total bytes) -> $guestPath"
        }
        appendLog("Staged media: $displayName ($total bytes) at $guestPath")
        if (workspaceId.isEmpty() || projectId.isEmpty()) {
            appendLog("Staging complete. Create or select a Workspace and Project before importing.")
            return
        }
        val mime = contentResolver.getType(uri).orEmpty()
        val assetType = guessAssetType(displayName, mime)
        val client = bridgeClient(url)
        val asset = client.execute("workspace_media.import", JSONObject()
            .put("workspace_id", workspaceId)
            .put("source_path", guestPath)
            .put("title", displayName)
            .put("asset_type", assetType))
        val assetId = asset.optString("id")
        check(assetId.isNotBlank()) { "Bridge did not return a media asset ID" }
        client.execute("project.media.link", JSONObject()
            .put("workspace_id", workspaceId)
            .put("project_id", projectId)
            .put("id", assetId))
        runOnUiThread {
            stagedStatus.text = "Imported: $displayName (asset $assetId) and linked to project"
        }
        appendLog("PASS document staging and import: asset=$assetId type=$assetType")
    }

    private fun queryDisplayName(uri: Uri): String? {
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (index >= 0) return cursor.getString(index)
            }
        }
        return uri.lastPathSegment
    }

    private fun guessAssetType(name: String, mime: String): String {
        val lowerMime = mime.lowercase()
        val extension = name.substringAfterLast('.', "").lowercase()
        return when {
            lowerMime.startsWith("image/") -> "image"
            lowerMime.startsWith("video/") -> "video"
            lowerMime.startsWith("audio/") -> "audio"
            extension in setOf("srt", "vtt", "ass") -> "subtitle"
            extension in setOf("pdf", "doc", "docx", "txt", "md", "rtf", "odt") -> "document"
            extension in setOf("psd", "aep", "prproj", "blend", "fig") -> "project_file"
            else -> "other"
        }
    }

    private fun appendLog(line: String) {
        runOnUiThread { output.append("\n$line") }
    }

    override fun onDestroy() {
        worker.shutdown()
        super.onDestroy()
    }
}
