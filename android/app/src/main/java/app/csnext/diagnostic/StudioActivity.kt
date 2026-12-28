package app.csnext.diagnostic

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder
import java.security.SecureRandom
import java.util.UUID
import java.util.concurrent.Executors

private class ScriptFormRow(
    val container: LinearLayout,
    val label: EditText,
    val text: EditText,
    val notes: EditText,
)

private class SceneFormRow(
    val container: LinearLayout,
    val base: JSONObject,
    val title: EditText,
    val duration: EditText,
    val narration: EditText,
    val visualDirection: EditText,
    val onScreenText: EditText,
    val audioDirection: EditText,
    val editingDirection: EditText,
    val transition: EditText,
    val productionNotes: EditText,
)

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
    private val studioSectionControls = linkedMapOf<String, Pair<LinearLayout, Button>>()
    private lateinit var bridgeStatus: TextView
    private lateinit var bridgeUrlInput: EditText
    private lateinit var startBridgeButton: Button
    private lateinit var stopBridgeButton: Button
    private lateinit var checkHealthButton: Button
    private lateinit var workspaceNameInput: EditText
    private lateinit var projectTitleInput: EditText
    private lateinit var briefInput: EditText
    private lateinit var referenceTitleInput: EditText
    private lateinit var referenceUrlInput: EditText
    private lateinit var researchClaimInput: EditText
    private lateinit var discoveryQueryInput: EditText
    private lateinit var discoveryStatus: TextView
    private lateinit var discoverButton: Button
    private lateinit var promoteCandidateButton: Button
    private lateinit var cybaraUrlInput: EditText
    private lateinit var cybaraStatus: TextView
    private lateinit var startCybaraButton: Button
    private lateinit var stopCybaraButton: Button
    private lateinit var providerSpinner: Spinner
    private lateinit var modelInput: EditText
    private lateinit var providerKeyInput: EditText
    private lateinit var confirmFreeTier: CheckBox
    private lateinit var allowMcpExtensions: CheckBox
    private lateinit var registerProviderButton: Button
    private lateinit var applyPolicyButton: Button
    private lateinit var registerMcpButton: Button
    private lateinit var checkMcpButton: Button
    private lateinit var mcpStatus: TextView
    private lateinit var evidenceExcerptInput: EditText
    private lateinit var conceptAngleInput: EditText
    private lateinit var draftScriptInput: EditText
    private lateinit var workflowStatus: TextView
    private lateinit var creativeWorkflowStatus: TextView
    private lateinit var loadCreativeWorkflowButton: Button
    private lateinit var runWorkflowStepButton: Button
    private lateinit var workflowDnaInput: EditText
    private lateinit var generateWorkflowDnaButton: Button
    private lateinit var workflowDnaAiStatus: TextView
    private lateinit var saveWorkflowDnaButton: Button
    private lateinit var workflowBriefInput: EditText
    private lateinit var saveWorkflowBriefButton: Button
    private lateinit var reviewResearchButton: Button
    private lateinit var loadConceptEditorButton: Button
    private lateinit var loadScriptEditorButton: Button
    private lateinit var loadScenePlanEditorButton: Button
    private lateinit var workflowArtifactInput: EditText
    private lateinit var saveWorkflowArtifactButton: Button
    private lateinit var conceptAngleField: EditText
    private lateinit var conceptHookField: EditText
    private lateinit var conceptAudienceField: EditText
    private lateinit var conceptPromiseField: EditText
    private lateinit var conceptFormatField: EditText
    private lateinit var conceptDurationField: EditText
    private lateinit var conceptDifferentiatorField: EditText
    private lateinit var conceptStructureField: EditText
    private lateinit var saveConceptFormButton: Button
    private lateinit var scriptSectionsContainer: LinearLayout
    private lateinit var addScriptSectionButton: Button
    private lateinit var saveScriptFormButton: Button
    private lateinit var sceneRowsContainer: LinearLayout
    private lateinit var addSceneRowButton: Button
    private lateinit var saveScenePlanFormButton: Button
    private lateinit var workflowFormStatus: TextView
    private val scriptRows = mutableListOf<ScriptFormRow>()
    private val sceneRows = mutableListOf<SceneFormRow>()
    private var latestConceptData: JSONObject? = null
    private var latestScriptData: JSONArray? = null
    private var latestScenePlanData: JSONArray? = null
    private var latestResearchForReviewId = ""
    private var latestConceptJson = ""
    private var latestScriptJson = ""
    private var latestScenePlanJson = ""
    private var workflowEditArtifactId = ""
    private var workflowEditArtifactType = ""
    private var workflowNotice = ""
    private var workflowLoadedKey = ""
    private lateinit var approveConceptButton: Button
    private lateinit var approveScriptButton: Button
    private lateinit var approveScenePlanButton: Button
    private var latestConceptId: String = ""
    private var latestScriptId: String = ""
    private var latestScenePlanId: String = ""
    private lateinit var createStarterButton: Button
    private lateinit var saveBriefButton: Button
    private lateinit var reloadButton: Button
    private lateinit var pickButton: Button
    private lateinit var stagedStatus: TextView
    private lateinit var exportContentIdInput: EditText
    private lateinit var approvedContentSpinner: Spinner
    private lateinit var loadApprovedContentButton: Button
    private lateinit var approvedContentStatus: TextView
    private lateinit var exportStatus: TextView
    private lateinit var createExportButton: Button
    private lateinit var shareExportButton: Button
    private lateinit var publicationPlatformInput: EditText
    private lateinit var publicationFormatInput: EditText
    private lateinit var publicationAccountSpinner: Spinner
    private lateinit var loadPublicationAccountsButton: Button
    private lateinit var preparePublicationButton: Button
    private lateinit var publicationStatus: TextView
    private lateinit var createHandoffButton: Button
    private lateinit var shareHandoffButton: Button
    private lateinit var handoffPackageStatus: TextView
    private lateinit var contentTitleInput: EditText
    private lateinit var contentTypeInput: EditText
    private lateinit var contentSummaryInput: EditText
    private lateinit var contentBodyInput: EditText
    private lateinit var contentSpinner: Spinner
    private lateinit var loadContentButton: Button
    private lateinit var saveContentButton: Button
    private lateinit var reviewContentButton: Button
    private lateinit var approveContentButton: Button
    private lateinit var contentStatus: TextView
    private lateinit var chatAgentNameInput: EditText
    private lateinit var chatMessageInput: EditText
    private lateinit var sendChatButton: Button
    private lateinit var analyzeReferenceButton: Button
    private lateinit var chatResponse: TextView
    private lateinit var questionChoicePanel: LinearLayout
    private lateinit var questionCustomInput: EditText
    private lateinit var questionCustomSendButton: Button
    private lateinit var createArchiveButton: Button
    private lateinit var openArchiveButton: Button
    private lateinit var shareArchiveButton: Button
    private lateinit var archiveStatus: TextView
    private lateinit var output: TextView
    private var latestExportDir: File? = null
    private var latestArchiveFile: File? = null
    private var latestHandoffFile: File? = null
    private var lastChatSessionId = ""
    private var suppressContentSpinner = false
    private val approvedContentIds = mutableListOf<String>()
    private val allContentIds = mutableListOf<String>()
    private val allContentRecords = mutableListOf<JSONObject>()
    private val publicationAccountIds = mutableListOf<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bridgePrefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)

        bridgeStatus = TextView(this).apply {
            textSize = 15f
            text = "Koneksi data belum diperiksa"
            setPadding(0, 0, 0, 12)
        }
        bridgeUrlInput = textField(
            "Bridge loopback URL",
            bridgePrefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        )
        startBridgeButton = Button(this).apply {
            text = "Mulai layanan data lokal"
            setOnClickListener { startBridge() }
        }
        stopBridgeButton = Button(this).apply {
            text = "Hentikan layanan data lokal"
            setOnClickListener {
                stopService(Intent(this@StudioActivity, CsBridgeService::class.java))
                appendLog("Bridge stop requested.")
            }
        }
        checkHealthButton = Button(this).apply {
            text = "Periksa koneksi"
            setOnClickListener { checkHealth() }
        }

        workspaceNameInput = textField("Nama studio", "Studio Saya")
        projectTitleInput = textField("Nama proyek", "")
        briefInput = textField("Ide: apa yang ingin dibuat?", "")
        referenceTitleInput = textField("Judul sumber", "")
        referenceUrlInput = textField("Tautan sumber publik", "")
        researchClaimInput = textField("Klaim yang ingin diperiksa", "")
        discoveryQueryInput = textField("Cari sumber publik (Wikipedia / Crossref)", "")
        discoveryStatus = TextView(this).apply { text = "Pencarian publik belum dijalankan"; textSize = 13f }
        discoverButton = Button(this).apply {
            text = "Cari sumber publik"
            setOnClickListener { runResearchDiscovery() }
        }
        promoteCandidateButton = Button(this).apply {
            text = "Jadikan kandidat pertama sebagai referensi"
            isEnabled = false
            setOnClickListener { promoteFirstResearchCandidate() }
        }
        val cybaraPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        cybaraUrlInput = textField(
            "Cybara gateway loopback URL",
            cybaraPrefs.getString("gateway_url", "http://127.0.0.1:4269") ?: "http://127.0.0.1:4269"
        )
        cybaraStatus = TextView(this).apply {
            textSize = 13f
            text = if (CybaraGatewayService.isRunning) "Cybara gateway: service aktif" else "Cybara gateway: belum dimulai"
        }
        startCybaraButton = Button(this).apply {
            text = "Mulai AI agent (Cybara)"
            setOnClickListener { startCybaraFromStudio() }
        }
        stopCybaraButton = Button(this).apply {
            text = "Hentikan AI agent"
            setOnClickListener {
                stopService(Intent(this@StudioActivity, CybaraGatewayService::class.java))
                cybaraStatus.text = "Permintaan penghentian Cybara dikirim."
            }
        }
        val providerIds = listOf("kilo", "groq", "google", "openrouter", "z.ai")
        val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        providerSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@StudioActivity, android.R.layout.simple_spinner_item,
                listOf("Kilo Gateway (free)", "Groq", "Google AI", "OpenRouter", "Z.AI")
            ).apply { setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item) }
        }
        providerSpinner.setSelection(providerIds.indexOf(providerPrefs.getString("provider", "kilo")).coerceAtLeast(0))
        modelInput = textField("ID model provider", providerPrefs.getString("model", "kilo-auto/free") ?: "kilo-auto/free")
        providerKeyInput = textField("API key provider (kosongkan untuk Kilo anonim)", "")
        providerKeyInput.inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
        confirmFreeTier = CheckBox(this).apply { text = "Konfirmasi model Groq/Google termasuk free tier" }
        allowMcpExtensions = CheckBox(this).apply {
            text = "Izinkan instalasi extension oleh agent (diaudit)"
            isChecked = providerPrefs.getBoolean("mcp_allow_extensions", true)
        }
        registerProviderButton = Button(this).apply {
            text = "Simpan provider ke Cybara"
            setOnClickListener {
                isEnabled = false
                worker.execute {
                    try {
                        val provider = providerIds[providerSpinner.selectedItemPosition]
                        val model = modelInput.text.toString().trim().ifBlank {
                            if (provider == "kilo") "kilo-auto/free" else ""
                        }
                        CybaraConfiguration.registerProvider(
                            this@StudioActivity, provider, model, providerKeyInput.text.toString().trim(),
                            cybaraUrlInput.text.toString().trim(), ensureCybaraApiKey(),
                            confirmFreeTier.isChecked, ::appendLog
                        )
                        runOnUiThread { cybaraStatus.text = "Provider $provider tersimpan." }
                    } catch (e: Exception) {
                        appendLog("FAIL provider: ${e.message ?: e.javaClass.simpleName}")
                    } finally { runOnUiThread { registerProviderButton.isEnabled = true } }
                }
            }
        }
        applyPolicyButton = Button(this).apply {
            text = "Terapkan kebijakan keamanan agent"
            setOnClickListener {
                isEnabled = false
                worker.execute {
                    try {
                        CybaraConfiguration.applyGatewayPolicy(
                            this@StudioActivity, cybaraUrlInput.text.toString().trim(),
                            ensureCybaraApiKey(), ::appendLog
                        )
                    } catch (e: Exception) {
                        appendLog("FAIL policy: ${e.message ?: e.javaClass.simpleName}")
                    } finally { runOnUiThread { applyPolicyButton.isEnabled = true } }
                }
            }
        }
        registerMcpButton = Button(this).apply {
            text = "Hubungkan tools CS (MCP)"
            setOnClickListener {
                isEnabled = false
                worker.execute {
                    try {
                        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
                        val projectId = studioPrefs.getString("project_id", "").orEmpty()
                        check(workspaceId.isNotBlank() && projectId.isNotBlank()) {
                            "Buat atau pilih Workspace dan Project terlebih dahulu."
                        }
                        CybaraConfiguration.registerMcpServers(
                            this@StudioActivity, "$workspaceId:$projectId",
                            cybaraUrlInput.text.toString().trim(), ensureCybaraApiKey(),
                            allowMcpExtensions.isChecked, ::appendLog
                        )
                        runOnUiThread { cybaraStatus.text = "CS MCP terhubung ke Cybara." }
                    } catch (e: Exception) {
                        appendLog("FAIL MCP: ${e.message ?: e.javaClass.simpleName}")
                    } finally { runOnUiThread { registerMcpButton.isEnabled = true } }
                }
            }
        }
        checkMcpButton = Button(this).apply {
            text = "Periksa status MCP"
            setOnClickListener {
                isEnabled = false
                worker.execute {
                    try {
                        val url = cybaraUrlInput.text.toString().trim()
                        check(Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(url)) {
                            "URL gateway harus loopback HTTP."
                        }
                        val data = gatewayRequest("GET", "$url/api/mcp/servers", ensureCybaraApiKey(), null)
                        val list = data.optJSONArray("servers") ?: data.optJSONArray("data") ?: data
                        val lines = mutableListOf<String>()
                        val servers = if (list is JSONArray) list else JSONArray()
                        for (index in 0 until servers.length()) {
                            val item = servers.optJSONObject(index) ?: continue
                            val name = item.optString("name").ifBlank { item.optString("id") }
                            val state = item.optString("status").ifBlank { "unknown" }
                            val tools = item.optInt("toolCount", 0)
                            val marker = if (state == "running") "OK" else "BELUM BERJALAN"
                            lines.add("$name: $state ($tools tool) $marker")
                        }
                        val summary = if (lines.isEmpty()) "Belum ada MCP server terdaftar." else lines.joinToString("\n")
                        runOnUiThread { mcpStatus.text = summary }
                        appendLog("MCP status check: ${lines.size} server")
                    } catch (e: Exception) {
                        runOnUiThread { mcpStatus.text = "Gagal memeriksa MCP: ${e.message ?: e.javaClass.simpleName}" }
                        appendLog("FAIL MCP status: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { checkMcpButton.isEnabled = true }
                    }
                }
            }
        }
        mcpStatus = TextView(this).apply {
            text = "Status MCP server belum diperiksa."
            textSize = 12f
        }
        evidenceExcerptInput = textField("Kutipan persis dari sumber", "")
        conceptAngleInput = textField("Sudut pandang naskah", "")
        draftScriptInput = textField("Tulis draf naskah", "")
        workflowStatus = TextView(this).apply {
            text = "Cukup isi nama studio, nama proyek, dan ide proyek. Sumber, klaim, sudut pandang, dan draf boleh kosong agar AI agent mengisinya. Klaim tidak otomatis dianggap benar."
            textSize = 14f
            setPadding(0, 4, 0, 12)
        }
        createStarterButton = Button(this).apply {
            text = if (studioPrefs.getBoolean("workflow_in_progress", false)) {
                "Lanjutkan penyimpanan"
            } else {
                "Simpan riset dan draf baru"
            }
            setOnClickListener {
                isEnabled = false
                createStarterWorkflow()
            }
        }

        creativeWorkflowStatus = TextView(this).apply {
            text = "Muat Creative Workflow untuk meninjau Concept, Script, dan Scene Plan."
            textSize = 12f
            setPadding(0, 4, 0, 8)
        }
        loadCreativeWorkflowButton = Button(this).apply {
            text = "Muat Creative Workflow"
            setOnClickListener { loadCreativeWorkflow() }
        }
        approveConceptButton = Button(this).apply {
            text = "Setujui Concept (selected)"
            isEnabled = false
            setOnClickListener { approveArtifact(latestConceptId, "selected") }
        }
        approveScriptButton = Button(this).apply {
            text = "Setujui Script (approved)"
            isEnabled = false
            setOnClickListener { approveArtifact(latestScriptId, "approved") }
        }
        approveScenePlanButton = Button(this).apply {
            text = "Setujui Scene Plan (ready)"
            isEnabled = false
            setOnClickListener { approveArtifact(latestScenePlanId, "ready") }
        }
        runWorkflowStepButton = Button(this).apply {
            text = "Jalankan langkah berikutnya"
            contentDescription = "Minta agent menyelesaikan langkah workflow berikutnya"
            setOnClickListener { runNextWorkflowStep() }
        }
        workflowDnaInput = textField("DNA Workspace (identitas, audiens, gaya)", "")
        workflowDnaAiStatus = TextView(this).apply {
            text = "AI dapat menyusun draf dari konteks Workspace dan Project. Hasilnya tetap perlu ditinjau sebelum disimpan."
            textSize = 12f
            setTextColor(android.graphics.Color.rgb(162, 170, 182))
            setPadding(0, 2, 0, 6)
        }
        generateWorkflowDnaButton = Button(this).apply {
            text = "Susun DNA dengan AI"
            isAllCaps = false
            setOnClickListener { generateWorkflowDnaWithAgent() }
        }
        saveWorkflowDnaButton = Button(this).apply {
            text = "Simpan DNA Workspace"
            setOnClickListener { saveWorkflowDna() }
        }
        workflowBriefInput = textField("Brief Project untuk workflow", "")
        saveWorkflowBriefButton = Button(this).apply {
            text = "Simpan brief Project"
            setOnClickListener { saveWorkflowBrief() }
        }
        reviewResearchButton = Button(this).apply {
            text = "Setujui review riset terbaru"
            isEnabled = false
            setOnClickListener { approveLatestResearchReview() }
        }
        loadConceptEditorButton = Button(this).apply {
            text = "Muat Concept ke editor"
            isEnabled = false
            setOnClickListener { loadWorkflowArtifactIntoEditor("concept") }
        }
        loadScriptEditorButton = Button(this).apply {
            text = "Muat Script ke editor"
            isEnabled = false
            setOnClickListener { loadWorkflowArtifactIntoEditor("script") }
        }
        loadScenePlanEditorButton = Button(this).apply {
            text = "Muat Scene Plan ke editor"
            isEnabled = false
            setOnClickListener { loadWorkflowArtifactIntoEditor("scene_plan") }
        }
        workflowArtifactInput = EditText(this).apply {
            hint = "Draf artifact workflow (JSON)"
            setSingleLine(false)
            minLines = 4
            gravity = android.view.Gravity.TOP
        }
        saveWorkflowArtifactButton = Button(this).apply {
            text = "Simpan perubahan draf"
            isEnabled = false
            setOnClickListener { saveWorkflowArtifactEdit() }
        }
        conceptAngleField = textField("Concept: angle (wajib)", "")
        conceptHookField = textField("Concept: hook (opsional)", "")
        conceptAudienceField = textField("Concept: target audiens", "")
        conceptPromiseField = textField("Concept: janji konten", "")
        conceptFormatField = textField("Concept: format", "")
        conceptDurationField = textField("Concept: durasi target (detik)", "")
        conceptDifferentiatorField = textField("Concept: pembeda", "")
        conceptStructureField = textField("Concept: struktur narasi", "")
        saveConceptFormButton = Button(this).apply {
            text = "Simpan Concept"
            setOnClickListener { saveConceptForm() }
        }
        scriptSectionsContainer = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        addScriptSectionButton = Button(this).apply {
            text = "Tambah bagian Script"
            setOnClickListener { addScriptSectionRow(null) }
        }
        saveScriptFormButton = Button(this).apply {
            text = "Simpan Script"
            setOnClickListener { saveScriptForm() }
        }
        sceneRowsContainer = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        addSceneRowButton = Button(this).apply {
            text = "Tambah scene"
            setOnClickListener { addSceneRow(null) }
        }
        saveScenePlanFormButton = Button(this).apply {
            text = "Simpan Scene Plan"
            setOnClickListener { saveScenePlanForm() }
        }
        workflowFormStatus = TextView(this).apply {
            text = "Isi form Concept, Script, dan Scene Plan lalu simpan."
            textSize = 12f
            setPadding(0, 4, 0, 8)
        }
        addScriptSectionRow(null)
        addSceneRow(null)
        saveBriefButton = Button(this).apply {
            text = "Simpan perubahan ide"
            setOnClickListener { saveBrief() }
        }
        reloadButton = Button(this).apply {
            text = "Muat ulang draf tersimpan"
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
        exportContentIdInput = textField(
            "Content ID yang sudah approved",
            studioPrefs.getString("content_id", "") ?: ""
        )
        approvedContentSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@StudioActivity,
                android.R.layout.simple_spinner_item,
                mutableListOf("Belum ada Content approved")
            ).apply {
                setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
            onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
                override fun onNothingSelected(parent: android.widget.AdapterView<*>?) {}
                override fun onItemSelected(parent: android.widget.AdapterView<*>?, view: android.view.View?, position: Int, id: Long) {
                    if (position in approvedContentIds.indices) {
                        exportContentIdInput.setText(approvedContentIds[position])
                    }
                }
            }
        }
        loadApprovedContentButton = Button(this).apply {
            text = "Muat Content approved"
            setOnClickListener { loadApprovedContent() }
        }
        approvedContentStatus = TextView(this).apply {
            text = "Belum ada daftar Content."
            textSize = 12f
        }
        exportStatus = TextView(this).apply {
            text = "Export belum dibuat."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        createExportButton = Button(this).apply {
            text = "Buat dan buka export teks"
            setOnClickListener { createAndOpenExport() }
        }
        shareExportButton = Button(this).apply {
            text = "Bagikan file export terakhir"
            isEnabled = false
            setOnClickListener { shareLatestExport() }
        }
        publicationPlatformInput = textField("Platform publikasi", "")
        publicationFormatInput = textField("Format/variant platform", "")
        publicationAccountSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@StudioActivity,
                android.R.layout.simple_spinner_item,
                mutableListOf("Tidak pilih akun")
            ).apply {
                setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
        }
        loadPublicationAccountsButton = Button(this).apply {
            text = "Muat akun Project"
            setOnClickListener { loadPublicationAccounts() }
        }
        preparePublicationButton = Button(this).apply {
            text = "Siapkan handoff manual"
            setOnClickListener { prepareManualPublicationHandoff() }
        }
        publicationStatus = TextView(this).apply {
            text = "Handoff belum disiapkan."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        createHandoffButton = Button(this).apply {
            text = "Buat paket handoff (ZIP)"
            setOnClickListener { createHandoffPackage() }
        }
        shareHandoffButton = Button(this).apply {
            text = "Bagikan paket handoff"
            isEnabled = false
            setOnClickListener { shareLatestHandoffPackage() }
        }
        handoffPackageStatus = TextView(this).apply {
            text = "Paket handoff belum dibuat."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        contentTitleInput = textField("Judul Content", "")
        contentTypeInput = textField("Jenis Content (article, video, ...)", "article")
        contentSummaryInput = textField("Ringkasan Content", "")
        contentBodyInput = textField("Isi atau naskah Content", "")
        contentStatus = TextView(this).apply {
            text = "Belum ada Content dipilih."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        contentSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@StudioActivity,
                android.R.layout.simple_spinner_item,
                mutableListOf("Belum ada Content")
            ).apply {
                setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
            onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
                override fun onNothingSelected(parent: android.widget.AdapterView<*>?) {}
                override fun onItemSelected(parent: android.widget.AdapterView<*>?, view: android.view.View?, position: Int, id: Long) {
                    if (suppressContentSpinner || position !in allContentIds.indices) return
                    val record = allContentRecords.getOrNull(position) ?: return
                    val contentId = allContentIds[position]
                    getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE).edit().putString("content_id", contentId).apply()
                    contentTitleInput.setText(record.optString("title"))
                    contentTypeInput.setText(record.optString("content_type").ifBlank { "article" })
                    contentSummaryInput.setText(record.optString("summary"))
                    contentBodyInput.setText(record.optString("body"))
                    exportContentIdInput.setText(contentId)
                    contentStatus.text = "Content dipilih: ${record.optString("title")} · ${record.optString("status")}"
                }
            }
        }
        loadContentButton = Button(this).apply {
            text = "Muat daftar Content"
            setOnClickListener { loadAllContent() }
        }
        saveContentButton = Button(this).apply {
            text = "Simpan Content draft"
            setOnClickListener { saveContent() }
        }
        reviewContentButton = Button(this).apply {
            text = "Ajukan review"
            setOnClickListener { updateSelectedContentStatus("in_review") }
        }
        approveContentButton = Button(this).apply {
            text = "Setujui Content"
            setOnClickListener { updateSelectedContentStatus("approved") }
        }
        chatAgentNameInput = textField(
            "Nama agent Cybara",
            "CS-next " + providerPrefs.getString("provider", "kilo") + " agent"
        )
        chatMessageInput = textField("Tulis instruksi untuk agent", "")
        sendChatButton = Button(this).apply {
            text = "Kirim ke agent"
            setOnClickListener { sendAgentChat() }
        }
        analyzeReferenceButton = Button(this).apply {
            text = "Analisis media referensi tersimpan"
            contentDescription = "Minta agent memeriksa visual dan audio referensi tersimpan"
            setOnClickListener { analyzeCurrentReferenceWithAgent() }
        }
        chatResponse = TextView(this).apply {
            text = "Respons agent akan tampil di sini."
            textSize = 12f
            setPadding(0, 0, 0, 8)
            setTextIsSelectable(true)
        }
        questionCustomInput = textField("Tulis arahan Anda sendiri", "")
        questionCustomInput.visibility = android.view.View.GONE
        questionCustomSendButton = Button(this).apply {
            text = "Kirim arahan sendiri"
            visibility = android.view.View.GONE
            setOnClickListener {
                val custom = questionCustomInput.text.toString().trim()
                if (custom.isBlank()) {
                    chatResponse.text = "Tulis arahan Anda sendiri terlebih dahulu."
                } else {
                    answerAgentQuestion(custom)
                }
            }
        }
        questionChoicePanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = android.view.View.GONE
            addView(TextView(this@StudioActivity).apply {
                text = "Agent bertanya. Pilih cara menjawab:"
                textSize = 12f
                setPadding(0, 4, 0, 4)
            })
            addView(Button(this@StudioActivity).apply {
                text = "AI tentukan sendiri"
                setOnClickListener {
                    answerAgentQuestion(
                        "AI tentukan sendiri. Pilih keputusan terbaik dari konteks yang tersedia dan sebutkan asumsi penting."
                    )
                }
            })
            addView(Button(this@StudioActivity).apply {
                text = "Saya ingin memberikan arahan sendiri"
                setOnClickListener {
                    questionCustomInput.visibility = android.view.View.VISIBLE
                    questionCustomSendButton.visibility = android.view.View.VISIBLE
                    questionCustomInput.requestFocus()
                }
            })
            addView(questionCustomInput)
            addView(questionCustomSendButton)
            addView(Button(this@StudioActivity).apply {
                text = "Lewati pertanyaan"
                setOnClickListener {
                    answerAgentQuestion(
                        "Lewati pertanyaan ini. Lanjutkan dengan keputusan terbaik yang didukung konteks dan tuliskan asumsinya."
                    )
                }
            })
        }
        createArchiveButton = Button(this).apply {
            text = "Buat arsip media (ZIP)"
            setOnClickListener { createArchiveExport() }
        }
        openArchiveButton = Button(this).apply {
            text = "Buka arsip"
            isEnabled = false
            setOnClickListener { latestArchiveFile?.let { openArchiveFile(it) } }
        }
        shareArchiveButton = Button(this).apply {
            text = "Bagikan arsip"
            isEnabled = false
            setOnClickListener { shareLatestArchive() }
        }
        archiveStatus = TextView(this).apply {
            text = "Arsip media belum dibuat."
            textSize = 12f
            setPadding(0, 0, 0, 8)
        }
        output = TextView(this).apply {
            textSize = 12f
            setPadding(8, 8, 8, 8)
            text = "CS-next Content Studio shell\n"
            setTextIsSelectable(true)
        }

        // Provider, gateway and MCP configuration are advanced settings, not the
        // primary content-creation workflow. Keep them available but collapsed.
        val aiSettingsPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            tag = "ai_settings_panel"
            visibility = android.view.View.GONE
            if (!BuildConfig.PRODUCT_BUILD) {
                addView(sectionLabel("Koneksi AI agent"))
                addView(cybaraUrlInput)
                addView(startCybaraButton)
                addView(stopCybaraButton)
            }
            addView(cybaraStatus)
            addView(sectionLabel("Provider AI"))
            addView(providerSpinner)
            addView(modelInput)
            addView(providerKeyInput)
            addView(confirmFreeTier)
            addView(registerProviderButton)
            addView(applyPolicyButton)
            addView(sectionLabel("Tools dan izin agent"))
            addView(allowMcpExtensions)
            addView(registerMcpButton)
            addView(checkMcpButton)
            addView(mcpStatus)
        }
        val aiSettingsToggle = Button(this).apply {
            text = "Pengaturan AI & integrasi"
            contentDescription = "Buka atau tutup pengaturan AI dan integrasi"
            setOnClickListener {
                val expanded = aiSettingsPanel.visibility != android.view.View.VISIBLE
                aiSettingsPanel.visibility = if (expanded) android.view.View.VISIBLE else android.view.View.GONE
                text = if (expanded) "Tutup pengaturan AI & integrasi" else "Pengaturan AI & integrasi"
            }
        }

        val copyOutputButton = Button(this).apply {
            text = "Salin log teknis"
            setOnClickListener {
                val cm = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("CS-next Studio log", output.text))
                appendLog("Output copied to clipboard.")
            }
        }
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 18, 18, 24)
            setBackgroundColor(android.graphics.Color.rgb(13, 17, 23))
            addView(Button(this@StudioActivity).apply {
                text = "‹ Kembali ke Project"
                isAllCaps = false
                setOnClickListener { finish() }
            })
            addView(TextView(this@StudioActivity).apply {
                text = "CS-next Studio"
                textSize = 27f
                setTextColor(android.graphics.Color.rgb(241, 243, 246))
                setPadding(0, 0, 0, 3)
            })
            val activeProjectContext = listOf(
                intent.getStringExtra("workspace_name").orEmpty(),
                intent.getStringExtra("project_title").orEmpty()
            ).filter { it.isNotBlank() }.joinToString(" · ")
            if (activeProjectContext.isNotBlank()) {
                addView(TextView(this@StudioActivity).apply {
                    text = activeProjectContext
                    textSize = 12f
                    setTextColor(android.graphics.Color.rgb(162, 170, 182))
                    setPadding(0, 0, 0, 5)
                })
            }
            addView(TextView(this@StudioActivity).apply {
                text = "Kembangkan ide, kelola referensi, dan lanjutkan produksi konten."
                textSize = 14f
                setTextColor(android.graphics.Color.rgb(162, 170, 182))
                setPadding(0, 0, 0, 14)
            })
            addView(collapsibleSection(
                "Mulai & arah konten", true,
                workflowStatus, workspaceNameInput, projectTitleInput, briefInput,
                chatAgentNameInput, chatMessageInput, sendChatButton, analyzeReferenceButton,
                chatResponse, questionChoicePanel, createStarterButton
            ))
            addView(collapsibleSection(
                "Riset & referensi", false,
                referenceTitleInput, referenceUrlInput, researchClaimInput,
                discoveryQueryInput, discoverButton, discoveryStatus, promoteCandidateButton,
                evidenceExcerptInput, reviewResearchButton
            ))
            addView(collapsibleSection(
                "Pengembangan kreatif", false,
                creativeWorkflowStatus, loadCreativeWorkflowButton,
                approveConceptButton, approveScriptButton, approveScenePlanButton,
                runWorkflowStepButton, workflowDnaAiStatus, generateWorkflowDnaButton,
                workflowDnaInput, saveWorkflowDnaButton,
                workflowBriefInput, saveWorkflowBriefButton,
                loadConceptEditorButton, loadScriptEditorButton, loadScenePlanEditorButton,
                workflowArtifactInput, saveWorkflowArtifactButton,
                conceptAngleInput, draftScriptInput,
                conceptAngleField, conceptHookField, conceptAudienceField, conceptPromiseField,
                conceptFormatField, conceptDurationField, conceptDifferentiatorField,
                conceptStructureField, saveConceptFormButton,
                scriptSectionsContainer, addScriptSectionButton, saveScriptFormButton,
                sceneRowsContainer, addSceneRowButton, saveScenePlanFormButton, workflowFormStatus
            ))
            addView(collapsibleSection(
                "Konten & persetujuan", false,
                contentTitleInput, contentTypeInput, contentSummaryInput, contentBodyInput,
                saveContentButton, loadContentButton, contentSpinner,
                reviewContentButton, approveContentButton, contentStatus,
                saveBriefButton, reloadButton
            ))
            addView(collapsibleSection(
                "Media, ekspor & publikasi", false,
                pickButton, stagedStatus,
                exportContentIdInput, loadApprovedContentButton, approvedContentStatus,
                approvedContentSpinner, createExportButton, shareExportButton, exportStatus,
                createArchiveButton, archiveStatus, openArchiveButton, shareArchiveButton,
                publicationPlatformInput, publicationFormatInput, loadPublicationAccountsButton,
                publicationAccountSpinner, preparePublicationButton, publicationStatus,
                createHandoffButton, handoffPackageStatus, shareHandoffButton
            ))
            addView(collapsibleSection(
                "AI & integrasi", false,
                aiSettingsToggle, aiSettingsPanel
            ))
            if (!BuildConfig.PRODUCT_BUILD) {
                addView(collapsibleSection(
                    "Koneksi lokal & diagnostik", false,
                    bridgeStatus, bridgeUrlInput, startBridgeButton, checkHealthButton, stopBridgeButton
                ))
            }
            if (!BuildConfig.PRODUCT_BUILD) {
                addView(collapsibleSection("Log teknis", false, copyOutputButton, output))
            }
        }
        setContentView(ScrollView(this).apply { addView(form) })

        // Continue the selected Workspace/Project in the full Studio workflow.
        val selectedWorkspaceId = intent.getStringExtra("workspace_id").orEmpty()
        val selectedProjectId = intent.getStringExtra("project_id").orEmpty()
        if (selectedWorkspaceId.isNotBlank() && selectedProjectId.isNotBlank()) {
            check(studioPrefs.edit()
                .putString("workspace_id", selectedWorkspaceId)
                .putString("project_id", selectedProjectId)
                .remove("reference_id")
                .remove("research_id")
                .putBoolean("plan_saved", false)
                .putBoolean("workflow_in_progress", true)
                .commit()) { "Cannot save selected Workspace/Project" }
            createStarterButton.text = "Lanjutkan penyusunan konten"
            reloadStudio()
        } else if (studioPrefs.getString("workspace_id", "").orEmpty().isNotBlank() &&
            studioPrefs.getString("project_id", "").orEmpty().isNotBlank()
        ) {
            // Resume the saved Workspace/Project workflow on launch.
            loadCreativeWorkflow()
        }
        if (BuildConfig.PRODUCT_BUILD && RuntimeSetup.isRuntimeReady(this)) {
            if (!CsBridgeService.isRunning) startBridge()
            if (!CybaraGatewayService.isRunning) startCybaraFromStudio()
            checkHealth()
        }
    }


    private fun collapsibleSection(
        title: String,
        initiallyExpanded: Boolean,
        vararg children: android.view.View
    ): LinearLayout {
        val density = resources.displayMetrics.density
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(10, 8, 10, 8)
            background = android.graphics.drawable.GradientDrawable().apply {
                setColor(android.graphics.Color.rgb(23, 28, 36))
                cornerRadius = 14f * density
                setStroke(
                    (density).toInt().coerceAtLeast(1),
                    android.graphics.Color.rgb(43, 49, 59)
                )
            }
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = if (initiallyExpanded) android.view.View.VISIBLE else android.view.View.GONE
            setPadding(4, 8, 4, 4)
        }
        children.forEach { child -> content.addView(child) }
        val header = Button(this).apply {
            text = if (initiallyExpanded) "$title  −" else "$title  +"
            contentDescription = if (initiallyExpanded) "Tutup bagian $title" else "Buka bagian $title"
            isAllCaps = false
            textSize = 14f
            gravity = android.view.Gravity.CENTER_VERTICAL or android.view.Gravity.START
            setPadding((14 * density).toInt(), 0, (14 * density).toInt(), 0)
            setTextColor(android.graphics.Color.rgb(231, 234, 240))
            backgroundTintList = android.content.res.ColorStateList.valueOf(
                android.graphics.Color.rgb(43, 49, 59)
            )
            minimumHeight = (48 * density).toInt()
            elevation = 0f
            setOnClickListener {
                val shouldExpand = content.visibility != android.view.View.VISIBLE
                studioSectionControls.forEach { (sectionTitle, controls) ->
                    val (sectionContent, sectionHeader) = controls
                    val expanded = shouldExpand && sectionTitle == title
                    sectionContent.visibility = if (expanded) android.view.View.VISIBLE else android.view.View.GONE
                    sectionHeader.text = if (expanded) "$sectionTitle  −" else "$sectionTitle  +"
                    sectionHeader.contentDescription =
                        if (expanded) "Tutup bagian $sectionTitle" else "Buka bagian $sectionTitle"
                }
            }
        }
        studioSectionControls[title] = content to header
        panel.addView(header)
        panel.addView(content)
        val params = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = 12 }
        panel.layoutParams = params
        return panel
    }

    private fun ensureCybaraApiKey(): String {
        val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val existing = prefs.getString("gateway_api_key", "").orEmpty()
        if (existing.isNotBlank()) return existing
        val bytes = ByteArray(32)
        SecureRandom().nextBytes(bytes)
        val key = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        check(prefs.edit().putString("gateway_api_key", key).commit()) {
            "Tidak dapat menyimpan kunci gateway"
        }
        return key
    }

    private fun textField(hintText: String, initial: String = ""): EditText =
        EditText(this).apply {
            hint = hintText
            setText(initial)
            setSingleLine(false)
            setTextColor(android.graphics.Color.rgb(231, 234, 240))
            setHintTextColor(android.graphics.Color.rgb(137, 147, 162))
            backgroundTintList = android.content.res.ColorStateList.valueOf(
                android.graphics.Color.rgb(80, 91, 108)
            )
        }

    private fun sectionLabel(value: String): TextView = TextView(this).apply {
        text = value
        textSize = 16f
        setTextColor(android.graphics.Color.rgb(231, 234, 240))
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
                    bridgeStatus.text = if (ready) "Penyimpanan lokal terhubung" else "Layanan data lokal belum siap"
                }
                appendLog("Health: service=$service bridge_ready=$ready product_ready=$productReady")
                if (ready) {
                    val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
                    val savedWorkspace = studioPrefs.getString("workspace_id", "").orEmpty()
                    val savedProject = studioPrefs.getString("project_id", "").orEmpty()
                    if (savedWorkspace.isNotBlank() && savedProject.isNotBlank() &&
                        workflowLoadedKey != "$savedWorkspace:$savedProject"
                    ) {
                        // Bridge became ready after launch; resume the saved workflow now.
                        loadCreativeWorkflow()
                    }
                }
            } catch (e: Exception) {
                runOnUiThread { bridgeStatus.text = "Bridge: unavailable" }
                appendLog("FAIL health: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun loadCreativeWorkflow() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        runOnUiThread { loadCreativeWorkflowButton.isEnabled = false }
        worker.execute {
            try {
                check(workspaceId.isNotBlank() && projectId.isNotBlank()) {
                    "Buat atau pilih Workspace dan Project terlebih dahulu."
                }
                val client = bridgeClient(url)
                val data = client.execute("creative.workflow.get", org.json.JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId))
                val artifacts = data.optJSONObject("artifacts")
                val concept = artifacts?.optJSONObject("concept")
                val script = artifacts?.optJSONObject("script")
                val scenePlan = artifacts?.optJSONObject("scene_plan")
                val summary = data.optJSONObject("stage_summary")
                val workspace = data.optJSONObject("workspace")
                val project = data.optJSONObject("project")
                val research = data.optJSONObject("research")
                val totals = research?.optJSONObject("totals")
                val content = data.optJSONObject("content")
                val workflow = data.optJSONObject("workflow")
                val nextStep = workflow?.optJSONObject("next_step")
                val stages = workflow?.optJSONArray("stages")
                val blockers = workflow?.optJSONArray("blockers")
                val jobs = data.optJSONObject("jobs")
                latestConceptId = concept?.optString("id").orEmpty()
                latestScriptId = script?.optString("id").orEmpty()
                latestScenePlanId = scenePlan?.optString("id").orEmpty()
                val lines = mutableListOf<String>()
                val brief = project?.optString("brief").orEmpty().replace("\n", " ").take(120)
                lines.add("Brief: " + brief.ifBlank { "belum ada" })
                val dna = workspace?.optJSONObject("dna")
                lines.add("DNA Workspace: " + if ((dna?.length() ?: 0) > 0) "terisi" else "belum ada")
                val contentType = content?.optString("content_type").orEmpty()
                val format = content?.optString("format").orEmpty()
                lines.add("Konten: " + listOf(contentType, format).filter { it.isNotBlank() }
                    .joinToString(" / ").ifBlank { "belum ditentukan" })
                val staleCount = totals?.optInt("stale") ?: 0
                lines.add("Riset: " + (totals?.optInt("items") ?: 0) + " klaim, " +
                    (totals?.optInt("reviewed") ?: 0) + " disetujui, " +
                    (totals?.optInt("pending_review") ?: 0) + " menunggu review" +
                    (if (staleCount > 0) ", $staleCount basi" else ""))
                lines.add("Concept: " + (concept?.optString("title")?.ifBlank { latestConceptId } ?: "belum ada") +
                    " [" + (concept?.optString("status") ?: "") + "]")
                lines.add("Script: " + (script?.optString("title")?.ifBlank { latestScriptId } ?: "belum ada") +
                    " [" + (script?.optString("status") ?: "") + "]")
                lines.add("Scene Plan: " + (scenePlan?.optString("title")?.ifBlank { latestScenePlanId } ?: "belum ada") +
                    " [" + (scenePlan?.optString("status") ?: "") + "]")
                if (stages != null) {
                    for (index in 0 until stages.length()) {
                        val stage = stages.optJSONObject(index) ?: continue
                        lines.add("• " + stage.optString("label") + ": " + stage.optString("status"))
                    }
                }
                nextStep?.let {
                    lines.add("Langkah berikutnya: " + it.optString("action") + " (" + it.optString("reason") + ")")
                }
                if (blockers != null && blockers.length() > 0) {
                    val items = mutableListOf<String>()
                    for (index in 0 until blockers.length()) items.add(blockers.optString(index))
                    lines.add("Penghambat: " + items.joinToString("; "))
                }
                jobs?.let {
                    val recent = it.optJSONArray("recent")
                    val latest = if (recent != null && recent.length() > 0) recent.optJSONObject(0) else null
                    lines.add("Job agent: " + it.optInt("total") + " total" +
                        (latest?.let { job -> ", terakhir " + job.optString("type") + " [" + job.optString("status") + "]" } ?: ""))
                }
                lines.add("Tahap: concept=" + (summary?.optBoolean("has_concept") == true) +
                    " treatment=" + (summary?.optBoolean("has_treatment") == true) +
                    " script=" + (summary?.optBoolean("has_script") == true) +
                    " scene_plan=" + (summary?.optBoolean("has_scene_plan") == true))
                var pendingResearchId = ""
                val researchItems = research?.optJSONArray("items")
                if (researchItems != null) {
                    for (index in 0 until researchItems.length()) {
                        val item = researchItems.optJSONObject(index) ?: continue
                        val hasEvidence = item.optInt("evidence_count") > 0
                        val accepted = item.optString("review_state") == "current" &&
                            item.optString("review_decision") == "accepted"
                        if (hasEvidence && !accepted) {
                            pendingResearchId = item.optString("id")
                            break
                        }
                    }
                }
                latestResearchForReviewId = pendingResearchId
                latestConceptJson = formatArtifactJson(concept?.opt("data"))
                latestScriptJson = formatArtifactJson(script?.opt("data"))
                latestScenePlanJson = formatArtifactJson(scenePlan?.opt("data"))
                latestConceptData = concept?.optJSONObject("data")?.let { JSONObject(it.toString()) }
                latestScriptData = script?.optJSONArray("data")?.let { JSONArray(it.toString()) }
                latestScenePlanData = scenePlan?.optJSONArray("data")?.let { JSONArray(it.toString()) }
                val dnaText = dna?.let { obj ->
                    when {
                        obj.length() == 0 -> ""
                        obj.opt("identity") is String -> obj.optString("identity")
                        else -> obj.toString()
                    }
                } ?: ""
                val briefText = project?.optString("brief").orEmpty()
                if (workflowNotice.isNotBlank()) lines.add("Catatan: " + workflowNotice)
                runOnUiThread {
                    creativeWorkflowStatus.text = lines.joinToString("\n")
                    approveConceptButton.isEnabled = latestConceptId.isNotBlank()
                    approveScriptButton.isEnabled = latestScriptId.isNotBlank()
                    approveScenePlanButton.isEnabled = latestScenePlanId.isNotBlank()
                    reviewResearchButton.isEnabled = latestResearchForReviewId.isNotBlank()
                    loadConceptEditorButton.isEnabled = latestConceptId.isNotBlank() && latestConceptJson.isNotBlank()
                    loadScriptEditorButton.isEnabled = latestScriptId.isNotBlank() && latestScriptJson.isNotBlank()
                    loadScenePlanEditorButton.isEnabled = latestScenePlanId.isNotBlank() && latestScenePlanJson.isNotBlank()
                    saveWorkflowArtifactButton.isEnabled = workflowEditArtifactId.isNotBlank()
                    workflowDnaInput.setText(dnaText)
                    workflowBriefInput.setText(briefText)
                    populateConceptForm(latestConceptData)
                    populateScriptForm(latestScriptData)
                    populateScenePlanForm(latestScenePlanData)
                }
                workflowLoadedKey = "$workspaceId:$projectId"
                appendLog("Creative workflow loaded: concept=$latestConceptId script=$latestScriptId scene_plan=$latestScenePlanId")
            } catch (e: Exception) {
                workflowLoadedKey = ""
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal memuat Creative Workflow: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL creative workflow: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { loadCreativeWorkflowButton.isEnabled = true }
            }
        }
    }

    private fun formatArtifactJson(value: Any?): String = when (value) {
        is JSONObject -> value.toString(2)
        is JSONArray -> value.toString(2)
        null -> ""
        else -> value.toString()
    }

    private fun loadWorkflowArtifactIntoEditor(kind: String) {
        val id = when (kind) {
            "concept" -> latestConceptId
            "script" -> latestScriptId
            else -> latestScenePlanId
        }
        val json = when (kind) {
            "concept" -> latestConceptJson
            "script" -> latestScriptJson
            else -> latestScenePlanJson
        }
        if (id.isBlank() || json.isBlank()) {
            creativeWorkflowStatus.text = "Belum ada draf $kind untuk diedit."
            return
        }
        workflowEditArtifactId = id
        workflowEditArtifactType = kind
        workflowArtifactInput.setText(json)
        saveWorkflowArtifactButton.isEnabled = true
        creativeWorkflowStatus.text = "Editor: $kind ($id). Ubah JSON lalu tekan Simpan perubahan draf."
    }

    private fun saveWorkflowArtifactEdit() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val artifactId = workflowEditArtifactId
        val artifactType = workflowEditArtifactType
        if (workspaceId.isBlank() || projectId.isBlank() || artifactId.isBlank() || artifactType.isBlank()) {
            creativeWorkflowStatus.text = "Muat draf Concept, Script, atau Scene Plan ke editor terlebih dahulu."
            return
        }
        val raw = workflowArtifactInput.text.toString().trim()
        val parsed: Any = try {
            if (raw.startsWith("[")) JSONArray(raw) else JSONObject(raw)
        } catch (e: Exception) {
            creativeWorkflowStatus.text = "JSON tidak valid: ${e.message ?: e.javaClass.simpleName}"
            return
        }
        val typeOk = when (artifactType) {
            "script", "scene_plan" -> parsed is JSONArray
            "concept" -> parsed is JSONObject
            else -> false
        }
        if (!typeOk) {
            creativeWorkflowStatus.text = "Draf $artifactType harus berupa " +
                (if (artifactType == "concept") "objek JSON." else "daftar JSON.")
            return
        }
        saveWorkflowArtifactButton.isEnabled = false
        worker.execute {
            try {
                bridgeClient(url).execute("artifact.update", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", artifactId)
                    .put("data", parsed))
                appendLog("PASS workflow artifact updated: $artifactType $artifactId")
                workflowNotice = "Draf $artifactType tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menyimpan draf $artifactType: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL workflow artifact update: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveWorkflowArtifactButton.isEnabled = workflowEditArtifactId.isNotBlank() }
            }
        }
    }

    private fun jsonText(obj: JSONObject?, key: String): String =
        if (obj == null || !obj.has(key) || obj.isNull(key)) "" else obj.opt(key)?.toString().orEmpty()

    private fun populateConceptForm(data: JSONObject?) {
        conceptAngleField.setText(jsonText(data, "angle"))
        conceptHookField.setText(jsonText(data, "hook"))
        conceptAudienceField.setText(jsonText(data, "audience"))
        conceptPromiseField.setText(jsonText(data, "promise"))
        conceptFormatField.setText(jsonText(data, "format"))
        conceptDurationField.setText(jsonText(data, "duration_seconds"))
        conceptDifferentiatorField.setText(jsonText(data, "differentiator"))
        conceptStructureField.setText(jsonText(data, "structure"))
    }

    private fun addScriptSectionRow(existing: JSONObject?) {
        val labelInput = textField("Label bagian", jsonText(existing, "label"))
        val bodyInput = textField("Teks Script", jsonText(existing, "text"))
        val notesInput = textField("Catatan bagian", jsonText(existing, "notes"))
        val remove = Button(this).apply { text = "Hapus bagian" }
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 8, 0, 8)
            addView(labelInput)
            addView(bodyInput)
            addView(notesInput)
            addView(remove)
        }
        val row = ScriptFormRow(container, labelInput, bodyInput, notesInput)
        remove.setOnClickListener {
            scriptRows.remove(row)
            scriptSectionsContainer.removeView(container)
        }
        scriptRows.add(row)
        scriptSectionsContainer.addView(container)
    }

    private fun populateScriptForm(data: JSONArray?) {
        scriptRows.clear()
        scriptSectionsContainer.removeAllViews()
        if (data != null) {
            for (index in 0 until data.length()) {
                val item = data.optJSONObject(index) ?: continue
                addScriptSectionRow(item)
            }
        }
        if (scriptRows.isEmpty()) addScriptSectionRow(null)
    }

    private fun addSceneRow(existing: JSONObject?) {
        val base = existing?.let { JSONObject(it.toString()) } ?: JSONObject()
        val title = textField("Scene: judul", jsonText(existing, "title"))
        val duration = textField(
            "Scene: durasi detik",
            if (existing != null && existing.has("duration_seconds") && !existing.isNull("duration_seconds"))
                existing.opt("duration_seconds")?.toString().orEmpty() else ""
        )
        val narration = textField("Scene: narasi", jsonText(existing, "narration"))
        val visualDirection = textField("Scene: arahan visual", jsonText(existing, "visual_direction"))
        val onScreenText = textField("Scene: teks layar", jsonText(existing, "on_screen_text"))
        val audioDirection = textField("Scene: arahan audio", jsonText(existing, "audio_direction"))
        val editingDirection = textField("Scene: arahan editing", jsonText(existing, "editing_direction"))
        val transition = textField("Scene: transisi", jsonText(existing, "transition"))
        val productionNotes = textField("Scene: catatan produksi", jsonText(existing, "production_notes"))
        val remove = Button(this).apply { text = "Hapus scene" }
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 8, 0, 8)
            addView(title)
            addView(duration)
            addView(narration)
            addView(visualDirection)
            addView(onScreenText)
            addView(audioDirection)
            addView(editingDirection)
            addView(transition)
            addView(productionNotes)
            addView(remove)
        }
        val row = SceneFormRow(
            container, base, title, duration, narration, visualDirection,
            onScreenText, audioDirection, editingDirection, transition, productionNotes
        )
        remove.setOnClickListener {
            sceneRows.remove(row)
            sceneRowsContainer.removeView(container)
        }
        sceneRows.add(row)
        sceneRowsContainer.addView(container)
    }

    private fun populateScenePlanForm(data: JSONArray?) {
        sceneRows.clear()
        sceneRowsContainer.removeAllViews()
        if (data != null) {
            for (index in 0 until data.length()) {
                val item = data.optJSONObject(index) ?: continue
                addSceneRow(item)
            }
        }
        if (sceneRows.isEmpty()) addSceneRow(null)
    }

    private fun saveConceptForm() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            workflowFormStatus.text = "Buat atau pilih Workspace dan Project terlebih dahulu."
            return
        }
        val angle = conceptAngleField.text.toString().trim()
        if (angle.isEmpty()) {
            workflowFormStatus.text = "Isi Concept angle terlebih dahulu."
            return
        }
        val durationRaw = conceptDurationField.text.toString().trim()
        val duration = if (durationRaw.isEmpty()) null else durationRaw.toIntOrNull()
        if (durationRaw.isNotEmpty() && (duration == null || duration !in 1..86400)) {
            workflowFormStatus.text = "Durasi Concept harus bilangan bulat 1–86400 detik."
            return
        }
        val data = JSONObject()
            .put("angle", angle)
            .put("hook", conceptHookField.text.toString().trim())
            .put("audience", conceptAudienceField.text.toString().trim())
            .put("promise", conceptPromiseField.text.toString().trim())
            .put("format", conceptFormatField.text.toString().trim())
            .put("differentiator", conceptDifferentiatorField.text.toString().trim())
            .put("structure", conceptStructureField.text.toString().trim())
        if (duration != null) data.put("duration_seconds", duration)
        latestConceptData?.optJSONObject("custom_fields")?.let {
            data.put("custom_fields", JSONObject(it.toString()))
        }
        val existingId = latestConceptId
        saveConceptFormButton.isEnabled = false
        worker.execute {
            try {
                val payload = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("data", data)
                if (existingId.isNotBlank()) {
                    payload.put("id", existingId)
                    bridgeClient(url).execute("artifact.update", payload)
                } else {
                    payload.put("artifact_type", "concept")
                    payload.put("title", projectTitleInput.text.toString().trim().ifBlank { "Concept" })
                    bridgeClient(url).execute("artifact.create", payload)
                }
                appendLog("PASS concept form saved")
                workflowNotice = "Draf concept tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    workflowFormStatus.text = "Gagal menyimpan Concept: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL concept form save: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveConceptFormButton.isEnabled = true }
            }
        }
    }

    private fun saveScriptForm() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            workflowFormStatus.text = "Buat atau pilih Workspace dan Project terlebih dahulu."
            return
        }
        val items = JSONArray()
        var number = 0
        for (row in scriptRows) {
            val rawLabel = row.label.text.toString().trim()
            val rawText = row.text.text.toString().trim()
            val rawNotes = row.notes.text.toString().trim()
            if (rawLabel.isEmpty() && rawText.isEmpty() && rawNotes.isEmpty()) continue
            number += 1
            if (rawText.isEmpty()) {
                workflowFormStatus.text = "Teks bagian Script ke-$number wajib diisi."
                return
            }
            items.put(JSONObject()
                .put("label", rawLabel.ifEmpty { "Bagian $number" })
                .put("text", rawText)
                .put("notes", rawNotes))
        }
        if (items.length() == 0) {
            workflowFormStatus.text = "Tambahkan minimal satu bagian Script."
            return
        }
        val existingId = latestScriptId
        saveScriptFormButton.isEnabled = false
        worker.execute {
            try {
                val payload = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("data", items)
                if (existingId.isNotBlank()) {
                    payload.put("id", existingId)
                    bridgeClient(url).execute("artifact.update", payload)
                } else {
                    payload.put("artifact_type", "script")
                    payload.put("title", "Script")
                    if (latestConceptId.isNotBlank()) payload.put("concept_id", latestConceptId)
                    bridgeClient(url).execute("artifact.create", payload)
                }
                appendLog("PASS script form saved")
                workflowNotice = "Draf script tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    workflowFormStatus.text = "Gagal menyimpan Script: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL script form save: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveScriptFormButton.isEnabled = true }
            }
        }
    }

    private fun saveScenePlanForm() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            workflowFormStatus.text = "Buat atau pilih Workspace dan Project terlebih dahulu."
            return
        }
        val existingId = latestScenePlanId
        if (existingId.isBlank() && latestScriptId.isBlank()) {
            workflowFormStatus.text = "Simpan Script terlebih dahulu sebelum Scene Plan."
            return
        }
        val items = JSONArray()
        var number = 0
        for (row in sceneRows) {
            val rawTitle = row.title.text.toString().trim()
            val rawDuration = row.duration.text.toString().trim()
            val narration = row.narration.text.toString().trim()
            val visualDirection = row.visualDirection.text.toString().trim()
            val onScreenText = row.onScreenText.text.toString().trim()
            val audioDirection = row.audioDirection.text.toString().trim()
            val editingDirection = row.editingDirection.text.toString().trim()
            val transition = row.transition.text.toString().trim()
            val productionNotes = row.productionNotes.text.toString().trim()
            val allBlank = rawTitle.isEmpty() && rawDuration.isEmpty() && narration.isEmpty() &&
                visualDirection.isEmpty() && onScreenText.isEmpty() && audioDirection.isEmpty() &&
                editingDirection.isEmpty() && transition.isEmpty() && productionNotes.isEmpty()
            if (allBlank) continue
            number += 1
            val duration = if (rawDuration.isEmpty()) 1 else rawDuration.toIntOrNull()
            if (duration == null || duration !in 1..86400) {
                workflowFormStatus.text = "Durasi Scene ke-$number harus bilangan bulat 1–86400 detik."
                return
            }
            val scene = JSONObject(row.base.toString())
            scene.put("title", rawTitle.ifEmpty { "Scene $number" })
            scene.put("duration_seconds", duration)
            scene.put("narration", narration)
            scene.put("visual_direction", visualDirection)
            scene.put("on_screen_text", onScreenText)
            scene.put("audio_direction", audioDirection)
            scene.put("editing_direction", editingDirection)
            scene.put("transition", transition)
            scene.put("production_notes", productionNotes)
            items.put(scene)
        }
        if (items.length() == 0) {
            workflowFormStatus.text = "Tambahkan minimal satu scene."
            return
        }
        saveScenePlanFormButton.isEnabled = false
        worker.execute {
            try {
                val payload = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("data", items)
                if (existingId.isNotBlank()) {
                    payload.put("id", existingId)
                    bridgeClient(url).execute("artifact.update", payload)
                } else {
                    payload.put("artifact_type", "scene_plan")
                    payload.put("title", "Scene Plan")
                    payload.put("script_id", latestScriptId)
                    bridgeClient(url).execute("artifact.create", payload)
                }
                appendLog("PASS scene_plan form saved")
                workflowNotice = "Draf scene_plan tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    workflowFormStatus.text = "Gagal menyimpan Scene Plan: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL scene_plan form save: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveScenePlanFormButton.isEnabled = true }
            }
        }
    }

    private fun approveArtifact(artifactId: String, status: String) {
        if (artifactId.isBlank()) return
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        worker.execute {
            try {
                val client = bridgeClient(url)
                client.execute("artifact.transition", org.json.JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", artifactId)
                    .put("status", status))
                runOnUiThread {
                    creativeWorkflowStatus.text = "Artifact $artifactId -> $status"
                }
                appendLog("PASS artifact transition: $artifactId -> $status")
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menyetujui: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL artifact transition: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun fetchAgentList(gatewayUrl: String, gatewayKey: String): JSONArray {
        val agents = gatewayRequest("GET", "$gatewayUrl/api/agents", gatewayKey, null)
        return agents.optJSONArray("agents") ?: agents.optJSONArray("data")
            ?: agents.optJSONArray("items") ?: JSONArray()
    }

    private fun startGatewayForAi(gatewayUrl: String, gatewayKey: String) {
        try {
            if (!Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(gatewayUrl)) return
            val port = Uri.parse(gatewayUrl).port
            if (port !in 1024..65535) return
            val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
            prefs.edit().putString("gateway_url", gatewayUrl).putInt("gateway_port", port)
                .putString("gateway_api_key", gatewayKey).apply()
            val intent = Intent(this, CybaraGatewayService::class.java).setAction(CybaraGatewayService.ACTION_START)
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) startForegroundService(intent)
            else startService(intent)
        } catch (e: Exception) {
            appendLog("WARN start gateway for AI: ${e.javaClass.simpleName}: ${e.message}")
        }
    }

    private fun askAgent(gatewayUrl: String, gatewayKey: String, agentName: String, message: String): String {
        var list: JSONArray? = null
        var lastError: Exception? = null
        try {
            list = fetchAgentList(gatewayUrl, gatewayKey)
        } catch (e: Exception) {
            lastError = e
        }
        if (list == null) {
            // The gateway is not answering yet. Start it and retry so AI actions
            // from Studio do not fail only because the service was stopped.
            appendLog("INFO gateway not ready; starting Cybara and retrying")
            startGatewayForAi(gatewayUrl, gatewayKey)
            val deadline = System.currentTimeMillis() + 45_000
            while (System.currentTimeMillis() < deadline && list == null) {
                try {
                    list = fetchAgentList(gatewayUrl, gatewayKey)
                } catch (e: Exception) {
                    lastError = e
                    Thread.sleep(700)
                }
            }
        }
        val agents = list ?: throw IllegalStateException(
            "AI lokal belum siap: " + (lastError?.message ?: lastError?.javaClass?.simpleName ?: "gateway tidak merespons")
        )
        var agentId = ""
        val availableNames = mutableListOf<String>()
        for (index in 0 until agents.length()) {
            val item = agents.optJSONObject(index) ?: continue
            val id = item.optString("id")
            if (id.isBlank()) continue
            val name = item.optString("name")
            if (name.isNotBlank()) availableNames.add(name)
            if (agentName.isBlank() || name == agentName) { agentId = id; break }
        }
        if (agentId.isBlank() && agentName.isNotBlank()) {
            val names = availableNames.distinct().joinToString(", ")
            throw IllegalStateException(
                "Agent '$agentName' belum terdaftar" +
                    (if (names.isNotBlank()) " (tersedia: $names)" else "") +
                    ". Buka Pengaturan AI & integrasi, lalu simpan provider ke Cybara."
            )
        }
        if (agentId.isBlank()) throw IllegalStateException("Belum ada agent Cybara yang terdaftar.")
        val payload = JSONObject().put("agentId", agentId).put("message", message)
        if (lastChatSessionId.isNotBlank()) payload.put("sessionId", lastChatSessionId)
        val response = gatewayRequest("POST", "$gatewayUrl/api/chat", gatewayKey, payload)
        val session = response.optString("sessionId")
        if (session.isNotBlank()) lastChatSessionId = session
        val parts = mutableListOf<String>()
        collectAgentText(response, parts)
        return parts.distinct().joinToString("\n").ifBlank { response.toString().take(4_000) }
    }

    private fun parseAgentJson(reply: String): Any {
        val trimmed = reply.trim()
        val cleaned = if (trimmed.startsWith("```")) {
            trimmed.removePrefix("```json").removePrefix("```").substringBeforeLast("```").trim()
        } else trimmed
        try {
            if (cleaned.startsWith("[")) return JSONArray(cleaned)
            if (cleaned.startsWith("{")) return JSONObject(cleaned)
        } catch (_: Exception) {
            // Fall through to a bounded slice around the first JSON value.
        }
        val candidates = listOf(cleaned.indexOf('{') to '{', cleaned.indexOf('[') to '[')
            .filter { it.first >= 0 }.sortedBy { it.first }
        for ((start, kind) in candidates) {
            val end = cleaned.lastIndexOf(if (kind == '{') '}' else ']')
            if (end <= start) continue
            val slice = cleaned.substring(start, end + 1)
            try {
                return if (kind == '{') JSONObject(slice) else JSONArray(slice)
            } catch (_: Exception) {
                continue
            }
        }
        throw IllegalStateException("Respons agent tidak berisi JSON yang valid")
    }

    private fun runNextWorkflowStep() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            creativeWorkflowStatus.text = "Buat atau pilih Workspace dan Project terlebih dahulu."
            return
        }
        runWorkflowStepButton.isEnabled = false
        creativeWorkflowStatus.text = "Menyiapkan langkah berikutnya…"
        workflowNotice = ""
        worker.execute {
            try {
                val client = bridgeClient(url)
                val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
                val gatewayUrl = providerPrefs.getString("gateway_url", "http://127.0.0.1:4269").orEmpty().trim().trimEnd('/')
                val gatewayKey = providerPrefs.getString("gateway_api_key", "").orEmpty().trim()
                var stopMessage = ""
                val savedIds = mutableListOf<String>()
                for (round in 0 until 4) {
                    val prepared = client.execute("creative.workflow.prepare_step", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("project_id", projectId))
                    val stage = prepared.optString("stage")
                    if (prepared.optBoolean("requires_user", false) || prepared.optString("prompt").isBlank()) {
                        stopMessage = "Langkah berikutnya butuh Anda: " +
                            prepared.optString("action").ifBlank { stage } +
                            " (" + prepared.optString("reason") + ")"
                        appendLog("Workflow step needs user: $stage")
                        break
                    }
                    check(Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(gatewayUrl) && gatewayKey.isNotBlank()) {
                        "Mulai AI agent dan simpan provider terlebih dahulu."
                    }
                    val reply = askAgent(gatewayUrl, gatewayKey, chatAgentNameInput.text.toString().trim(), prepared.optString("prompt"))
                    val expected = prepared.optString("expected")
                    val savedId: String
                    when (expected) {
                        "treatment" -> {
                            val treatment = parseAgentJson(reply) as? JSONObject
                                ?: throw IllegalStateException("Respons agent bukan objek treatment JSON")
                            client.execute("creative.treatment.validate", JSONObject()
                                .put("workspace_id", workspaceId)
                                .put("project_id", projectId)
                                .put("treatment", treatment))
                            val saved = client.execute("creative.treatment.save", JSONObject()
                                .put("workspace_id", workspaceId)
                                .put("project_id", projectId)
                                .put("treatment", treatment))
                            savedId = saved.optString("id")
                            appendLog("PASS workflow step saved Concept: $savedId")
                        }
                        "script", "scene_plan" -> {
                            val items = parseAgentJson(reply) as? JSONArray
                                ?: throw IllegalStateException("Respons agent bukan daftar JSON")
                            val payload = JSONObject()
                                .put("workspace_id", workspaceId)
                                .put("project_id", projectId)
                                .put("artifact_type", expected)
                                .put("title", if (expected == "script") "Script workflow" else "Scene Plan workflow")
                                .put("data", items)
                            if (expected == "scene_plan") {
                                payload.put("script_id", prepared.optString("script_id"))
                                if (prepared.has("script_version")) payload.put("script_version", prepared.optInt("script_version"))
                            } else {
                                payload.put("concept_id", prepared.optString("concept_id"))
                            }
                            val saved = client.execute("artifact.create", payload)
                            savedId = saved.optString("id")
                            appendLog("PASS workflow step saved $expected: $savedId")
                        }
                        else -> throw IllegalStateException("Jenis langkah workflow tidak didukung: $expected")
                    }
                    savedIds.add("$stage: $savedId")
                }
                workflowNotice = if (stopMessage.isNotBlank()) stopMessage
                    else "Langkah workflow selesai: " + savedIds.joinToString(", ")
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menjalankan langkah workflow: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL workflow step: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { runWorkflowStepButton.isEnabled = true }
            }
        }
    }

    private fun generateWorkflowDnaWithAgent() {
        val bridgeUrl = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            workflowDnaAiStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val gatewayUrl = providerPrefs.getString("gateway_url", "http://127.0.0.1:4269").orEmpty().trim().trimEnd('/')
        val gatewayKey = providerPrefs.getString("gateway_api_key", "").orEmpty().trim()
        if (!Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(gatewayUrl) || gatewayKey.isBlank()) {
            workflowDnaAiStatus.text = "AI belum siap. Buka Pengaturan AI & integrasi, aktifkan gateway, lalu simpan provider."
            return
        }
        generateWorkflowDnaButton.isEnabled = false
        workflowDnaAiStatus.text = "AI sedang menyusun draf DNA dari konteks Workspace dan Project…"
        worker.execute {
            try {
                val client = bridgeClient(bridgeUrl)
                val workspace = client.execute("workspace.get", JSONObject().put("workspace_id", workspaceId))
                val project = client.execute("project.get", JSONObject()
                    .put("workspace_id", workspaceId).put("project_id", projectId))
                val existingDna = workspace.optJSONObject("dna") ?: JSONObject()
                val prompt = """
CSNEXT_WORKSPACE_DNA_JSON_V1

Susun atau perbaiki draf Creative DNA untuk Workspace CS-next berikut.
Kembalikan HANYA satu objek JSON valid, tanpa markdown fence, tanpa pembuka/penutup.

Konteks Workspace:
Nama: __WORKSPACE_NAME__
Deskripsi: __WORKSPACE_DESCRIPTION__

Konteks Project (hanya petunjuk, jangan jadikan DNA khusus satu project):
Judul: __PROJECT_TITLE__
Brief: __PROJECT_BRIEF__

DNA yang sudah ada:
__EXISTING_DNA__

Tujuan:
- Rumuskan identitas kreatif yang dapat dipakai ulang lintas Project.
- Bila didukung konteks, isi identity, audience, voice, direction, visual_language, content_standards, dan preferences.
- Pertahankan field khusus yang sudah ada; jangan hapus atau mengubah makna field yang tidak terkait.
- Jangan mengarang fakta, demografi, preferensi, sumber, atau aturan yang tidak diberikan.
- Bedakan fakta yang diketahui, asumsi sementara, dan hal yang perlu ditanyakan.
- Jangan mengunci Workspace ke satu genre, topik, format, durasi, platform, atau gaya produksi.
- DNA adalah pedoman kreatif default, bukan larangan global; instruksi eksplisit pengguna dan kebutuhan Project tetap dapat mengubah pendekatan.
- Jika konteks belum cukup, isi open_questions dengan pertanyaan singkat dan tetap hasilkan draf berguna.
""".trimIndent()
                    .replace("__WORKSPACE_NAME__", workspace.optString("name"))
                    .replace("__WORKSPACE_DESCRIPTION__", workspace.optString("description"))
                    .replace("__PROJECT_TITLE__", project.optString("title"))
                    .replace("__PROJECT_BRIEF__", project.optString("brief"))
                    .replace("__EXISTING_DNA__", existingDna.toString(2))
                val previousSession = lastChatSessionId
                val reply = try {
                    lastChatSessionId = ""
                    askAgent(gatewayUrl, gatewayKey, chatAgentNameInput.text.toString().trim(), prompt)
                } finally {
                    lastChatSessionId = previousSession
                }
                val parsed = parseAgentJson(reply) as? JSONObject
                    ?: throw IllegalStateException("Respons AI bukan objek JSON DNA.")
                if (parsed.has("needs_clarification")) {
                    val question = parsed.optString("needs_clarification").trim()
                    if (question.isNotBlank()) throw IllegalStateException("AI perlu klarifikasi: $question")
                }
                val generated = parsed.optJSONObject("dna") ?: parsed.optJSONObject("workspace_dna") ?: parsed
                check(generated.length() > 0) { "AI mengembalikan DNA kosong." }
                val merged = JSONObject(existingDna.toString())
                val keys = generated.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    if (!generated.isNull(key)) merged.put(key, generated.get(key))
                }
                runOnUiThread {
                    workflowDnaInput.setText(merged.toString(2))
                    workflowDnaAiStatus.text = "Draf DNA dari AI siap ditinjau. Belum disimpan; periksa isinya lalu tekan Simpan DNA Workspace."
                }
                appendLog("PASS AI prepared Workspace DNA draft; existing top-level fields preserved")
            } catch (e: Exception) {
                val reason = e.message ?: e.javaClass.simpleName
                runOnUiThread {
                    workflowDnaAiStatus.text = if (reason.startsWith("AI perlu klarifikasi")) {
                        reason
                    } else {
                        "Gagal menyusun DNA: $reason. Draf lama tidak diubah."
                    }
                }
                appendLog("FAIL AI Workspace DNA draft: " + e.javaClass.simpleName + ": " + reason)
            } finally {
                runOnUiThread { generateWorkflowDnaButton.isEnabled = true }
            }
        }
    }

    private fun saveWorkflowDna() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        if (workspaceId.isBlank()) {
            creativeWorkflowStatus.text = "Buat atau pilih Workspace terlebih dahulu."
            return
        }
        val raw = workflowDnaInput.text.toString().trim()
        if (raw.isEmpty()) {
            creativeWorkflowStatus.text = "Isi DNA Workspace terlebih dahulu."
            return
        }
        saveWorkflowDnaButton.isEnabled = false
        worker.execute {
            try {
                val dna = if (raw.startsWith("{")) JSONObject(raw) else JSONObject().put("identity", raw)
                bridgeClient(url).execute("workspace.update_dna", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("dna", dna))
                appendLog("PASS workflow DNA saved")
                workflowNotice = "DNA Workspace tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menyimpan DNA Workspace: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL workflow DNA: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveWorkflowDnaButton.isEnabled = true }
            }
        }
    }

    private fun saveWorkflowBrief() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            creativeWorkflowStatus.text = "Buat atau pilih Workspace dan Project terlebih dahulu."
            return
        }
        val brief = workflowBriefInput.text.toString().trim()
        if (brief.isEmpty()) {
            creativeWorkflowStatus.text = "Tulis brief Project terlebih dahulu."
            return
        }
        saveWorkflowBriefButton.isEnabled = false
        worker.execute {
            try {
                bridgeClient(url).execute("project.update", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("brief", brief))
                appendLog("PASS workflow brief saved")
                workflowNotice = "Brief Project tersimpan."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menyimpan brief Project: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL workflow brief: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveWorkflowBriefButton.isEnabled = true }
            }
        }
    }

    private fun approveLatestResearchReview() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val researchId = latestResearchForReviewId
        if (workspaceId.isBlank() || projectId.isBlank() || researchId.isBlank()) {
            creativeWorkflowStatus.text = "Belum ada klaim riset dengan bukti yang menunggu review."
            return
        }
        reviewResearchButton.isEnabled = false
        worker.execute {
            try {
                bridgeClient(url).execute("research.evidence.review", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", researchId)
                    .put("reviewer", "Studio user")
                    .put("decision", "accepted")
                    .put("notes", "Disetujui dari layar workflow Studio."))
                appendLog("PASS workflow research review accepted: $researchId")
                workflowNotice = "Review riset diterima."
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    creativeWorkflowStatus.text = "Gagal menyetujui review riset: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL workflow research review: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { reviewResearchButton.isEnabled = latestResearchForReviewId.isNotBlank() }
            }
        }
    }

    private fun createStarterWorkflow() {
        val url = bridgeUrlInput.text.toString().trim()
        val workspaceName = workspaceNameInput.text.toString().trim()
        val projectTitle = projectTitleInput.text.toString().trim()
        val brief = briefInput.text.toString().trim()
        val referenceTitle = referenceTitleInput.text.toString().trim()
        val referenceUrl = referenceUrlInput.text.toString().trim()
        val claim = researchClaimInput.text.toString().trim()
        val evidenceExcerpt = evidenceExcerptInput.text.toString().trim()
        val angle = conceptAngleInput.text.toString().trim()
        val draftScript = draftScriptInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val resumeProject = studioPrefs.getBoolean("workflow_in_progress", false)
        if (workspaceName.isEmpty() || projectTitle.isEmpty() || brief.isEmpty()) {
            workflowStatus.text = "Lengkapi nama studio, nama proyek, dan ide proyek. AI agent dapat mengisi sumber, klaim, dan Concept awal."
            appendLog("FAIL: studio, project title, and project brief are required.")
            createStarterButton.isEnabled = true
            return
        }
        worker.execute {
            try {
                val client = bridgeClient(url)
                val workspaceId: String
                val projectId: String
                if (resumeProject) {
                    workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
                    check(workspaceId.isNotBlank()) { "Saved Workspace is missing; start a new draft" }
                    client.execute("workspace.get", JSONObject().put("workspace_id", workspaceId))
                    val existingProjectId = studioPrefs.getString("project_id", "").orEmpty()
                    projectId = existingProjectId.ifBlank {
                        val project = client.execute("project.create", JSONObject()
                            .put("workspace_id", workspaceId)
                            .put("title", projectTitle)
                            .put("brief", brief))
                        project.optString("id").also {
                            check(it.isNotBlank()) { "Bridge did not return a project ID" }
                            saveWorkflowValue("project_id", it)
                        }
                    }
                    if (existingProjectId.isNotBlank()) {
                        client.execute("project.update", JSONObject()
                            .put("workspace_id", workspaceId)
                            .put("project_id", projectId)
                            .put("title", projectTitle)
                            .put("brief", brief))
                    }
                } else {
                    val workspace = client.execute("workspace.create", JSONObject()
                        .put("name", workspaceName)
                        .put("description", "")
                        .put("dna", JSONObject()))
                    workspaceId = workspace.optString("id")
                    check(workspaceId.isNotBlank()) { "Bridge did not return a workspace ID" }
                    beginWorkflow(workspaceId)
                    val project = client.execute("project.create", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("title", projectTitle)
                        .put("brief", brief))
                    projectId = project.optString("id")
                    check(projectId.isNotBlank()) { "Bridge did not return a project ID" }
                    saveWorkflowValue("project_id", projectId)
                }
                var refTitle = referenceTitle
                var refUrl = referenceUrl
                var claimText = claim
                var angleText = angle
                var scriptText = draftScript
                var offlineFallback = false
                var offlineNotice = ""
                if (refTitle.isEmpty() || refUrl.isEmpty() || claimText.isEmpty()
                    || angleText.isEmpty() || scriptText.isEmpty()
                ) {
                    val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
                    val gatewayUrl = providerPrefs.getString("gateway_url", "http://127.0.0.1:4269").orEmpty().trim().trimEnd('/')
                    val gatewayKey = providerPrefs.getString("gateway_api_key", "").orEmpty().trim()
                    val agentReady = Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(gatewayUrl) &&
                        gatewayKey.isNotBlank()
                    val supplied = JSONObject()
                        .put("reference_title", refTitle).put("reference_url", refUrl)
                        .put("claim", claimText).put("angle", angleText).put("script", scriptText)
                    if (agentReady) {
                        val prepared = client.execute("creative.workflow.prepare_starter", JSONObject()
                            .put("workspace_id", workspaceId)
                            .put("project_id", projectId)
                            .put("supplied", supplied))
                        check(prepared.optString("prompt").isNotBlank()) { "Langkah starter tidak membutuhkan agent." }
                        val reply = askAgent(gatewayUrl, gatewayKey, chatAgentNameInput.text.toString().trim(), prepared.optString("prompt"))
                        val filled = parseAgentJson(reply) as? JSONObject
                            ?: throw IllegalStateException("Respons agent bukan objek JSON")
                        val filledRef = filled.optJSONObject("reference") ?: JSONObject()
                        if (refTitle.isBlank()) refTitle = filledRef.optString("title").ifBlank { filled.optString("reference_title") }
                        if (refUrl.isBlank()) refUrl = filledRef.optString("source_url").ifBlank { filled.optString("reference_url") }
                        if (claimText.isBlank()) claimText = filled.optString("claim")
                        if (angleText.isBlank()) angleText = filled.optString("angle")
                        if (scriptText.isBlank()) {
                            scriptText = when (val scriptValue = filled.opt("script")) {
                                is String -> scriptValue
                                is JSONArray -> (0 until scriptValue.length()).joinToString("\n\n") { index ->
                                    scriptValue.optJSONObject(index)?.optString("text") ?: scriptValue.optString(index)
                                }
                                else -> ""
                            }
                        }
                        appendLog("INFO starter fields prepared by agent")
                    } else {
                        val fallback = client.execute("creative.workflow.starter_fallback", JSONObject()
                            .put("workspace_id", workspaceId)
                            .put("project_id", projectId)
                            .put("supplied", supplied))
                        if (refTitle.isBlank()) refTitle = fallback.optString("reference_title")
                        if (refUrl.isBlank()) refUrl = fallback.optString("reference_url")
                        if (claimText.isBlank()) claimText = fallback.optString("claim")
                        if (angleText.isBlank()) angleText = fallback.optString("angle")
                        if (scriptText.isBlank()) scriptText = fallback.optString("script")
                        offlineFallback = fallback.optBoolean("offline", false)
                        offlineNotice = fallback.optString("notice")
                        appendLog("INFO starter offline fallback used")
                    }
                }
                if (refTitle.isBlank()) refTitle = projectTitle
                check(claimText.isNotBlank()) { "Klaim riset belum ada; isi kolom klaim atau mulai agent." }
                if (!offlineFallback) {
                    check(refUrl.isNotBlank()) { "URL sumber belum ada; isi Tautan sumber publik atau mulai agent." }
                }
                if (angleText.isBlank()) angleText = brief.take(300)
                if (scriptText.isBlank()) scriptText = brief
                val referenceInput = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("title", refTitle)
                    .put("source_url", refUrl)
                if (offlineFallback) {
                    referenceInput.put("source_type", "other")
                    referenceInput.put("notes", "Catatan brief offline; belum ada sumber eksternal.")
                }
                val existingReferenceId = studioPrefs.getString("reference_id", "").orEmpty()
                val reference = if (existingReferenceId.isNotBlank()) {
                    referenceInput.put("id", existingReferenceId)
                    client.execute("reference.update", referenceInput)
                } else {
                    client.execute("reference.create", referenceInput)
                }
                val referenceId = reference.optString("id")
                check(referenceId.isNotBlank()) { "Bridge did not return a reference ID" }
                saveWorkflowValue("reference_id", referenceId)
                val researchInput = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("claim", claimText)
                    .put("reference_ids", JSONArray().put(referenceId))
                    .put("verdict", "unverified")
                val existingResearchId = studioPrefs.getString("research_id", "").orEmpty()
                val research = if (existingResearchId.isNotBlank()) {
                    researchInput.put("id", existingResearchId)
                    client.execute("research.update", researchInput)
                } else {
                    client.execute("research.create", researchInput)
                }
                val researchId = research.optString("id", existingResearchId)
                check(researchId.isNotBlank()) { "Bridge did not return a research ID" }
                saveWorkflowValue("research_id", researchId)
                var mediaPrepared = false
                var mediaFailure = ""
                try {
                    val mediaCapture = client.execute("reference.capture_media", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("project_id", projectId)
                        .put("id", referenceId))
                    val inspection = mediaCapture.optJSONObject("inspection")
                    mediaPrepared = inspection?.optString("state") == "prepared_for_multimodal_agent"
                    if (mediaPrepared) {
                        val detectedType = inspection?.optString("source_asset_type").orEmpty()
                        if (detectedType in setOf("image", "video", "audio")) {
                            client.execute("reference.update", JSONObject()
                                .put("workspace_id", workspaceId)
                                .put("project_id", projectId)
                                .put("id", referenceId)
                                .put("source_type", detectedType))
                        }
                        appendLog("PASS direct media acquired and decoded; semantic multimodal inspection still pending.")
                    }
                } catch (mediaError: Exception) {
                    mediaFailure = mediaError.message ?: mediaError.javaClass.simpleName
                    appendLog("INFO direct media path unavailable; trying bounded text capture: $mediaFailure")
                }
                if (!mediaPrepared && refUrl.isNotBlank()) {
                    var capture: JSONObject? = null
                    try {
                        val response = client.execute("research.capture_source", JSONObject()
                            .put("workspace_id", workspaceId)
                            .put("project_id", projectId)
                            .put("id", researchId)
                            .put("reference_id", referenceId))
                        if (response.optString("capture_state") == "captured") {
                            capture = response
                        } else if (!offlineFallback) {
                            throw IllegalStateException("Text capture did not complete; media path: $mediaFailure")
                        } else {
                            appendLog("INFO offline starter continues without captured source text")
                        }
                    } catch (e: Exception) {
                        if (!offlineFallback) throw e
                        appendLog("INFO offline starter capture skipped: ${e.message ?: e.javaClass.simpleName}")
                    }
                    if (capture != null) {
                        var excerptQuote = evidenceExcerpt
                        if (excerptQuote.isBlank()) {
                            val captures = capture.optJSONArray("captures")
                            val capturedText = captures?.optJSONObject(0)?.optString("text").orEmpty()
                            if (capturedText.isNotBlank()) excerptQuote = capturedText.trim().take(300)
                        }
                        if (excerptQuote.isNotBlank()) {
                            client.execute("research.evidence.add", JSONObject()
                                .put("workspace_id", workspaceId)
                                .put("project_id", projectId)
                                .put("id", researchId)
                                .put("reference_id", referenceId)
                                .put("quote", excerptQuote)
                                .put("relation", "context"))
                        }
                    }
                } else if (!mediaPrepared) {
                    appendLog("INFO offline starter: no source URL; claim is saved without evidence")
                }
                client.execute("planning.save", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("concept", JSONObject().put("angle", angleText))
                    .put("script", JSONArray().put(JSONObject()
                        .put("label", "Draft")
                        .put("text", scriptText)))
                    .put("scenes", JSONArray()))
                client.execute("artifact.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("artifact_type", "concept")
                    .put("title", projectTitle)
                    .put("data", JSONObject().put("angle", angleText).put("brief", brief)))
                check(getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE).edit()
                    .putBoolean("plan_saved", true)
                    .putBoolean("workflow_in_progress", false)
                    .commit()) { "Cannot save draft status in private storage" }
                runOnUiThread {
                    workflowStatus.text = when {
                        offlineFallback -> "Draf tersimpan tanpa AI agent. Sumber berupa catatan brief dan klaim belum punya bukti eksternal; lengkapi sumber sebelum review riset."
                        mediaPrepared -> "Draf tersimpan. File media aktual berhasil diunduh dan frame/audio disiapkan. Analisis AI visual/audio masih menunggu agent multimodal."
                        else -> "Draf tersimpan. Halaman teks berhasil ditangkap; visual/audio video belum diperiksa. Klaim tetap belum diverifikasi."
                    }
                    createStarterButton.text = "Simpan riset dan draf baru"
                }
                appendLog("PASS saved source-backed draft: workspace=$workspaceId project=$projectId reference=$referenceId")
                workflowNotice = if (offlineFallback) {
                    offlineNotice.ifBlank { "Fallback offline dipakai; lengkapi sumber sebelum review riset." }
                } else {
                    "Starter selesai; jalankan langkah berikutnya."
                }
                loadCreativeWorkflow()
            } catch (e: Exception) {
                runOnUiThread {
                    workflowStatus.text = "Belum selesai: ${e.message ?: e.javaClass.simpleName}"
                    if (studioPrefs.getBoolean("workflow_in_progress", false)) {
                        createStarterButton.text = "Lanjutkan penyimpanan"
                    }
                }
                appendLog("FAIL starter workflow: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { createStarterButton.isEnabled = true }
            }
        }
    }

    private fun startCybaraFromStudio() {
        try {
            val url = cybaraUrlInput.text.toString().trim()
            check(Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(url)) {
                "Cybara URL harus menggunakan loopback lokal."
            }
            val port = Uri.parse(url).port
            check(port in 1024..65535) { "Port Cybara tidak valid." }
            val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
            var key = prefs.getString("gateway_api_key", "").orEmpty().trim()
            if (key.isBlank()) {
                val bytes = ByteArray(32)
                SecureRandom().nextBytes(bytes)
                key = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
            }
            check(prefs.edit().putString("gateway_url", url).putInt("gateway_port", port)
                .putString("gateway_api_key", key).commit()) { "Tidak dapat menyimpan pengaturan gateway." }
            val intent = Intent(this, CybaraGatewayService::class.java).setAction(CybaraGatewayService.ACTION_START)
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) startForegroundService(intent)
            else startService(intent)
            cybaraStatus.text = "Permintaan start Cybara dikirim. Periksa log runtime untuk hasil startup."
            appendLog("Cybara gateway start requested from Studio at 127.0.0.1:$port")
        } catch (e: Exception) {
            cybaraStatus.text = "Gagal memulai Cybara: ${e.message ?: e.javaClass.simpleName}"
            appendLog("FAIL starting Cybara from Studio: ${e.javaClass.simpleName}: ${e.message}")
        }
    }

    private fun runResearchDiscovery() {
        val query = discoveryQueryInput.text.toString().trim()
        val prefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = prefs.getString("workspace_id", "").orEmpty()
        val projectId = prefs.getString("project_id", "").orEmpty()
        val researchId = prefs.getString("research_id", "").orEmpty()
        if (query.isBlank() || workspaceId.isBlank() || projectId.isBlank() || researchId.isBlank()) {
            discoveryStatus.text = "Simpan Research terlebih dahulu, lalu isi kata kunci pencarian."
            return
        }
        discoverButton.isEnabled = false
        worker.execute {
            try {
                val result = bridgeClient(bridgeUrlInput.text.toString().trim()).execute(
                    "research.discovery.search",
                    JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("id", researchId).put("query", query).put("provider", "wikipedia").put("limit", 10)
                )
                val candidates = result.optJSONArray("candidates") ?: JSONArray()
                val firstId = candidates.optJSONObject(0)?.optString("id").orEmpty()
                if (firstId.isNotBlank()) check(prefs.edit().putString("discovery_candidate_id", firstId).commit())
                val summary = buildString {
                    append("Ditemukan ").append(result.optInt("accepted_count"))
                        .append(" kandidat. Kandidat bukan bukti terverifikasi.\n")
                    for (index in 0 until minOf(candidates.length(), 8)) {
                        val item = candidates.optJSONObject(index) ?: continue
                        append(index + 1).append(". ").append(item.optString("title")).append("\n")
                        append(item.optString("canonical_url")).append("\n")
                    }
                }
                runOnUiThread { discoveryStatus.text = summary; promoteCandidateButton.isEnabled = firstId.isNotBlank() }
                appendLog("Research discovery: ${result.optInt("accepted_count")} candidates for query=$query")
            } catch (e: Exception) {
                runOnUiThread { discoveryStatus.text = "Pencarian gagal: ${e.message ?: e.javaClass.simpleName}" }
                appendLog("FAIL research discovery: ${e.javaClass.simpleName}: ${e.message}")
            } finally { runOnUiThread { discoverButton.isEnabled = true } }
        }
    }

    private fun promoteFirstResearchCandidate() {
        val prefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val candidateId = prefs.getString("discovery_candidate_id", "").orEmpty()
        val workspaceId = prefs.getString("workspace_id", "").orEmpty()
        val projectId = prefs.getString("project_id", "").orEmpty()
        val researchId = prefs.getString("research_id", "").orEmpty()
        if (candidateId.isBlank() || workspaceId.isBlank() || projectId.isBlank() || researchId.isBlank()) {
            discoveryStatus.text = "Tidak ada kandidat yang dapat dipromosikan."
            return
        }
        promoteCandidateButton.isEnabled = false
        worker.execute {
            try {
                val result = bridgeClient(bridgeUrlInput.text.toString().trim()).execute(
                    "research.discovery.promote",
                    JSONObject().put("workspace_id", workspaceId).put("project_id", projectId)
                        .put("id", researchId).put("candidate_id", candidateId)
                )
                val reference = result.optJSONObject("reference") ?: JSONObject()
                runOnUiThread {
                    discoveryStatus.text = "Referensi tersimpan dan tertaut: ${reference.optString("title")}"
                    promoteCandidateButton.isEnabled = false
                }
                appendLog("Promoted candidate=$candidateId to reference=${reference.optString("id")}")
            } catch (e: Exception) {
                runOnUiThread { discoveryStatus.text = "Gagal menyimpan referensi: ${e.message ?: e.javaClass.simpleName}"; promoteCandidateButton.isEnabled = true }
                appendLog("FAIL promoting candidate: ${e.javaClass.simpleName}: ${e.message}")
            }
        }
    }

    private fun loadPublicationAccounts() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            publicationStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        loadPublicationAccountsButton.isEnabled = false
        worker.execute {
            try {
                val result = bridgeClient(url).execute("project.account.list", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId))
                val links = result.optJSONArray("accounts") ?: JSONArray()
                val labels = mutableListOf("Tidak pilih akun")
                publicationAccountIds.clear()
                publicationAccountIds.add("")
                for (index in 0 until links.length()) {
                    val link = links.optJSONObject(index) ?: continue
                    val account = link.optJSONObject("account") ?: continue
                    val id = account.optString("id")
                    if (id.isBlank()) continue
                    val platform = account.optString("platform")
                    val name = account.optString("display_name").ifBlank { "Akun" }
                    val handle = account.optString("handle")
                    labels.add(listOf(name, handle, platform).filter { it.isNotBlank() }.joinToString(" · "))
                    publicationAccountIds.add(id)
                }
                runOnUiThread {
                    publicationAccountSpinner.adapter = ArrayAdapter(
                        this@StudioActivity,
                        android.R.layout.simple_spinner_item,
                        labels
                    ).apply {
                        setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
                    }
                    publicationStatus.text = "${links.length()} akun terhubung tersedia."
                }
            } catch (e: Exception) {
                runOnUiThread {
                    publicationStatus.text = "Gagal memuat akun: ${e.message ?: e.javaClass.simpleName}"
                }
            } finally {
                runOnUiThread { loadPublicationAccountsButton.isEnabled = true }
            }
        }
    }

    private fun prepareManualPublicationHandoff() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val contentId = exportContentIdInput.text.toString().trim()
        val platform = publicationPlatformInput.text.toString().trim()
        val format = publicationFormatInput.text.toString().trim()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            publicationStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        if (!Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$").matches(contentId)) {
            publicationStatus.text = "Pilih Content approved terlebih dahulu."
            return
        }
        if (platform.isBlank()) {
            publicationStatus.text = "Masukkan platform tujuan."
            return
        }
        preparePublicationButton.isEnabled = false
        worker.execute {
            try {
                val position = publicationAccountSpinner.selectedItemPosition
                val accountId = if (position in publicationAccountIds.indices) publicationAccountIds[position] else ""
                val payload = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", contentId)
                    .put("platform", platform)
                    .put("format", format)
                if (accountId.isNotBlank()) payload.put("account_id", accountId)
                val handoff = bridgeClient(url).execute("publication.prepare", payload)
                val copy = handoff.optJSONObject("copy") ?: JSONObject()
                val warnings = handoff.optJSONArray("warnings") ?: JSONArray()
                val warningLabels = mutableListOf<String>()
                for (index in 0 until warnings.length()) {
                    val warning = warnings.optString(index)
                    if (warning.isNotBlank()) warningLabels.add(warning)
                }
                val account = handoff.optJSONObject("account")
                val text = buildString {
                    appendLine("CS-next publication handoff")
                    appendLine("Platform: ${handoff.optString("platform")}")
                    appendLine("Format: ${handoff.optString("format")}")
                    if (account != null) appendLine("Akun: ${account.optString("display_name")} ${account.optString("handle")}")
                    appendLine("Judul: ${copy.optString("title")}")
                    if (copy.optString("caption").isNotBlank()) appendLine("Caption:\n${copy.optString("caption")}")
                    if (copy.optString("body").isNotBlank()) appendLine("Body:\n${copy.optString("body")}")
                    if (copy.optString("hashtags").isNotBlank()) appendLine("Hashtags: ${copy.optString("hashtags")}")
                    if (copy.optString("call_to_action").isNotBlank()) appendLine("CTA: ${copy.optString("call_to_action")}")
                    appendLine("Peringatan: ${warningLabels.joinToString().ifBlank { "tidak ada" }}")
                    appendLine("Upload/schedule: tidak dilakukan")
                }
                runOnUiThread {
                    val cm = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                    cm.setPrimaryClip(ClipData.newPlainText("CS-next publication handoff", text))
                    publicationStatus.text = "Handoff disiapkan dan disalin: ${handoff.optString("content_title")} · ${warnings.length()} peringatan."
                }
                appendLog("Prepared manual publication handoff for content=$contentId platform=$platform")
            } catch (e: Exception) {
                runOnUiThread {
                    publicationStatus.text = "Gagal menyiapkan handoff: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL publication handoff: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { preparePublicationButton.isEnabled = true }
            }
        }
    }

    private fun createHandoffPackage() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val contentId = exportContentIdInput.text.toString().trim()
        val platform = publicationPlatformInput.text.toString().trim()
        val format = publicationFormatInput.text.toString().trim()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            handoffPackageStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        if (!Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$").matches(contentId)) {
            handoffPackageStatus.text = "Pilih Content approved terlebih dahulu."
            return
        }
        if (platform.isBlank()) {
            handoffPackageStatus.text = "Masukkan platform tujuan."
            return
        }
        createHandoffButton.isEnabled = false
        shareHandoffButton.isEnabled = false
        worker.execute {
            try {
                val position = publicationAccountSpinner.selectedItemPosition
                val accountId = if (position in publicationAccountIds.indices) publicationAccountIds[position] else ""
                val payload = JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", contentId)
                    .put("platform", platform)
                    .put("format", format)
                if (accountId.isNotBlank()) payload.put("account_id", accountId)
                val client = bridgeClient(url)
                val manifest = client.execute("publication.export_handoff", payload)
                val exportId = manifest.optString("id")
                check(exportId.isNotBlank()) { "Bridge tidak mengembalikan ID paket handoff" }
                val directory = File(cacheDir, "exports/$exportId").apply { mkdirs() }
                val target = File(directory, "handoff.zip")
                fun encoded(value: String): String =
                    URLEncoder.encode(value, Charsets.UTF_8.name())
                val bytes = client.downloadToFile(
                    "/v1/export/download?" +
                        "workspace_id=${encoded(workspaceId)}&" +
                        "project_id=${encoded(projectId)}&" +
                        "export_id=${encoded(exportId)}&" +
                        "file=${encoded("handoff.zip")}",
                    target
                )
                val verification = client.execute("export.verify_handoff", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", exportId))
                check(verification.optBoolean("verified")) { "Pemeriksaan QC paket handoff gagal" }
                val warnings = manifest.optJSONArray("warnings")?.length() ?: 0
                latestHandoffFile = target
                runOnUiThread {
                    handoffPackageStatus.text =
                        "QC lulus · Paket handoff siap: $bytes bytes · $warnings peringatan · " +
                            "${verification.optInt("media_checksum_count")} media terverifikasi."
                    shareHandoffButton.isEnabled = true
                }
                appendLog("Handoff package created id=$exportId bytes=$bytes")
            } catch (e: Exception) {
                runOnUiThread {
                    handoffPackageStatus.text = "Gagal membuat paket handoff: ${e.message ?: e.javaClass.simpleName}"
                }
                appendLog("FAIL handoff package: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { createHandoffButton.isEnabled = true }
            }
        }
    }

    private fun shareLatestHandoffPackage() {
        val file = latestHandoffFile ?: run {
            handoffPackageStatus.text = "Belum ada paket handoff yang dapat dibagikan."
            return
        }
        if (!file.isFile) {
            handoffPackageStatus.text = "File paket handoff belum tersedia."
            return
        }
        val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
        val intent = Intent(Intent.ACTION_SEND)
            .setType("application/zip")
            .putExtra(Intent.EXTRA_STREAM, uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, "Bagikan paket handoff"))
    }

    private fun loadApprovedContent() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            approvedContentStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        loadApprovedContentButton.isEnabled = false
        worker.execute {
            try {
                val result = bridgeClient(url).execute("content.list", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("status", "approved"))
                val items = result.optJSONArray("content") ?: JSONArray()
                val labels = mutableListOf<String>()
                approvedContentIds.clear()
                for (index in 0 until items.length()) {
                    val item = items.optJSONObject(index) ?: continue
                    val id = item.optString("id")
                    val title = item.optString("title").ifBlank { "Content approved" }
                    if (id.isNotBlank()) {
                        approvedContentIds.add(id)
                        labels.add(title)
                    }
                }
                runOnUiThread {
                    val choices = if (labels.isEmpty()) mutableListOf("Belum ada Content approved") else labels
                    approvedContentSpinner.adapter = ArrayAdapter(
                        this@StudioActivity,
                        android.R.layout.simple_spinner_item,
                        choices
                    ).apply {
                        setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
                    }
                    if (approvedContentIds.isNotEmpty()) {
                        val selected = approvedContentIds[0]
                        exportContentIdInput.setText(selected)
                        approvedContentStatus.text = "${approvedContentIds.size} Content approved tersedia."
                    } else {
                        exportContentIdInput.setText("")
                        approvedContentStatus.text = "Belum ada Content berstatus approved."
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    approvedContentStatus.text = "Gagal memuat Content: ${e.message ?: e.javaClass.simpleName}"
                }
            } finally {
                runOnUiThread { loadApprovedContentButton.isEnabled = true }
            }
        }
    }

    private fun createAndOpenExport() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val contentId = exportContentIdInput.text.toString().trim()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            exportStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        if (!Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$").matches(contentId)) {
            exportStatus.text = "Masukkan ID Content approved yang valid."
            return
        }
        createExportButton.isEnabled = false
        worker.execute {
            try {
                val client = bridgeClient(url)
                val manifest = client.execute("export.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", contentId))
                val exportId = manifest.optString("id")
                check(exportId.isNotBlank()) { "Bridge tidak mengembalikan ID export" }
                val directory = File(cacheDir, "exports/$exportId").apply { mkdirs() }
                fun encoded(value: String): String =
                    URLEncoder.encode(value, Charsets.UTF_8.name())
                fun download(fileName: String): ByteArray = client.download(
                    "/v1/export/download?" +
                        "workspace_id=${encoded(workspaceId)}&" +
                        "project_id=${encoded(projectId)}&" +
                        "export_id=${encoded(exportId)}&" +
                        "file=${encoded(fileName)}"
                )
                val contentBytes = download("content.md")
                val manifestBytes = download("manifest.json")
                val contentFile = File(directory, "content.md")
                val manifestFile = File(directory, "manifest.json")
                contentFile.writeBytes(contentBytes)
                manifestFile.writeBytes(manifestBytes)
                val verification = client.execute("export.verify", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", exportId))
                check(verification.optBoolean("verified")) { "Pemeriksaan QC export gagal" }
                latestExportDir = directory
                runOnUiThread {
                    exportStatus.text = "QC lulus · Export siap: ${contentBytes.size} bytes + manifest · ${verification.optInt("media_checksum_count")} media terverifikasi."
                    shareExportButton.isEnabled = true
                    openExportFile(contentFile)
                }
                appendLog("Export created id=$exportId content_sha256=${manifest.optJSONArray("files")?.optJSONObject(0)?.optString("sha256")}")
            } catch (e: Exception) {
                runOnUiThread {
                    exportStatus.text = "Gagal export: ${e.message ?: e.javaClass.simpleName}"
                    shareExportButton.isEnabled = false
                }
                appendLog("FAIL export: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { createExportButton.isEnabled = true }
            }
        }
    }

    private fun openExportFile(file: File) {
        val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, "text/markdown")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, "Buka export"))
    }

    private fun shareLatestExport() {
        val directory = latestExportDir ?: run {
            exportStatus.text = "Belum ada export yang dapat dibagikan."
            return
        }
        val files = directory.listFiles()?.filter { it.isFile } ?: emptyList()
        if (files.isEmpty()) {
            exportStatus.text = "File export belum tersedia."
            return
        }
        val uris = files.map { FileProvider.getUriForFile(this, "$packageName.fileprovider", it) }
        val intent = if (uris.size == 1) {
            Intent(Intent.ACTION_SEND)
                .setType("text/markdown")
                .putExtra(Intent.EXTRA_STREAM, uris.first())
        } else {
            Intent(Intent.ACTION_SEND_MULTIPLE)
                .setType("*/*")
                .putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris))
        }
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, "Bagikan export"))
    }

    private fun loadAllContent() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            contentStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        loadContentButton.isEnabled = false
        worker.execute {
            try {
                val result = bridgeClient(url).execute("content.list", JSONObject()
                    .put("workspace_id", workspaceId).put("project_id", projectId))
                val items = result.optJSONArray("content") ?: JSONArray()
                val labels = mutableListOf<String>()
                allContentIds.clear()
                allContentRecords.clear()
                for (index in 0 until items.length()) {
                    val item = items.optJSONObject(index) ?: continue
                    val id = item.optString("id")
                    if (id.isBlank()) continue
                    allContentIds.add(id)
                    allContentRecords.add(item)
                    labels.add("${item.optString("title").ifBlank { "Content" }} · ${item.optString("status")}")
                }
                runOnUiThread {
                    suppressContentSpinner = true
                    contentSpinner.adapter = ArrayAdapter(
                        this@StudioActivity, android.R.layout.simple_spinner_item,
                        if (labels.isEmpty()) mutableListOf("Belum ada Content") else labels
                    ).apply { setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item) }
                    if (allContentIds.isNotEmpty()) {
                        val saved = studioPrefs.getString("content_id", "").orEmpty()
                        val position = allContentIds.indexOf(saved).coerceAtLeast(0)
                        val record = allContentRecords[position]
                        contentTitleInput.setText(record.optString("title"))
                        contentTypeInput.setText(record.optString("content_type").ifBlank { "article" })
                        contentSummaryInput.setText(record.optString("summary"))
                        contentBodyInput.setText(record.optString("body"))
                        exportContentIdInput.setText(allContentIds[position])
                        studioPrefs.edit().putString("content_id", allContentIds[position]).apply()
                        contentSpinner.setSelection(position)
                        contentStatus.text = "${allContentIds.size} Content tersedia. Pilih untuk mengedit atau menyetujui."
                    } else {
                        contentStatus.text = "Belum ada Content di Project ini."
                    }
                    suppressContentSpinner = false
                }
            } catch (e: Exception) {
                runOnUiThread { contentStatus.text = "Gagal memuat Content: ${e.message ?: e.javaClass.simpleName}" }
            } finally {
                runOnUiThread { loadContentButton.isEnabled = true }
            }
        }
    }

    private fun saveContent() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val title = contentTitleInput.text.toString().trim()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            contentStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        if (title.isBlank()) {
            contentStatus.text = "Judul Content wajib diisi."
            return
        }
        saveContentButton.isEnabled = false
        worker.execute {
            try {
                val record = bridgeClient(url).execute("content.create", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("title", title)
                    .put("content_type", contentTypeInput.text.toString().trim().ifBlank { "other" })
                    .put("summary", contentSummaryInput.text.toString().trim())
                    .put("body", contentBodyInput.text.toString().trim())
                    .put("status", "draft"))
                val id = record.optString("id")
                check(id.isNotBlank()) { "Bridge tidak mengembalikan ID Content" }
                studioPrefs.edit().putString("content_id", id).apply()
                runOnUiThread {
                    exportContentIdInput.setText(id)
                    contentStatus.text = "Content draft tersimpan: $title"
                }
                appendLog("PASS saved Content draft id=$id")
            } catch (e: Exception) {
                runOnUiThread { contentStatus.text = "Gagal menyimpan Content: ${e.message ?: e.javaClass.simpleName}" }
                appendLog("FAIL save Content: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { saveContentButton.isEnabled = true }
            }
        }
    }

    private fun updateSelectedContentStatus(targetStatus: String) {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val contentId = studioPrefs.getString("content_id", "").orEmpty()
            .ifBlank { exportContentIdInput.text.toString().trim() }
        if (workspaceId.isBlank() || projectId.isBlank() || contentId.isBlank()) {
            contentStatus.text = "Muat dan pilih Content terlebih dahulu."
            return
        }
        reviewContentButton.isEnabled = false
        approveContentButton.isEnabled = false
        worker.execute {
            try {
                val updated = bridgeClient(url).execute("content.update", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", contentId)
                    .put("status", targetStatus))
                runOnUiThread {
                    contentStatus.text = "Status Content sekarang: ${updated.optString("status")}"
                }
                appendLog("Content $contentId status=$targetStatus")
            } catch (e: Exception) {
                runOnUiThread { contentStatus.text = "Gagal mengubah status: ${e.message ?: e.javaClass.simpleName}" }
                appendLog("FAIL update Content status: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { reviewContentButton.isEnabled = true; approveContentButton.isEnabled = true }
            }
        }
    }

    private fun gatewayRequest(method: String, url: String, key: String, body: JSONObject?): JSONObject {
        val connection = (URL(url).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 5_000
            readTimeout = 180_000
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $key")
            setRequestProperty("Accept", "application/json")
        }
        try {
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) }.orEmpty()
            val payload = try {
                if (text.isBlank()) JSONObject() else JSONObject(text)
            } catch (_: Exception) {
                JSONObject().put("text", text.take(4_000))
            }
            if (code !in 200..299) {
                throw IllegalStateException(payload.optString("error", "Gateway HTTP $code"))
            }
            return payload
        } finally {
            connection.disconnect()
        }
    }

    private fun collectAgentText(value: Any?, out: MutableList<String>) {
        when (value) {
            is JSONObject -> {
                for (key in value.keys()) {
                    val item = value.opt(key)
                    val lower = key.lowercase()
                    if (lower in setOf("content", "text", "response", "reply", "message", "answer") && item is String && item.isNotBlank()) {
                        out.add(item)
                    } else {
                        collectAgentText(item, out)
                    }
                }
            }
            is JSONArray -> for (index in 0 until value.length()) collectAgentText(value.opt(index), out)
        }
    }

    private fun analyzeCurrentReferenceWithAgent() {
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val referenceId = studioPrefs.getString("reference_id", "").orEmpty()
        if (workspaceId.isBlank() || projectId.isBlank() || referenceId.isBlank()) {
            chatResponse.text = "Simpan sumber dan siapkan media referensi terlebih dahulu."
            return
        }
        chatMessageInput.setText(
            "Analyze the exact CS-next reference now. Workspace ID: $workspaceId. Project ID: $projectId. " +
                "Reference ID: $referenceId. Call cs.get_context, then cs.inspect_reference_media and inspect " +
                "the actual image/audio payloads. Do not rely only on transcript, thumbnail, or metadata. " +
                "Produce all nine substantive sections. Separate direct observations from interpretations/" +
                "inferences and unknowns. Attach original timestamps/time ranges and supporting modality/evidence " +
                "to time-based claims; use frame/image locators for still images. State absent, unavailable, " +
                "silent, or partially inspected modalities and exact coverage/failed ranges; do not invent " +
                "visuals, speech, music, edits, or events. A no-event conclusion must explain the inspected " +
                "coverage. Then pass the one-time inspection_token returned by cs.inspect_reference_media " +
                "to cs.save_reference_media_analysis for this exact reference. Confirm only after save succeeds."
        )
        workflowStatus.text = "Agent sedang memeriksa media. CS-next akan memverifikasi hasil yang benar-benar tersimpan."
        analyzeReferenceButton.isEnabled = false
        sendAgentChat()
        // The executor is single-threaded: this verification runs after the chat
        // request completes, so the UI checks canonical Bridge data, not only
        // an agent's natural-language claim that it saved the analysis.
        worker.execute {
            try {
                val reference = bridgeClient(bridgeUrlInput.text.toString().trim()).execute(
                    "reference.get",
                    JSONObject().put("workspace_id", workspaceId)
                        .put("project_id", projectId).put("id", referenceId)
                )
                val analysis = reference.optJSONObject("analysis")
                val sections = analysis?.optJSONObject("sections")
                val saved = analysis != null &&
                    reference.optString("status") == "analyzed" &&
                    analysis.optString("analysis_state") in setOf("completed_by_agent", "partial_by_agent") &&
                    sections != null
                runOnUiThread {
                    workflowStatus.text = if (saved && analysis?.optString("analysis_state") == "partial_by_agent") {
                        "Analisis PARSIAL tersimpan. Cakupan media tidak lengkap; tinjau batasan sebelum digunakan dan lengkapi sumber bila tersedia."
                    } else if (saved) {
                        "Analisis media tersimpan pada Reference. Periksa temuan dan bukti waktunya sebelum digunakan."
                    } else {
                        "Analisis belum terkonfirmasi tersimpan. Periksa respons agent dan pastikan MCP/provider aktif."
                    }
                    if (saved) {
                        chatResponse.text = sections?.toString(2) ?: "Analisis tersimpan, tetapi bagian hasil tidak tersedia."
                    }
                }
            } catch (error: Exception) {
                runOnUiThread {
                    workflowStatus.text = "Tidak dapat memverifikasi hasil analisis: ${error.message ?: error.javaClass.simpleName}"
                }
            } finally {
                runOnUiThread { analyzeReferenceButton.isEnabled = true }
            }
        }
    }

    private fun sendAgentChat() {
        val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val gatewayUrl = providerPrefs.getString("gateway_url", "http://127.0.0.1:4269").orEmpty().trim().trimEnd('/')
        val gatewayKey = providerPrefs.getString("gateway_api_key", "").orEmpty().trim()
        val agentName = chatAgentNameInput.text.toString().trim()
        val message = chatMessageInput.text.toString().trim()
        if (!Regex("""^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$""").matches(gatewayUrl) || gatewayKey.isBlank()) {
            chatResponse.text = "Mulai AI agent dan simpan provider terlebih dahulu."
            return
        }
        if (message.isBlank()) {
            chatResponse.text = "Tulis instruksi untuk agent."
            return
        }
        sendChatButton.isEnabled = false
        worker.execute {
            try {
                val agents = gatewayRequest("GET", "$gatewayUrl/api/agents", gatewayKey, null)
                val list = agents.optJSONArray("agents") ?: agents.optJSONArray("data")
                    ?: agents.optJSONArray("items") ?: JSONArray()
                var agentId = ""
                for (index in 0 until list.length()) {
                    val item = list.optJSONObject(index) ?: continue
                    val id = item.optString("id")
                    if (id.isBlank()) continue
                    if (agentName.isBlank() || item.optString("name") == agentName) { agentId = id; break }
                }
                if (agentId.isBlank() && agentName.isNotBlank()) {
                    throw IllegalStateException("Agent '$agentName' belum terdaftar. Simpan provider ke Cybara terlebih dahulu.")
                }
                if (agentId.isBlank()) throw IllegalStateException("Belum ada agent Cybara yang terdaftar.")
                val payload = JSONObject().put("agentId", agentId).put("message", message)
                if (lastChatSessionId.isNotBlank()) payload.put("sessionId", lastChatSessionId)
                val response = gatewayRequest("POST", "$gatewayUrl/api/chat", gatewayKey, payload)
                val session = response.optString("sessionId")
                if (session.isNotBlank()) lastChatSessionId = session
                val parts = mutableListOf<String>()
                collectAgentText(response, parts)
                val reply = parts.distinct().joinToString("\n").ifBlank {
                    response.toString().take(4_000)
                }
                runOnUiThread {
                    chatResponse.text = reply
                    updateQuestionChoices(reply)
                }
                appendLog("Agent chat OK: ${reply.length} karakter, session=${session.ifBlank { "-" }}")
            } catch (e: Exception) {
                runOnUiThread { chatResponse.text = "Gagal menghubungi agent: ${e.message ?: e.javaClass.simpleName}" }
                appendLog("FAIL agent chat: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { sendChatButton.isEnabled = true }
            }
        }
    }

    private fun updateQuestionChoices(reply: String) {
        val asksQuestion = reply.contains("?")
        if (asksQuestion) {
            questionCustomInput.visibility = android.view.View.GONE
            questionCustomSendButton.visibility = android.view.View.GONE
            questionChoicePanel.visibility = android.view.View.VISIBLE
        } else {
            questionChoicePanel.visibility = android.view.View.GONE
        }
    }

    private fun answerAgentQuestion(message: String) {
        chatMessageInput.setText(message)
        questionChoicePanel.visibility = android.view.View.GONE
        chatResponse.text = "Menjawab pertanyaan agent…"
        sendAgentChat()
    }

    private fun createArchiveExport() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val contentId = exportContentIdInput.text.toString().trim()
        if (workspaceId.isBlank() || projectId.isBlank()) {
            archiveStatus.text = "Pilih Workspace dan Project terlebih dahulu."
            return
        }
        if (!Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$").matches(contentId)) {
            archiveStatus.text = "Pilih Content approved terlebih dahulu."
            return
        }
        createArchiveButton.isEnabled = false
        openArchiveButton.isEnabled = false
        shareArchiveButton.isEnabled = false
        worker.execute {
            try {
                val client = bridgeClient(url)
                val manifest = client.execute("export.create_archive", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", contentId))
                val exportId = manifest.optString("id")
                check(exportId.isNotBlank()) { "Bridge tidak mengembalikan ID export arsip" }
                val directory = File(cacheDir, "exports/$exportId").apply { mkdirs() }
                val target = File(directory, "archive.zip")
                fun encoded(value: String): String = URLEncoder.encode(value, Charsets.UTF_8.name())
                val bytes = client.downloadToFile(
                    "/v1/export/download?" +
                        "workspace_id=${encoded(workspaceId)}&" +
                        "project_id=${encoded(projectId)}&" +
                        "export_id=${encoded(exportId)}&" +
                        "file=${encoded("archive.zip")}",
                    target
                )
                val verification = client.execute("export.verify_archive", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId)
                    .put("id", exportId))
                check(verification.optBoolean("verified")) { "Pemeriksaan QC arsip gagal" }
                latestArchiveFile = target
                runOnUiThread {
                    archiveStatus.text = "QC lulus · Arsip siap: $bytes bytes · ${verification.optInt("media_checksum_count")} media terverifikasi."
                    openArchiveButton.isEnabled = true
                    shareArchiveButton.isEnabled = true
                }
                appendLog("Archive export created id=$exportId bytes=$bytes")
            } catch (e: Exception) {
                runOnUiThread { archiveStatus.text = "Gagal membuat arsip: ${e.message ?: e.javaClass.simpleName}" }
                appendLog("FAIL archive export: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { createArchiveButton.isEnabled = true }
            }
        }
    }

    private fun openArchiveFile(file: File) {
        val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, "application/zip")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, "Buka arsip"))
    }

    private fun shareLatestArchive() {
        val file = latestArchiveFile ?: run {
            archiveStatus.text = "Belum ada arsip yang dapat dibagikan."
            return
        }
        if (!file.isFile) {
            archiveStatus.text = "File arsip belum tersedia."
            return
        }
        val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
        val intent = Intent(Intent.ACTION_SEND)
            .setType("application/zip")
            .putExtra(Intent.EXTRA_STREAM, uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, "Bagikan arsip"))
    }

    private fun saveBrief() {
        val url = bridgeUrlInput.text.toString().trim()
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        val brief = briefInput.text.toString().trim()
        if (workspaceId.isEmpty() || projectId.isEmpty()) {
            workflowStatus.text = "Buat project terlebih dahulu sebelum menyimpan perubahan."
            appendLog("No saved project is available to update.")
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
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
        if (workspaceId.isEmpty() || projectId.isEmpty()) {
            workflowStatus.text = "Belum ada draf tersimpan untuk dimuat ulang."
            appendLog("No saved Workspace or Project is available to reload.")
            return
        }
        worker.execute {
            try {
                val client = bridgeClient(url)
                val workspace = client.execute("workspace.get", JSONObject().put("workspace_id", workspaceId))
                val project = client.execute("project.get", JSONObject()
                    .put("workspace_id", workspaceId)
                    .put("project_id", projectId))
                val referenceId = studioPrefs.getString("reference_id", "").orEmpty()
                val researchId = studioPrefs.getString("research_id", "").orEmpty()
                val reference = if (referenceId.isNotBlank()) {
                    client.execute("reference.get", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("project_id", projectId)
                        .put("id", referenceId))
                } else JSONObject()
                val research = if (researchId.isNotBlank()) {
                    client.execute("research.get", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("project_id", projectId)
                        .put("id", researchId))
                } else JSONObject()
                val plan = if (studioPrefs.getBoolean("plan_saved", false)) {
                    client.execute("planning.get", JSONObject()
                        .put("workspace_id", workspaceId)
                        .put("project_id", projectId))
                } else JSONObject()
                val evidence = research.optJSONArray("evidence")?.optJSONObject(0)
                val script = plan.optJSONArray("script")?.optJSONObject(0)
                runOnUiThread {
                    workspaceNameInput.setText(workspace.optString("name"))
                    projectTitleInput.setText(project.optString("title"))
                    briefInput.setText(project.optString("brief"))
                    referenceTitleInput.setText(reference.optString("title"))
                    referenceUrlInput.setText(reference.optString("source_url"))
                    researchClaimInput.setText(research.optString("claim"))
                    evidenceExcerptInput.setText(evidence?.optString("quote").orEmpty())
                    conceptAngleInput.setText(plan.optJSONObject("concept")?.optString("angle").orEmpty())
                    draftScriptInput.setText(script?.optString("text").orEmpty())
                    workflowStatus.text = if (plan.has("script")) {
                        "Draf dan sumber dimuat ulang dari penyimpanan."
                    } else {
                        "Project dimuat ulang; naskah belum tersimpan."
                    }
                    createStarterButton.text = if (studioPrefs.getBoolean("workflow_in_progress", false)) {
                        "Lanjutkan penyimpanan"
                    } else {
                        "Simpan riset dan draf baru"
                    }
                }
                appendLog("Reloaded workspace=${workspace.optString("name")} project=${project.optString("title")}")
            } catch (e: Exception) {
                runOnUiThread { workflowStatus.text = "Gagal memuat draf: ${e.message ?: e.javaClass.simpleName}" }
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
        val studioPrefs = getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE)
        val workspaceId = studioPrefs.getString("workspace_id", "").orEmpty()
        val projectId = studioPrefs.getString("project_id", "").orEmpty()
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

    private fun saveWorkflowValue(key: String, value: String) {
        check(getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE).edit()
            .putString(key, value)
            .commit()) { "Cannot save active project data in private storage" }
    }

    private fun beginWorkflow(workspaceId: String) {
        check(getSharedPreferences(STUDIO_PREFS, MODE_PRIVATE).edit()
            .putString("workspace_id", workspaceId)
            .remove("project_id")
            .remove("reference_id")
            .remove("research_id")
            .putBoolean("plan_saved", false)
            .putBoolean("workflow_in_progress", true)
            .commit()) { "Cannot save new project state in private storage" }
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
