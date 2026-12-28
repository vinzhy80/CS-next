package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextClearance
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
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
 * JVM screen test (no device): runs ProductShellActivity against a loopback
 * HTTP fake of the Bridge protocol. Covers Workspace creation, DNA save,
 * Project creation, brief edit, navigation intents, and a rendered screenshot.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34], qualifiers = "w411dp-h891dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ProductShellRobolectricTest {
    @get:Rule(order = 0)
    val compose = createEmptyComposeRule()

    private val token = "0123456789abcdef0123456789abcdef"
    private lateinit var server: ServerSocket
    private val workers = Executors.newCachedThreadPool()
    private var scenario: ActivityScenario<ProductShellActivity>? = null
    private val recorded = mutableListOf<Pair<String, JSONObject>>()
    private val workspaces = JSONArray()
    private val projects = JSONArray()
    private var dna = JSONObject()

    private fun respond(output: java.io.OutputStream, status: Int, payload: JSONObject) {
        val body = payload.toString().toByteArray(Charsets.UTF_8)
        val head = "HTTP/1.1 $status OK\r\nContent-Type: application/json; charset=utf-8\r\n" +
            "Content-Length: ${body.size}\r\nConnection: close\r\n\r\n"
        output.write(head.toByteArray(Charsets.US_ASCII))
        output.write(body)
        output.flush()
    }

    private fun readLine(input: InputStream): String {
        val out = ByteArrayOutputStream()
        while (true) {
            val byte = input.read()
            if (byte < 0 || byte == '\n'.code) break
            if (byte != '\r'.code) out.write(byte)
        }
        return out.toString("UTF-8")
    }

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
            if (headers["authorization"] != "Bearer $token") {
                respond(output, 400, JSONObject().put("ok", false).put("error", "auth"))
                return
            }
            try {
                if (requestLine.startsWith("GET /v1/health")) {
                    respond(output, 200, JSONObject().put("ok", true).put("service", "csnext-bridge").put("bridge_ready", true))
                    return
                }
                val request = JSONObject(String(bytes, 0, read, Charsets.UTF_8))
                val data = handleExecute(request)
                respond(output, 200, JSONObject().put("ok", true).put("data", data))
            } catch (e: Exception) {
                respond(output, 400, JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName))
            }
        }
    }

    private fun handleExecute(request: JSONObject): JSONObject {
        val action = request.optString("action")
        val data = request.optJSONObject("input") ?: JSONObject()
        recorded.add(action to data)
        return when (action) {
            "workspace.list" -> JSONObject().put("workspaces", workspaces)
            "workspace.create" -> JSONObject().put("id", "ws-1").put("name", data.optString("name"))
                .put("description", data.optString("description")).put("dna", JSONObject())
                .also { workspaces.put(JSONObject().put("id", "ws-1").put("name", data.optString("name"))) }
            "workspace.get" -> JSONObject().put("id", "ws-1").put("name", "Studio Uji").put("dna", dna)
            "workspace.update_dna" -> {
                dna = data.optJSONObject("dna") ?: JSONObject()
                JSONObject().put("id", "ws-1").put("dna", dna)
            }
            "project.list" -> JSONObject().put("projects", projects)
            "project.create" -> JSONObject().put("id", "pr-1").put("title", data.optString("title"))
                .put("brief", data.optString("brief"))
                .also { projects.put(JSONObject().put("id", "pr-1").put("title", data.optString("title"))) }
            "project.get" -> JSONObject().put("id", "pr-1").put("title", "Proyek Kopi").put("brief", "Brief awal kopi.")
            "project.update" -> JSONObject().put("id", "pr-1").put("title", data.optString("title"))
                .put("brief", data.optString("brief"))
            "job.list" -> JSONObject().put("jobs", JSONArray().put(JSONObject()
                .put("id", "job-1").put("title", "Riset topik kopi").put("type", "research").put("status", "queued")))
            else -> throw IllegalArgumentException("Unexpected action $action")
        }
    }

    @Before
    fun setUp() {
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
        context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE).edit()
            .putString("bridge_url", "http://127.0.0.1:${server.localPort}")
            .putString("bridge_token", token)
            .commit()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit().clear().commit()
        scenario = ActivityScenario.launch(Intent(context, ProductShellActivity::class.java))
        compose.waitForIdle()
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

    private fun waitForText(text: String, substring: Boolean = false, timeoutMs: Long = 15_000) {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            idle()
            compose.waitForIdle()
            if (compose.onAllNodes(hasText(text, substring = substring)).fetchSemanticsNodes().isNotEmpty()) return
            Thread.sleep(50)
        }
        throw AssertionError("Text not found within ${timeoutMs}ms: $text")
    }

    @Test
    fun workspaceDnaProjectBriefAndNavigationWorkAgainstTheBridgeContract() {
        waitForText("CS-next")
        // The product shell starts the runtime by itself and loads Workspaces.
        waitForText("Belum ada Workspace.")
        assertTrue(
            "Technical Bridge controls must stay out of the product screen",
            compose.onAllNodes(hasText("Bridge URL")).fetchSemanticsNodes().isEmpty() &&
                compose.onAllNodes(hasText("Token runtime")).fetchSemanticsNodes().isEmpty() &&
                compose.onAllNodes(hasText("Siapkan runtime")).fetchSemanticsNodes().isEmpty()
        )

        compose.onNodeWithText("Workspace baru").performClick()
        waitForText("Buat Workspace")
        compose.onNodeWithTag("workspace_name").performTextInput("Studio Uji")
        compose.onNode(hasText("Buat Workspace") and hasClickAction()).performClick()
        waitForText("1 Workspace tersedia.")

        compose.onNodeWithText("Studio Uji").performClick()
        waitForText("DNA Workspace")
        waitForText("Susun DNA dengan AI")
        compose.onNodeWithTag("dna_prompt").performScrollTo()
        compose.onNodeWithText("Edit DNA manual").performScrollTo().performClick()
        compose.onNodeWithTag("dna_identity").performScrollTo().performTextInput("Studio kopi rumahan")
        compose.onNodeWithText("Simpan DNA").performScrollTo().performClick()
        waitForText("DNA Workspace tersimpan.")
        assertEquals("Studio kopi rumahan", dna.optString("identity"))

        // Android system Back from Workspace must return to Home, not finish the Activity.
        scenario!!.onActivity { it.onBackPressedDispatcher.onBackPressed() }
        waitForText("Mulai dari ide.")
        val savedWorkspaceAfterBack = ApplicationProvider.getApplicationContext<Context>()
            .getSharedPreferences("studio-settings", Context.MODE_PRIVATE)
            .getString("workspace_id", "")
        assertTrue("Home navigation must clear the active Workspace selection", savedWorkspaceAfterBack.isNullOrBlank())
        compose.onNodeWithText("Studio Uji").performClick()
        waitForText("DNA Workspace")

        compose.onNodeWithText("Project baru").performScrollTo().performClick()
        waitForText("Nama Project")
        compose.onNodeWithTag("new_project_title").performTextInput("Proyek Kopi")
        compose.onNodeWithTag("new_project_brief").performTextInput("Ide konten kopi tubruk")
        compose.onNodeWithText("Simpan Project").performScrollTo().performClick()
        waitForText("Project dibuat.")
        compose.onNodeWithText("Proyek Kopi").performScrollTo().performClick()
        waitForText("Detail Project")

        // System Back from Project returns to the Workspace overview.
        scenario!!.onActivity { it.onBackPressedDispatcher.onBackPressed() }
        waitForText("Apa yang ingin dibuat?")
        compose.onNodeWithText("Proyek Kopi").performScrollTo().performClick()
        waitForText("Detail Project")

        compose.onNodeWithTag("project_brief").performScrollTo().performTextClearance()
        compose.onNodeWithTag("project_brief").performTextInput("Brief baru kopi tubruk")
        compose.onNodeWithText("Simpan perubahan").performScrollTo().performClick()
        waitForText("Project tersimpan.")
        assertEquals("Brief baru kopi tubruk", recorded.last { it.first == "project.update" }.second.optString("brief"))

        compose.onNodeWithTag("tab_inbox").performClick()
        waitForText("Inbox")
        waitForText("Riset topik kopi")
        assertTrue("Inbox must load real Workspace jobs", recorded.any { it.first == "job.list" })
        compose.onNodeWithTag("tab_home").performClick()
        waitForText("Apa yang ingin dibuat?")

        var bitmap: android.graphics.Bitmap? = null
        scenario!!.onActivity { activity ->
            val view = activity.window.decorView
            if (view.width <= 0 || view.height <= 0) {
                view.measure(
                    android.view.View.MeasureSpec.makeMeasureSpec(1233, android.view.View.MeasureSpec.EXACTLY),
                    android.view.View.MeasureSpec.makeMeasureSpec(2673, android.view.View.MeasureSpec.EXACTLY)
                )
                view.layout(0, 0, 1233, 2673)
            }
            val rendered = android.graphics.Bitmap.createBitmap(
                view.width.coerceAtLeast(1), view.height.coerceAtLeast(1), android.graphics.Bitmap.Config.ARGB_8888
            )
            view.draw(android.graphics.Canvas(rendered))
            bitmap = rendered
        }
        val output = File("build/reports/robolectric/product-shell.png")
        output.parentFile?.mkdirs()
        output.outputStream().use { bitmap!!.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        assertTrue("Screenshot was not written", output.length() > 0)

        compose.onNodeWithText("Buka Studio").performScrollTo().performClick()
        idle()
        val next = shadowOf(RuntimeEnvironment.getApplication()).nextStartedActivity
        assertTrue("Studio intent was not started: $next", next != null && next.component?.className == StudioActivity::class.java.name)
    }
}
