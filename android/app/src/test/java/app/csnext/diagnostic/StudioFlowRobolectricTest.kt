package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.ScrollView
import android.widget.TextView
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.Executors

/**
 * JVM screen test (no device) for the main Studio screen (View-based UI).
 * It drives the real StudioActivity against a loopback HTTP fake of the Bridge
 * and Cybara gateway protocols and checks the main product flow:
 * workspace/project/reference/research/plan -> brief edit -> Content draft ->
 * review -> approve -> text export -> ZIP archive -> agent chat -> MCP status.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34], qualifiers = "w411dp-h891dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class StudioFlowRobolectricTest {
    private val token = "0123456789abcdef0123456789abcdef"
    private val gatewayKey = "fedcba9876543210fedcba9876543210"
    private val workspaceId = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    private val projectId = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    private val contentId = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    private val exportId = "dddddddd-dddd-dddd-dddd-dddddddddddd"
    private val archiveId = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"

    private lateinit var server: ServerSocket
    private val workers = Executors.newCachedThreadPool()
    private var scenario: ActivityScenario<StudioActivity>? = null
    private var activity: StudioActivity? = null
    private val actions = mutableListOf<Pair<String, JSONObject>>()
    private var contentStatus = "draft"
    private var workflowStepCalls = 0
    @Volatile
    private var failWorkflowGet = false
    @Volatile
    private var omitArtifacts = false
    private var createdConceptArtifact: JSONObject? = null
    private var createdScriptArtifact: JSONObject? = null
    private var createdScenePlanArtifact: JSONObject? = null

    private fun readLine(input: InputStream): String {
        val out = ByteArrayOutputStream()
        while (true) {
            val byte = input.read()
            if (byte < 0 || byte == '\n'.code) break
            if (byte != '\r'.code) out.write(byte)
        }
        return out.toString("UTF-8")
    }

    private fun writeResponse(output: java.io.OutputStream, status: Int, contentType: String, body: ByteArray) {
        val head = "HTTP/1.1 $status OK\r\nContent-Type: $contentType\r\n" +
            "Content-Length: ${body.size}\r\nConnection: close\r\n\r\n"
        output.write(head.toByteArray(Charsets.US_ASCII))
        output.write(body)
        output.flush()
    }

    private fun json(output: java.io.OutputStream, status: Int, payload: JSONObject) =
        writeResponse(output, status, "application/json; charset=utf-8", payload.toString().toByteArray(Charsets.UTF_8))

    private fun handle(client: Socket) {
        client.use { socket ->
            val input = socket.getInputStream()
            val requestLine = readLine(input)
            val headers = mutableMapOf<String, String>()
            while (true) {
                val line = readLine(input)
                if (line.isEmpty()) break
                val index = line.indexOf(':')
                if (index > 0) headers[line.substring(0, index).trim().lowercase()] = line.substring(index + 1).trim()
            }
            val length = headers["content-length"]?.toIntOrNull() ?: 0
            val bytes = ByteArray(length)
            var read = 0
            while (read < length) {
                val count = input.read(bytes, read, length - read)
                if (count < 0) break
                read += count
            }
            val output = socket.getOutputStream()
            val parts = requestLine.split(" ")
            val method = parts.getOrElse(0) { "" }
            val path = parts.getOrElse(1) { "" }.substringBefore("?")
            try {
                when {
                    path == "/v1/execute" && method == "POST" -> {
                        if (headers["authorization"] != "Bearer $token") {
                            json(output, 401, JSONObject().put("ok", false).put("error", "auth"))
                            return
                        }
                        val request = JSONObject(String(bytes, 0, read, Charsets.UTF_8))
                        val data = handleExecute(request.optString("action"), request.optJSONObject("input") ?: JSONObject())
                        json(output, 200, JSONObject().put("ok", true).put("data", data))
                    }
                    path == "/v1/export/download" && method == "GET" -> {
                        if (headers["authorization"] != "Bearer $token") {
                            json(output, 401, JSONObject().put("ok", false).put("error", "auth"))
                            return
                        }
                        val body = when {
                            path.endsWith("x") -> ByteArray(0) // never reached; keeps branches explicit
                            requestLine.contains("file=archive.zip") -> "PK-fake-archive".toByteArray(Charsets.UTF_8)
                            requestLine.contains("file=handoff.zip") -> "PK-fake-handoff".toByteArray(Charsets.UTF_8)
                            requestLine.contains("file=manifest.json") -> "{}\n".toByteArray(Charsets.UTF_8)
                            else -> "# Panduan kopi tubruk\n".toByteArray(Charsets.UTF_8)
                        }
                        writeResponse(output, 200, "application/octet-stream", body)
                    }
                    path == "/v1/health" && method == "GET" -> {
                        json(output, 200, JSONObject().put("service", "test-bridge")
                            .put("bridge_ready", true).put("product_ready", true))
                    }
                    path == "/api/agents" && method == "GET" -> {
                        if (headers["authorization"] != "Bearer $gatewayKey") {
                            json(output, 401, JSONObject().put("error", "gateway auth"))
                            return
                        }
                        json(output, 200, JSONObject().put("agents", JSONArray()
                            .put(JSONObject().put("id", "agent-1").put("name", "CS-next kilo agent").put("status", "running"))))
                    }
                    path == "/api/chat" && method == "POST" -> {
                        if (headers["authorization"] != "Bearer $gatewayKey") {
                            json(output, 401, JSONObject().put("error", "gateway auth"))
                            return
                        }
                        val request = JSONObject(String(bytes, 0, read, Charsets.UTF_8))
                        val message = request.optString("message")
                        val content = when {
                            message.contains("CSNEXT_WORKSPACE_DNA_JSON_V1") -> JSONObject()
                                .put("identity", "Studio edukasi yang praktis")
                                .put("audience", "Kreator dan pembelajar")
                                .put("voice", "Jelas dan langsung")
                                .put("visual_language", JSONObject().put("principle", "Fokus pada informasi"))
                                .toString()
                            message.contains("ADAPTIVE_TREATMENT_JSON") -> JSONObject()
                                .put("title", "Treatment kopi").put("creative_rationale", "Riset mendukung.")
                                .put("content_type", "article").put("format", "guide")
                                .put("creative_approach", "Panduan langkah demi langkah")
                                .put("media_axes", JSONObject()
                                    .put("human_visibility", "no_humans").put("delivery", "silence")
                                    .put("information_delivery", "on_screen_text").put("audio_bed", "silence")
                                    .put("visual_language", "graphics"))
                                .put("scenes", JSONArray().put(JSONObject().put("title", "Persiapan")
                                    .put("purpose", "Menjelaskan alat dan bahan").put("duration_seconds", 30)))
                                .toString()
                            message.contains("SCRIPT_JSON_RETURN") -> JSONArray()
                                .put(JSONObject().put("label", "Pembuka")
                                    .put("text", "Kopi tubruk diseduh dengan air mendidih.").put("notes", ""))
                                .toString()
                            message.contains("SCENE_PLAN_JSON_RETURN") -> JSONArray()
                                .put(JSONObject().put("title", "Persiapan").put("duration_seconds", 30))
                                .toString()
                            message.contains("STARTER_JSON_RETURN") -> JSONObject()
                                .put("reference", JSONObject().put("title", "Sumber kopi")
                                    .put("source_url", "https://example.org/kopi"))
                                .put("claim", "Kopi tubruk diseduh dengan air mendidih.")
                                .put("angle", "Edukasi santai")
                                .put("script", "Naskah kopi tubruk dari agent")
                                .toString()
                            else -> "Halo dari agent uji"
                        }
                        json(output, 200, JSONObject().put("sessionId", "session-1").put("content", content))
                    }
                    path == "/api/mcp/servers" && method == "GET" -> {
                        if (headers["authorization"] != "Bearer $gatewayKey") {
                            json(output, 401, JSONObject().put("error", "gateway auth"))
                            return
                        }
                        json(output, 200, JSONObject().put("servers", JSONArray()
                            .put(JSONObject().put("name", "cs-next-project").put("status", "running").put("toolCount", 9))
                            .put(JSONObject().put("name", "cs-next-extensions").put("status", "stopped").put("toolCount", 6))))
                    }
                    else -> json(output, 404, JSONObject().put("ok", false).put("error", "unknown path $path"))
                }
            } catch (e: Exception) {
                json(output, 400, JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName))
            }
        }
    }

    private fun handleExecute(action: String, data: JSONObject): JSONObject {
        actions.add(action to data)
        return when (action) {
            "workspace.create" -> JSONObject().put("id", workspaceId).put("name", data.optString("name"))
            "workspace.get" -> JSONObject().put("id", workspaceId).put("name", "Studio Saya")
                .put("description", "Workspace untuk kreator")
                .put("dna", JSONObject().put("custom_rule", "keep-this-field"))
            "project.create" -> JSONObject().put("id", projectId).put("title", data.optString("title"))
                .put("brief", data.optString("brief"))
            "project.update" -> JSONObject().put("id", projectId).put("title", data.optString("title"))
                .put("brief", data.optString("brief"))
            "project.get" -> JSONObject().put("id", projectId).put("title", data.optString("title"))
                .put("brief", data.optString("brief"))
            "reference.create", "reference.update" -> JSONObject().put("id", "ffffffff-ffff-ffff-ffff-ffffffffffff")
                .put("title", data.optString("title"))
            "research.create", "research.update" -> JSONObject().put("id", "12121212-1212-1212-1212-121212121212")
                .put("claim", data.optString("claim"))
            "research.capture_source" -> JSONObject().put("capture_state", "captured")
                .put("captures", JSONArray().put(JSONObject()
                    .put("text", "Kopi tubruk diseduh dengan air mendidih. Air harus mendidih.")))
            "creative.workflow.prepare_starter" -> JSONObject().put("requires_agent", true)
                .put("missing_fields", JSONArray().put("reference_title").put("reference_url")
                    .put("claim").put("angle").put("script"))
                .put("prompt", "STARTER_JSON_RETURN: prepare the starter fields from the brief.")
            "creative.workflow.starter_fallback" -> JSONObject().put("offline", true)
                .put("reference_title", data.optJSONObject("supplied")?.optString("reference_title").orEmpty()
                    .ifBlank { "Proyek Kopi" })
                .put("reference_url", data.optJSONObject("supplied")?.optString("reference_url").orEmpty())
                .put("claim", "Panduan kopi tubruk.")
                .put("angle", "Panduan kopi tubruk.")
                .put("script", "Panduan kopi tubruk")
                .put("notice", "Fallback offline dipakai: sumber berupa catatan brief, klaim diambil dari brief, dan belum ada bukti eksternal. Lengkapi sumber sebelum review riset.")
            "research.evidence.add" -> JSONObject().put("id", "13131313-1313-1313-1313-131313131313")
            "planning.save" -> JSONObject().put("id", "14141414-1414-1414-1414-141414141414")
            "planning.get" -> JSONObject()
            "content.create" -> {
                contentStatus = data.optString("status", "draft")
                JSONObject().put("id", contentId).put("title", data.optString("title"))
                    .put("content_type", data.optString("content_type")).put("status", contentStatus)
            }
            "content.list" -> JSONObject().put("content", JSONArray().put(JSONObject()
                .put("id", contentId).put("title", "Panduan kopi tubruk").put("content_type", "article")
                .put("summary", "").put("body", "Naskah final kopi tubruk.").put("status", contentStatus)))
            "content.update" -> {
                contentStatus = data.optString("status")
                JSONObject().put("id", contentId).put("status", contentStatus)
            }
            "export.create" -> JSONObject().put("id", exportId)
                .put("files", JSONArray().put(JSONObject().put("name", "content.md")
                    .put("sha256", "a".repeat(64)).put("size_bytes", 25)))
            "export.verify" -> JSONObject().put("verified", true).put("media_checksum_count", 0)
            "export.create_archive" -> JSONObject().put("id", archiveId)
                .put("archive", JSONObject().put("name", "archive.zip")
                    .put("sha256", "b".repeat(64)).put("size_bytes", 16))
            "export.verify_archive" -> JSONObject().put("verified", true).put("media_checksum_count", 0)
            "publication.export_handoff" -> JSONObject().put("id", archiveId)
                .put("warnings", JSONArray()).put("media_checksum_count", 0)
            "export.verify_handoff" -> JSONObject().put("verified", true).put("media_checksum_count", 0)
            "creative.workflow.get" -> if (failWorkflowGet) {
                throw IllegalStateException("workflow unavailable")
            } else {
                val response = JSONObject()
                .put("workspace", JSONObject().put("id", workspaceId).put("name", "Studio Saya")
                    .put("dna", JSONObject().put("identity", "Edukasi kopi")))
                .put("project", JSONObject().put("id", projectId).put("title", "Proyek Kopi")
                    .put("brief", "Panduan kopi tubruk"))
                .put("research", JSONObject()
                    .put("totals", JSONObject().put("items", 1).put("with_evidence", 1)
                        .put("reviewed", 0).put("stale", 0).put("pending_review", 1))
                    .put("items", JSONArray().put(JSONObject()
                        .put("id", "12121212-1212-1212-1212-121212121212")
                        .put("claim", "Kopi tubruk diseduh dengan air mendidih.")
                        .put("evidence_count", 1).put("review_state", "not_reviewed"))))
                .put("content", JSONObject().put("content_type", "article").put("format", "guide"))
                .put("artifacts", JSONObject()
                    .put("concept", JSONObject().put("id", "15151515-1515-1515-1515-151515151515")
                        .put("title", "Concept kopi").put("status", "draft")
                        .put("data", JSONObject().put("angle", "Edukasi")
                            .put("hook", "").put("audience", "").put("promise", "")
                            .put("format", "").put("differentiator", "").put("structure", "")
                            .put("custom_fields", JSONObject().put("brief", "Panduan kopi tubruk"))))
                    .put("script", JSONObject().put("id", "16161616-1616-1616-1616-161616161616")
                        .put("title", "Script kopi").put("status", "draft")
                        .put("data", JSONArray().put(JSONObject().put("label", "Pembuka")
                            .put("text", "Kopi tubruk diseduh dengan air mendidih."))))
                    .put("scene_plan", JSONObject().put("id", "17171717-1717-1717-1717-171717171717")
                        .put("title", "Scene kopi").put("status", "draft")
                        .put("data", JSONArray().put(JSONObject().put("title", "Persiapan")
                            .put("duration_seconds", 30)))))
                .put("workflow", JSONObject()
                    .put("stages", JSONArray()
                        .put(JSONObject().put("key", "workspace_dna").put("label", "Workspace DNA").put("status", "complete"))
                        .put(JSONObject().put("key", "research").put("label", "Riset dan bukti").put("status", "complete"))
                        .put(JSONObject().put("key", "treatment").put("label", "Creative treatment").put("status", "missing")))
                    .put("next_step", JSONObject().put("stage", "treatment")
                        .put("action", "Siapkan creative treatment").put("reason", "Creative treatment belum disimpan."))
                    .put("blockers", JSONArray().put("Concept masih berstatus draft.")))
                .put("jobs", JSONObject().put("total", 1).put("recent", JSONArray().put(JSONObject()
                    .put("id", "18181818-1818-1818-1818-181818181818").put("type", "creative").put("status", "queued"))))
                if (omitArtifacts) {
                    val artifacts = JSONObject()
                    createdConceptArtifact?.let { artifacts.put("concept", it) }
                    createdScriptArtifact?.let { artifacts.put("script", it) }
                    createdScenePlanArtifact?.let { artifacts.put("scene_plan", it) }
                    response.put("artifacts", artifacts)
                }
                response
            }
            "creative.workflow.prepare_step" -> {
                workflowStepCalls += 1
                when (workflowStepCalls) {
                    1 -> JSONObject().put("stage", "treatment")
                        .put("action", "Siapkan creative treatment").put("reason", "Creative treatment belum disimpan.")
                        .put("requires_user", false).put("expected", "treatment")
                        .put("prompt", "ADAPTIVE_TREATMENT_JSON: return the treatment for this Project.")
                    2 -> JSONObject().put("stage", "script")
                        .put("action", "Tinjau dan setujui Script").put("reason", "Script belum dibuat.")
                        .put("requires_user", false).put("expected", "script")
                        .put("concept_id", "19191919-1919-1919-1919-191919191919")
                        .put("prompt", "SCRIPT_JSON_RETURN: return the script sections.")
                    3 -> JSONObject().put("stage", "scene_plan")
                        .put("action", "Tinjau dan siapkan Scene Plan").put("reason", "Scene Plan belum dibuat.")
                        .put("requires_user", false).put("expected", "scene_plan")
                        .put("script_id", "20202020-2020-2020-2020-202020202020").put("script_version", 1)
                        .put("prompt", "SCENE_PLAN_JSON_RETURN: return the scenes.")
                    else -> JSONObject().put("stage", "concept")
                        .put("action", "Tinjau dan setujui Concept").put("reason", "Concept masih berstatus draft.")
                        .put("requires_user", true).put("expected", "").put("prompt", "")
                }
            }
            "creative.treatment.validate" -> JSONObject().put("title", "Treatment kopi")
            "creative.treatment.save" -> JSONObject().put("id", "19191919-1919-1919-1919-191919191919")
                .put("title", "Treatment kopi")
            "artifact.transition" -> JSONObject().put("id", data.optString("id"))
                .put("status", data.optString("status"))
            "artifact.update" -> JSONObject().put("id", data.optString("id"))
                .put("data", data.opt("data"))
            "artifact.create" -> {
                val artifactType = data.optString("artifact_type")
                val artifactId = when (artifactType) {
                    "concept" -> "22222222-2222-2222-2222-222222222222"
                    "script" -> "20202020-2020-2020-2020-202020202020"
                    else -> "21212121-2121-2121-2121-212121212121"
                }
                if (omitArtifacts) {
                    val artifact = JSONObject().put("id", artifactId)
                        .put("title", data.optString("title"))
                        .put("status", "draft")
                        .put("data", data.opt("data"))
                    when (artifactType) {
                        "concept" -> createdConceptArtifact = artifact
                        "script" -> createdScriptArtifact = artifact
                        "scene_plan" -> createdScenePlanArtifact = artifact
                    }
                }
                JSONObject()
                    .put("id", artifactId)
                    .put("artifact_type", artifactType)
                    .put("title", data.optString("title"))
            }
            "workspace.update_dna" -> JSONObject().put("id", workspaceId)
                .put("dna", data.optJSONObject("dna"))
            "research.evidence.review" -> JSONObject().put("state", "current")
                .put("decision", data.optString("decision"))
            else -> throw IllegalArgumentException("Unexpected action $action")
        }
    }

    @Before
    fun setUp() {
        omitArtifacts = false
        createdConceptArtifact = null
        createdScriptArtifact = null
        createdScenePlanArtifact = null
        server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        workers.execute {
            while (!server.isClosed) {
                try {
                    val client = server.accept()
                    workers.execute { handle(client) }
                } catch (_: Exception) {
                    break
                }
            }
        }
        val context = ApplicationProvider.getApplicationContext<Context>()
        val base = "http://127.0.0.1:${server.localPort}"
        context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE).edit()
            .putString("bridge_url", base)
            .putString("bridge_token", token)
            .commit()
        context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
            .putString("gateway_url", base)
            .putString("gateway_api_key", gatewayKey)
            .putString("provider", "kilo")
            .commit()
        scenario = ActivityScenario.launch(Intent(context, StudioActivity::class.java))
        scenario!!.onActivity { activity = it }
        idle()
    }

    @After
    fun tearDown() {
        scenario?.close()
        server.close()
        workers.shutdownNow()
    }

    private fun idle() {
        shadowOf(Looper.getMainLooper()).idle()
    }

    private fun allViews(): List<View> {
        val out = mutableListOf<View>()
        fun walk(view: View) {
            out.add(view)
            if (view is ViewGroup) for (index in 0 until view.childCount) walk(view.getChildAt(index))
        }
        activity!!.window.decorView?.let { walk(it) }
        return out
    }

    private fun button(text: String): Button =
        allViews().filterIsInstance<Button>().firstOrNull { it.text.toString() == text }
            ?: throw AssertionError("Button not found: $text")

    private fun field(hint: String): EditText =
        allViews().filterIsInstance<EditText>().firstOrNull { it.hint?.toString() == hint }
            ?: throw AssertionError("Field not found: $hint")

    private fun fieldsWithHint(hint: String): List<EditText> =
        allViews().filterIsInstance<EditText>().filter { it.hint?.toString() == hint }

    private fun relaunchWithSavedProject() {
        waitFor("CS-next Studio")
        scenario?.close()
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit()
            .putString("workspace_id", workspaceId)
            .putString("project_id", projectId)
            .commit()
        scenario = ActivityScenario.launch(Intent(context, StudioActivity::class.java))
        scenario!!.onActivity { activity = it }
        idle()
    }

    private fun hasText(part: String): Boolean =
        allViews().any { it is TextView && it !is Button && it !is EditText && it.text.toString().contains(part) }

    private fun waitFor(part: String, timeoutMs: Long = 20_000) = waitForAny(listOf(part), timeoutMs)

    private fun waitForAny(parts: List<String>, timeoutMs: Long = 20_000) {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            idle()
            if (parts.any { hasText(it) }) return
            Thread.sleep(50)
        }
        val visible = allViews().filterIsInstance<TextView>()
            .map { it.text.toString() }.filter { it.isNotBlank() }.joinToString(" | ")
        throw AssertionError("Text not found within ${timeoutMs}ms: $parts :: $visible")
    }

    private fun click(text: String) {
        button(text).performClick()
        idle()
    }

    @Test
    fun aiDraftsWorkspaceDnaWithoutAutoSavingAndPreservesCustomFields() {
        relaunchWithSavedProject()
        waitFor("Brief: Panduan kopi tubruk")
        click("Susun DNA dengan AI")
        waitFor("Draf DNA dari AI siap ditinjau")
        val draft = JSONObject(field("DNA Workspace (identitas, audiens, gaya)").text.toString())
        assertEquals("Studio edukasi yang praktis", draft.optString("identity"))
        assertEquals("Kreator dan pembelajar", draft.optString("audience"))
        assertEquals("keep-this-field", draft.optString("custom_rule"))
        assertTrue(actions.none { it.first == "workspace.update_dna" })

        click("Simpan DNA Workspace")
        waitFor("Catatan: DNA Workspace tersimpan.")
        val saved = actions.last { it.first == "workspace.update_dna" }.second.optJSONObject("dna") ?: JSONObject()
        assertEquals("Studio edukasi yang praktis", saved.optString("identity"))
        assertEquals("keep-this-field", saved.optString("custom_rule"))
    }

    @Test
    fun studioEditsConceptScriptAndScenePlanWithFormsWithoutJson() {
        relaunchWithSavedProject()
        waitFor("Brief: Panduan kopi tubruk")
        waitFor("Creative workflow loaded: concept=15151515-1515-1515-1515-151515151515")

        assertEquals("Edukasi", field("Concept: angle (wajib)").text.toString())
        field("Concept: angle (wajib)").setText("Edukasi santai")
        field("Concept: hook (opsional)").setText("Seduh kopi tubruk dalam 3 menit")
        field("Concept: target audiens").setText("Peminum kopi rumahan")
        field("Concept: janji konten").setText("Panduan praktis")
        field("Concept: format").setText("guide")
        field("Concept: durasi target (detik)").setText("90")
        field("Concept: pembeda").setText("Langkah singkat")
        field("Concept: struktur narasi").setText("Pembuka - Langkah - Penutup")
        click("Simpan Concept")
        waitFor("Catatan: Draf concept tersimpan.")
        val conceptUpdate = actions.last { it.first == "artifact.update" }.second
        assertEquals("15151515-1515-1515-1515-151515151515", conceptUpdate.optString("id"))
        val conceptData = conceptUpdate.optJSONObject("data") ?: JSONObject()
        assertEquals("Edukasi santai", conceptData.optString("angle"))
        assertEquals("Seduh kopi tubruk dalam 3 menit", conceptData.optString("hook"))
        assertEquals("Peminum kopi rumahan", conceptData.optString("audience"))
        assertEquals("Panduan praktis", conceptData.optString("promise"))
        assertEquals("guide", conceptData.optString("format"))
        assertEquals(90, conceptData.optInt("duration_seconds"))
        assertEquals("Langkah singkat", conceptData.optString("differentiator"))
        assertEquals("Pembuka - Langkah - Penutup", conceptData.optString("structure"))
        assertEquals("Panduan kopi tubruk", conceptData.optJSONObject("custom_fields")?.optString("brief"))

        val scriptFields = fieldsWithHint("Teks Script")
        assertEquals(1, scriptFields.size)
        assertEquals("Kopi tubruk diseduh dengan air mendidih.", scriptFields[0].text.toString())
        scriptFields[0].setText("Naskah pembuka baru")
        click("Tambah bagian Script")
        val expandedScriptFields = fieldsWithHint("Teks Script")
        assertEquals(2, expandedScriptFields.size)
        expandedScriptFields[1].setText("Tutup dengan air mendidih.")
        fieldsWithHint("Catatan bagian")[1].setText("Catatan tambahan")
        click("Simpan Script")
        waitFor("Catatan: Draf script tersimpan.")
        val scriptUpdate = actions.last { it.first == "artifact.update" }.second
        assertEquals("16161616-1616-1616-1616-161616161616", scriptUpdate.optString("id"))
        val scriptData = scriptUpdate.optJSONArray("data") ?: JSONArray()
        assertEquals(2, scriptData.length())
        assertEquals("Pembuka", scriptData.optJSONObject(0)?.optString("label"))
        assertEquals("Naskah pembuka baru", scriptData.optJSONObject(0)?.optString("text"))
        assertEquals("Bagian 2", scriptData.optJSONObject(1)?.optString("label"))
        assertEquals("Tutup dengan air mendidih.", scriptData.optJSONObject(1)?.optString("text"))
        assertEquals("Catatan tambahan", scriptData.optJSONObject(1)?.optString("notes"))

        field("Scene: durasi detik").setText("45")
        field("Scene: narasi").setText("Narasi scene kopi")
        click("Tambah scene")
        val sceneTitles = fieldsWithHint("Scene: judul")
        assertEquals(2, sceneTitles.size)
        sceneTitles[1].setText("Penyajian")
        val sceneDurations = fieldsWithHint("Scene: durasi detik")
        sceneDurations[1].setText("15")
        click("Simpan Scene Plan")
        waitFor("Catatan: Draf scene_plan tersimpan.")
        val sceneUpdate = actions.last { it.first == "artifact.update" }.second
        assertEquals("17171717-1717-1717-1717-171717171717", sceneUpdate.optString("id"))
        val sceneData = sceneUpdate.optJSONArray("data") ?: JSONArray()
        assertEquals(2, sceneData.length())
        assertEquals("Persiapan", sceneData.optJSONObject(0)?.optString("title"))
        assertEquals(45, sceneData.optJSONObject(0)?.optInt("duration_seconds"))
        assertEquals("Narasi scene kopi", sceneData.optJSONObject(0)?.optString("narration"))
        assertEquals("Penyajian", sceneData.optJSONObject(1)?.optString("title"))
        assertEquals(15, sceneData.optJSONObject(1)?.optInt("duration_seconds"))
    }

    @Test
    fun studioCreatesConceptScriptAndScenePlanFromEmptyForms() {
        omitArtifacts = true
        relaunchWithSavedProject()
        waitFor("Brief: Panduan kopi tubruk")

        field("Concept: angle (wajib)").setText("Angle form baru")
        field("Concept: target audiens").setText("Pemula")
        click("Simpan Concept")
        waitFor("Catatan: Draf concept tersimpan.")
        val conceptCreate = actions.last { it.first == "artifact.create" }.second
        assertEquals("concept", conceptCreate.optString("artifact_type"))
        assertEquals("Concept", conceptCreate.optString("title"))
        assertEquals("Angle form baru", conceptCreate.optJSONObject("data")?.optString("angle"))
        assertEquals("Pemula", conceptCreate.optJSONObject("data")?.optString("audience"))

        fieldsWithHint("Teks Script")[0].setText("Naskah dari form")
        click("Simpan Script")
        waitFor("Catatan: Draf script tersimpan.")
        val scriptCreate = actions.last { it.first == "artifact.create" }.second
        assertEquals("script", scriptCreate.optString("artifact_type"))
        assertEquals("22222222-2222-2222-2222-222222222222", scriptCreate.optString("concept_id"))
        assertEquals("Naskah dari form",
            scriptCreate.optJSONArray("data")?.optJSONObject(0)?.optString("text"))

        fieldsWithHint("Scene: judul")[0].setText("Pembuka")
        fieldsWithHint("Scene: durasi detik")[0].setText("20")
        click("Simpan Scene Plan")
        waitFor("Catatan: Draf scene_plan tersimpan.")
        val sceneCreate = actions.last { it.first == "artifact.create" }.second
        assertEquals("scene_plan", sceneCreate.optString("artifact_type"))
        assertEquals("20202020-2020-2020-2020-202020202020", sceneCreate.optString("script_id"))
        assertEquals("Pembuka",
            sceneCreate.optJSONArray("data")?.optJSONObject(0)?.optString("title"))
        assertEquals(20, sceneCreate.optJSONArray("data")?.optJSONObject(0)?.optInt("duration_seconds"))
    }

    @Test
    fun advancedAiSettingsAreCollapsedUntilRequested() {
        waitFor("CS-next Studio")
        val panel = allViews().firstOrNull { it.tag == "ai_settings_panel" }
            ?: throw AssertionError("AI settings panel not found")
        assertEquals(android.view.View.GONE, panel.visibility)
        assertTrue(!field("ID model provider").isShown)

        click("Pengaturan AI & integrasi")
        idle()
        assertEquals(android.view.View.VISIBLE, panel.visibility)
        assertTrue(field("ID model provider").isShown)

        click("Tutup pengaturan AI & integrasi")
        idle()
        assertEquals(android.view.View.GONE, panel.visibility)
    }

    @Test
    fun studioResumesSavedWorkflowOnLaunch() {
        waitFor("CS-next Studio")
        scenario?.close()
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit()
            .putString("workspace_id", workspaceId)
            .putString("project_id", projectId)
            .commit()
        scenario = ActivityScenario.launch(Intent(context, StudioActivity::class.java))
        scenario!!.onActivity { activity = it }
        idle()

        waitFor("Brief: Panduan kopi tubruk")
        waitFor("Langkah berikutnya: Siapkan creative treatment (Creative treatment belum disimpan.)")
        assertTrue(hasText("Creative workflow loaded: concept=15151515-1515-1515-1515-151515151515"))
        assertTrue(button("Jalankan langkah berikutnya").isEnabled)
        assertTrue(button("Muat Script ke editor").isEnabled)
    }

    @Test
    fun resumeRetriesWhenBridgeHealthBecomesReady() {
        waitFor("CS-next Studio")
        scenario?.close()
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit()
            .putString("workspace_id", workspaceId)
            .putString("project_id", projectId)
            .commit()
        failWorkflowGet = true
        scenario = ActivityScenario.launch(Intent(context, StudioActivity::class.java))
        scenario!!.onActivity { activity = it }
        idle()
        waitFor("Gagal memuat Creative Workflow")

        failWorkflowGet = false
        val checkHealth = StudioActivity::class.java.getDeclaredMethod("checkHealth")
        checkHealth.isAccessible = true
        scenario!!.onActivity { checkHealth.invoke(it) }
        idle()
        waitFor("Brief: Panduan kopi tubruk")
        waitFor("Langkah berikutnya: Siapkan creative treatment (Creative treatment belum disimpan.)")
        waitFor("Creative workflow loaded: concept=15151515-1515-1515-1515-151515151515")
    }

    @Test
    fun studioBuildsVerifiedHandoffPackageFromSavedContent() {
        waitFor("CS-next Studio")
        scenario?.close()
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit()
            .putString("workspace_id", workspaceId)
            .putString("project_id", projectId)
            .putString("content_id", contentId)
            .commit()
        scenario = ActivityScenario.launch(Intent(context, StudioActivity::class.java))
        scenario!!.onActivity { activity = it }
        idle()
        waitFor("Brief: Panduan kopi tubruk")

        assertEquals(contentId, field("Content ID yang sudah approved").text.toString())
        field("Platform publikasi").setText("tiktok")
        field("Format/variant platform").setText("video")
        click("Buat paket handoff (ZIP)")
        waitFor("QC lulus · Paket handoff siap")

        val handoffCall = actions.last { it.first == "publication.export_handoff" }.second
        assertEquals(workspaceId, handoffCall.optString("workspace_id"))
        assertEquals(projectId, handoffCall.optString("project_id"))
        assertEquals(contentId, handoffCall.optString("id"))
        assertEquals("tiktok", handoffCall.optString("platform"))
        assertEquals("video", handoffCall.optString("format"))
        val verifyCall = actions.last { it.first == "export.verify_handoff" }.second
        assertEquals(archiveId, verifyCall.optString("id"))
        val archive = File(context.cacheDir, "exports/$archiveId/handoff.zip")
        assertTrue(archive.isFile)
        assertEquals("PK-fake-handoff", archive.readText())
        assertTrue(button("Bagikan paket handoff").isEnabled)
    }

    @Test
    fun starterFallsBackOfflineWithoutAgent() {
        waitFor("CS-next Studio")
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
            .remove("gateway_api_key").commit()
        field("Nama proyek").setText("Proyek Kopi")
        field("Ide: apa yang ingin dibuat?").setText("Panduan kopi tubruk")
        click("Simpan riset dan draf baru")
        waitFor("PASS saved source-backed draft")
        waitFor("Draf tersimpan tanpa AI agent.")
        waitFor("Catatan: Fallback offline dipakai")

        assertTrue(actions.none { it.first == "creative.workflow.prepare_starter" })
        assertTrue(actions.any { it.first == "creative.workflow.starter_fallback" })
        assertTrue(actions.none { it.first == "research.capture_source" })
        assertTrue(actions.none { it.first == "research.evidence.add" })
        val reference = actions.first { it.first == "reference.create" }.second
        assertEquals("Proyek Kopi", reference.optString("title"))
        assertEquals("", reference.optString("source_url"))
        assertEquals("other", reference.optString("source_type"))
        assertTrue(reference.optString("notes").contains("offline"))
        assertEquals("Panduan kopi tubruk.", actions.first { it.first == "research.create" }.second.optString("claim"))
        val plan = actions.first { it.first == "planning.save" }.second
        assertEquals("Panduan kopi tubruk.", plan.optJSONObject("concept")?.optString("angle"))
        assertEquals("Panduan kopi tubruk", plan.optJSONArray("script")?.optJSONObject(0)?.optString("text"))
        val concept = actions.first {
            it.first == "artifact.create" && it.second.optString("artifact_type") == "concept"
        }.second
        assertEquals("Panduan kopi tubruk.", concept.optJSONObject("data")?.optString("angle"))
    }

    @Test
    fun starterPrepsSourceClaimAndConceptWithAgent() {
        waitFor("CS-next Studio")
        field("Nama proyek").setText("Proyek Kopi")
        field("Ide: apa yang ingin dibuat?").setText("Panduan kopi tubruk")
        click("Simpan riset dan draf baru")
        waitFor("PASS saved source-backed draft")
        waitFor("Draf tersimpan.")

        val starter = actions.firstOrNull { it.first == "creative.workflow.prepare_starter" }
            ?: throw AssertionError("prepare_starter was not called")
        val supplied = starter.second.optJSONObject("supplied") ?: JSONObject()
        assertEquals("", supplied.optString("reference_title"))
        assertEquals("", supplied.optString("claim"))
        val reference = actions.first { it.first == "reference.create" }.second
        assertEquals("Sumber kopi", reference.optString("title"))
        assertEquals("https://example.org/kopi", reference.optString("source_url"))
        val research = actions.first { it.first == "research.create" }.second
        assertEquals("Kopi tubruk diseduh dengan air mendidih.", research.optString("claim"))
        val evidence = actions.first { it.first == "research.evidence.add" }.second
        assertEquals("Kopi tubruk diseduh dengan air mendidih. Air harus mendidih.", evidence.optString("quote"))
        val plan = actions.first { it.first == "planning.save" }.second
        assertEquals("Edukasi santai", plan.optJSONObject("concept")?.optString("angle"))
        assertEquals("Naskah kopi tubruk dari agent",
            plan.optJSONArray("script")?.optJSONObject(0)?.optString("text"))
        val concept = actions.first {
            it.first == "artifact.create" && it.second.optString("artifact_type") == "concept"
        }.second
        assertEquals("Proyek Kopi", concept.optString("title"))
        assertEquals("Edukasi santai", concept.optJSONObject("data")?.optString("angle"))
    }

    @Test
    fun studioFlowPersistsDraftApprovesContentExportsArchiveChatsAndChecksMcp() {
        waitFor("CS-next Studio")

        field("Nama proyek").setText("Proyek Kopi")
        field("Ide: apa yang ingin dibuat?").setText("Panduan kopi tubruk")
        field("Judul sumber").setText("Sumber uji")
        field("Tautan sumber publik").setText("https://example.org/kopi")
        field("Klaim yang ingin diperiksa").setText("Kopi tubruk diseduh dengan air mendidih.")
        field("Kutipan persis dari sumber").setText("air mendidih")
        field("Sudut pandang naskah").setText("Edukasi")
        field("Tulis draf naskah").setText("Naskah kopi tubruk")
        click("Simpan riset dan draf baru")
        waitFor("PASS saved source-backed draft")
        waitFor("Draf tersimpan.")
        assertEquals("workspace.create", actions.first().first)

        click("Muat Creative Workflow")
        waitFor("Brief: Panduan kopi tubruk")
        waitFor("DNA Workspace: terisi")
        waitFor("Riset: 1 klaim, 0 disetujui, 1 menunggu review")
        waitFor("Konten: article / guide")
        waitFor("• Riset dan bukti: complete")
        waitFor("Langkah berikutnya: Siapkan creative treatment (Creative treatment belum disimpan.)")
        waitFor("Penghambat: Concept masih berstatus draft.")
        waitFor("Job agent: 1 total, terakhir creative [queued]")
        click("Setujui Concept (selected)")
        val approveDeadline = System.currentTimeMillis() + 20_000
        while (System.currentTimeMillis() < approveDeadline &&
            actions.none { it.first == "artifact.transition" }) {
            idle()
            Thread.sleep(50)
        }
        val approved = actions.last { it.first == "artifact.transition" }.second
        assertEquals("15151515-1515-1515-1515-151515151515", approved.optString("id"))
        assertEquals("selected", approved.optString("status"))

        field("DNA Workspace (identitas, audiens, gaya)").setText("Edukasi kopi rumahan")
        click("Simpan DNA Workspace")
        waitFor("Catatan: DNA Workspace tersimpan.")
        val savedDna = actions.last { it.first == "workspace.update_dna" }.second.optJSONObject("dna") ?: JSONObject()
        assertEquals("Edukasi kopi rumahan", savedDna.optString("identity"))

        field("Brief Project untuk workflow").setText("Panduan kopi tubruk baru")
        click("Simpan brief Project")
        waitFor("Catatan: Brief Project tersimpan.")
        assertEquals("Panduan kopi tubruk baru",
            actions.last { it.first == "project.update" }.second.optString("brief"))

        click("Setujui review riset terbaru")
        waitFor("Catatan: Review riset diterima.")
        val review = actions.last { it.first == "research.evidence.review" }.second
        assertEquals("12121212-1212-1212-1212-121212121212", review.optString("id"))
        assertEquals("accepted", review.optString("decision"))

        click("Jalankan langkah berikutnya")
        val stepDeadline = System.currentTimeMillis() + 20_000
        while (System.currentTimeMillis() < stepDeadline && workflowStepCalls < 4) {
            idle()
            Thread.sleep(50)
        }
        assertEquals(4, workflowStepCalls)
        assertTrue(actions.any { it.first == "creative.treatment.validate" })
        val savedTreatment = actions.last { it.first == "creative.treatment.save" }.second
            .optJSONObject("treatment") ?: JSONObject()
        assertEquals("Treatment kopi", savedTreatment.optString("title"))
        assertEquals(30, savedTreatment.optJSONArray("scenes")?.optJSONObject(0)?.optInt("duration_seconds"))
        val createdArtifacts = actions.filter {
            it.first == "artifact.create" && it.second.optString("artifact_type") != "concept"
        }
        assertEquals(listOf("script", "scene_plan"), createdArtifacts.map { it.second.optString("artifact_type") })
        assertEquals("19191919-1919-1919-1919-191919191919",
            createdArtifacts[0].second.optString("concept_id"))
        assertEquals("20202020-2020-2020-2020-202020202020",
            createdArtifacts[1].second.optString("script_id"))
        assertEquals(1, createdArtifacts[1].second.optInt("script_version"))
        waitFor("PASS workflow step saved Concept: 19191919-1919-1919-1919-191919191919")
        waitFor("PASS workflow step saved script: 20202020-2020-2020-2020-202020202020")
        waitFor("PASS workflow step saved scene_plan: 21212121-2121-2121-2121-212121212121")
        waitFor("Workflow step needs user: concept")
        waitFor("Catatan: Langkah berikutnya butuh Anda: Tinjau dan setujui Concept")
        assertTrue(actions.any { it.first == "reference.capture_media" })
        assertTrue(actions.any { it.first == "research.capture_source" })
        assertTrue(actions.any { it.first == "planning.save" })

        click("Muat Script ke editor")
        val scriptEditor = field("Draf artifact workflow (JSON)")
        assertTrue(scriptEditor.text.toString().contains("Pembuka"))
        scriptEditor.setText("not json")
        click("Simpan perubahan draf")
        waitFor("JSON tidak valid")
        assertTrue(actions.none { it.first == "artifact.update" })
        scriptEditor.setText(JSONArray().put(JSONObject().put("label", "Pembuka")
            .put("text", "Naskah baru dari editor")).toString())
        click("Simpan perubahan draf")
        waitFor("Catatan: Draf script tersimpan.")
        val updatedScript = actions.last { it.first == "artifact.update" }.second
        assertEquals("16161616-1616-1616-1616-161616161616", updatedScript.optString("id"))
        assertEquals("Naskah baru dari editor",
            updatedScript.optJSONArray("data")?.optJSONObject(0)?.optString("text"))

        click("Muat Scene Plan ke editor")
        val sceneEditor = field("Draf artifact workflow (JSON)")
        sceneEditor.setText(JSONArray().put(JSONObject().put("title", "Persiapan")
            .put("duration_seconds", 45)).toString())
        click("Simpan perubahan draf")
        waitFor("Catatan: Draf scene_plan tersimpan.")
        val updatedScene = actions.last { it.first == "artifact.update" }.second
        assertEquals("17171717-1717-1717-1717-171717171717", updatedScene.optString("id"))
        assertEquals(45, updatedScene.optJSONArray("data")?.optJSONObject(0)?.optInt("duration_seconds"))

        field("Ide: apa yang ingin dibuat?").setText("Brief kopi tubruk diperbarui")
        click("Simpan perubahan ide")
        waitFor("PASS project brief updated")
        assertEquals("Brief kopi tubruk diperbarui",
            actions.last { it.first == "project.update" }.second.optString("brief"))

        field("Judul Content").setText("Panduan kopi tubruk")
        field("Isi atau naskah Content").setText("Naskah final kopi tubruk.")
        click("Simpan Content draft")
        waitFor("Content draft tersimpan")
        assertEquals("Panduan kopi tubruk", actions.last { it.first == "content.create" }.second.optString("title"))

        click("Muat daftar Content")
        waitForAny(listOf("1 Content tersedia.", "Content dipilih: Panduan kopi tubruk"))
        click("Ajukan review")
        waitFor("Status Content sekarang: in_review")
        click("Setujui Content")
        waitFor("Status Content sekarang: approved")
        assertEquals("approved", contentStatus)

        click("Muat Content approved")
        waitFor("1 Content approved tersedia.")
        click("Buat dan buka export teks")
        waitFor("QC lulus · Export siap")
        waitFor("Export created")
        assertEquals(contentId, actions.last { it.first == "export.create" }.second.optString("id"))

        click("Buat arsip media (ZIP)")
        waitFor("QC lulus · Arsip siap")
        waitFor("Archive export created")
        assertEquals(contentId, actions.last { it.first == "export.create_archive" }.second.optString("id"))
        assertTrue(button("Buka arsip").isEnabled)
        assertTrue(button("Bagikan arsip").isEnabled)

        field("Tulis instruksi untuk agent").setText("Halo agent")
        click("Kirim ke agent")
        waitFor("Halo dari agent uji")

        click("Periksa status MCP")
        waitFor("cs-next-project: running (9 tool) OK")
        waitFor("cs-next-extensions: stopped (6 tool) BELUM BERJALAN")

        val scroll = allViews().filterIsInstance<ScrollView>().first()
        val anchor = allViews().first { it is TextView && it.text.toString() == "Export arsip media" }
        var offset = 0
        var current: View? = anchor
        while (current != null && current !== scroll) {
            offset += current.top
            current = current.parent as? View
        }
        scroll.scrollTo(0, offset)
        idle()
        val decor = activity!!.window.decorView
        if (decor.width <= 0 || decor.height <= 0) {
            decor.measure(
                View.MeasureSpec.makeMeasureSpec(1233, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(2673, View.MeasureSpec.EXACTLY)
            )
            decor.layout(0, 0, 1233, 2673)
        }
        val rendered = android.graphics.Bitmap.createBitmap(
            decor.width.coerceAtLeast(1), decor.height.coerceAtLeast(1), android.graphics.Bitmap.Config.ARGB_8888
        )
        decor.draw(android.graphics.Canvas(rendered))
        val output = File("build/reports/robolectric/studio-export.png")
        output.parentFile?.mkdirs()
        output.outputStream().use { rendered.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        assertTrue("Screenshot was not written", output.length() > 0)
    }
}
