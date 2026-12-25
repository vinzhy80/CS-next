package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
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
 * JVM screen test (no device): runs the real LibraryActivity Compose UI
 * against a loopback HTTP fake of the Bridge protocol, checking the Gallery,
 * Jobs, Media and Render controls end to end and saving a rendered screenshot.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34], qualifiers = "w411dp-h891dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class LibraryScreenRobolectricTest {
    @get:Rule(order = 0)
    val compose = createEmptyComposeRule()

    private val token = "0123456789abcdef0123456789abcdef"
    private lateinit var server: ServerSocket
    private val workers = Executors.newCachedThreadPool()
    private var scenario: ActivityScenario<LibraryActivity>? = null
    private val recordedActions = mutableListOf<Pair<String, JSONObject>>()
    private var rendered: Boolean = false
    private var includeVideo: Boolean = false
    private var renderedAssetType: String = "image"
    private val performanceSnapshots = mutableListOf<JSONObject>()

    private fun readLine(input: InputStream): String {
        val out = ByteArrayOutputStream()
        while (true) {
            val byte = input.read()
            if (byte < 0 || byte == '\n'.code) break
            if (byte != '\r'.code) out.write(byte)
        }
        return out.toString("UTF-8")
    }

    private fun respond(output: java.io.OutputStream, status: Int, payload: JSONObject) {
        val body = payload.toString().toByteArray(Charsets.UTF_8)
        val head = "HTTP/1.1 $status ${if (status == 200) "OK" else "Bad Request"}\r\n" +
            "Content-Type: application/json; charset=utf-8\r\n" +
            "Content-Length: ${body.size}\r\n" +
            "Connection: close\r\n\r\n"
        output.write(head.toByteArray(Charsets.US_ASCII))
        output.write(body)
        output.flush()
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
            val bodyBytes = ByteArray(length)
            var read = 0
            while (read < length) {
                val count = input.read(bodyBytes, read, length - read)
                if (count < 0) break
                read += count
            }
            val output = socket.getOutputStream()
            if (!requestLine.startsWith("POST /v1/execute") ||
                headers["authorization"] != "Bearer $token") {
                respond(output, 400, JSONObject().put("ok", false).put("error", "auth"))
                return
            }
            try {
                val request = JSONObject(String(bodyBytes, 0, read, Charsets.UTF_8))
                val data = handleExecute(request)
                respond(output, 200, JSONObject().put("ok", true).put("data", data))
            } catch (e: Exception) {
                respond(output, 400, JSONObject().put("ok", false)
                    .put("error", e.message ?: e.javaClass.simpleName))
            }
        }
    }

    private fun asset(id: String, title: String, type: String): JSONObject = JSONObject()
        .put("id", id).put("title", title).put("file_name", "$title.$type")
        .put("asset_type", type).put("size_bytes", 1234).put("source_scope", "project")

    private fun handleExecute(input: JSONObject): JSONObject {
        val action = input.optString("action")
        val data = input.optJSONObject("input") ?: JSONObject()
        recordedActions.add(action to data)
        return when (action) {
            "gallery.list" -> JSONObject().put("items", JSONArray()
                .put(JSONObject().put("resource_type", "content").put("resource_id", "content-1")
                    .put("title", "Naskah kopi").put("status", "draft"))
                .put(JSONObject().put("resource_type", "media").put("resource_id", "asset-image-1")
                    .put("title", "Foto sampel").put("asset_type", "image")))
            "job.list" -> JSONObject().put("jobs", JSONArray()
                .put(JSONObject().put("id", "job-1").put("title", "Riset kopi")
                    .put("type", "research").put("status", "queued")))
            "job.get" -> JSONObject().put("id", "job-1").put("title", "Riset kopi")
                .put("type", "research").put("status", "queued")
                .put("outputs", JSONArray().put(JSONObject().put("asset_id", "asset-image-1")))
            "media.list" -> {
                val assets = JSONArray().put(asset("asset-image-1", "Foto sampel", "image"))
                if (includeVideo) assets.put(asset("asset-video-1", "Klip sampel", "video"))
                if (rendered) assets.put(asset("asset-render-1", "Render sampel", renderedAssetType))
                JSONObject().put("assets", assets)
            }
            "workspace_media.list" -> JSONObject().put("assets", JSONArray())
            "project.account.list" -> JSONObject().put("accounts", JSONArray().put(
                JSONObject().put("account", JSONObject()
                    .put("id", "account-1").put("display_name", "Channel utama")
                    .put("platform", "YouTube").put("handle", "@utama").put("status", "active"))
            ))
            "content.list" -> JSONObject().put("content", JSONArray().put(
                JSONObject().put("id", "content-1").put("title", "Video retensi")
                    .put("content_type", "short_video").put("status", "approved")
            ))
            "workspace_account.performance.record" -> {
                val snapshot = JSONObject()
                    .put("id", "snapshot-${performanceSnapshots.size + 1}")
                    .put("account_id", data.optString("account_id"))
                    .put("period_start", data.optString("period_start"))
                    .put("period_end", data.optString("period_end"))
                    .put("source", data.optString("source"))
                    .put("project_id", data.optString("project_id"))
                    .put("content_id", data.optString("content_id"))
                    .put("content_variant", data.optString("content_variant"))
                    .put("metrics", data.optJSONObject("metrics") ?: JSONObject())
                performanceSnapshots.add(snapshot)
                snapshot
            }
            "workspace_account.performance.list" -> {
                val snapshots = JSONArray()
                performanceSnapshots.forEach { snapshots.put(it) }
                JSONObject().put("snapshots", snapshots)
            }
            "workspace_account.performance.trend" -> JSONObject()
                .put("metrics", JSONObject().put("views", JSONObject()
                    .put("status", "comparable").put("direction", "up").put("delta", 200)))
            "render.create" -> {
                rendered = true
                renderedAssetType = if (data.optString("operation") in setOf("video_speed", "video_crop")) "video" else "image"
                JSONObject().put("id", "11111111-1111-1111-1111-111111111111")
                    .put("operation", data.optString("operation"))
                    .put("qc", JSONObject().put("passed", true).put("width", 320).put("height", 180)
                        .put("size_bytes", 5000).put("duration_seconds", 2.5))
                    .put("output", JSONObject().put("asset_id", "asset-render-1")
                        .put("title", "Render sampel").put("asset_type", renderedAssetType))
            }
            "render.verify" -> JSONObject().put("verified", true)
                .put("output_asset_id", "asset-render-1")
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
        val intent = Intent(context, LibraryActivity::class.java)
            .putExtra("workspace_id", "ws-1")
            .putExtra("project_id", "pr-1")
        scenario = ActivityScenario.launch(intent)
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
            val nodes = compose.onAllNodes(hasText(text, substring = substring))
                .fetchSemanticsNodes()
            if (nodes.isNotEmpty()) return
            Thread.sleep(50)
        }
        val visibleText = compose.onAllNodes(hasText("", substring = true))
            .fetchSemanticsNodes().map { it.config.toString() }.take(100)
        val diagnostic = "Text not found within ${timeoutMs}ms: $text; " +
            "Bridge actions=${recordedActions.map { it.first to it.second }}; visible semantics=$visibleText"
        println("ROBOLECTRIC_DIAGNOSTIC: $diagnostic")
        throw AssertionError(diagnostic)
    }

    @Test
    fun videoSpeedControlCallsTheBridgeWithValidatedSpeedAndRefreshesMedia() {
        includeVideo = true
        waitForText("Gallery, Jobs & Media")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Klip sampel")
        compose.onNodeWithTag("render_button_asset-video-1").performScrollTo().performClick()
        waitForText("Render video (potong durasi)")
        compose.onNodeWithTag("render_mode_speed").performScrollTo().performClick()
        waitForText("Render video (ubah kecepatan)")
        compose.onNodeWithTag("render_speed").performTextInput("2.0")
        compose.onNodeWithText("Render sekarang").performScrollTo().performClick()
        waitForText("QC lulus", substring = true)
        waitForText("verifikasi OK", substring = true)
        // Switch to crop and verify the Android form sends an explicit crop rectangle.
        compose.onNodeWithTag("render_mode_crop").performScrollTo().performClick()
        waitForText("Render video (crop/framing)")
        compose.onNodeWithTag("render_crop_x").performScrollTo().performTextInput("20")
        compose.onNodeWithTag("render_crop_y").performScrollTo().performTextInput("10")
        compose.onNodeWithTag("render_width").performScrollTo().performTextInput("320")
        compose.onNodeWithTag("render_height").performScrollTo().performTextInput("180")
        compose.onNodeWithText("Render sekarang").performScrollTo().performClick()
        waitForText("QC lulus", substring = true)
        val cropCall = recordedActions.last { it.first == "render.create" }
        assertEquals("video_crop", cropCall.second.optString("operation"))
        assertEquals(20, cropCall.second.optJSONObject("options")?.optInt("x"))
        assertEquals(10, cropCall.second.optJSONObject("options")?.optInt("y"))
        assertEquals(320, cropCall.second.optJSONObject("options")?.optInt("width"))
        assertEquals(180, cropCall.second.optJSONObject("options")?.optInt("height"))

        val renderCall = recordedActions.first { it.first == "render.create" }
        assertEquals("video_speed", renderCall.second.optString("operation"))
        assertEquals(2.0, renderCall.second.optJSONObject("options")?.optDouble("speed_factor") ?: 0.0, 0.001)
        assertTrue(recordedActions.any { it.first == "render.verify" })
        waitForText("Render sampel", substring = true)
    }


    @Test
    fun renderRejectsNonFiniteSpeedBeforeCallingBridge() {
        includeVideo = true
        waitForText("Gallery, Jobs & Media")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Klip sampel")
        compose.onNodeWithTag("render_button_asset-video-1").performScrollTo().performClick()
        waitForText("Render video (potong durasi)")
        compose.onNodeWithTag("render_mode_speed").performScrollTo().performClick()
        compose.onNodeWithTag("render_speed").performScrollTo().performTextInput("NaN")
        compose.onNodeWithText("Render sekarang").performScrollTo().performClick()
        waitForText("Kecepatan harus berupa angka finite antara 0.5× dan 2×.")
        assertTrue(recordedActions.none { it.first == "render.create" })
    }


    @Test
    fun renderRejectsNonFiniteTrimDurationBeforeCallingBridge() {
        includeVideo = true
        waitForText("Gallery, Jobs & Media")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Klip sampel")
        compose.onNodeWithTag("render_button_asset-video-1").performScrollTo().performClick()
        waitForText("Render video (potong durasi)")
        compose.onNodeWithTag("render_duration").performScrollTo().performTextInput("NaN")
        compose.onNodeWithText("Render sekarang").performScrollTo().performClick()
        waitForText("Durasi harus berupa angka finite antara 0.1 dan 3600 detik.")
        assertTrue(recordedActions.none { it.first == "render.create" })
    }

    @Test
    fun performanceWorkspaceLoadsLinkedAccountAndRecordsManualSnapshot() {
        waitForText("Gallery, Jobs & Media")
        compose.onNodeWithText("Muat akun tertaut").performScrollTo().performClick()
        waitForText("Channel utama", substring = true)
        compose.onNodeWithTag("performance_load_contents").performScrollTo().performClick()
        waitForText("Video retensi", substring = true)
        compose.onNodeWithTag("performance_content_content-1").performScrollTo().performClick()
        compose.onNodeWithTag("performance_content_variant").performScrollTo().performTextInput("Shorts 9:16")
        compose.onNodeWithTag("performance_period_start").performScrollTo().performTextInput("2026-12-01")
        compose.onNodeWithTag("performance_period_end").performScrollTo().performTextInput("2026-12-08")
        compose.onNodeWithTag("performance_views").performScrollTo().performTextInput("1200")
        compose.onNodeWithTag("performance_avg_view_duration").performScrollTo().performTextInput("24.5")
        compose.onNodeWithTag("performance_video_duration").performScrollTo().performTextInput("30")
        compose.onNodeWithTag("performance_save").performScrollTo().performClick()
        waitForText("Snapshot performa tersimpan.")
        waitForText("Snapshot tersimpan: 1", substring = true)
        waitForText("views=1200", substring = true)
        val record = recordedActions.last { it.first == "workspace_account.performance.record" }
        assertEquals("account-1", record.second.optString("account_id"))
        assertEquals("2026-12-01", record.second.optString("period_start"))
        assertEquals(1200, record.second.optJSONObject("metrics")?.optInt("views"))
        assertEquals(24.5, record.second.optJSONObject("metrics")?.optDouble("avg_view_duration_seconds") ?: 0.0, 0.001)
        assertEquals(30.0, record.second.optJSONObject("metrics")?.optDouble("video_duration_seconds") ?: 0.0, 0.001)
        assertEquals("manual", record.second.optString("source"))
        assertEquals("pr-1", record.second.optString("project_id"))
        assertEquals("content-1", record.second.optString("content_id"))
        assertEquals("Shorts 9:16", record.second.optString("content_variant"))
        assertTrue(recordedActions.any { it.first == "workspace_account.performance.trend" })
    }

    @Test
    fun galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract() {
        waitForText("Gallery, Jobs & Media")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Naskah kopi")
        waitForText("Foto sampel")
        waitForText("Riset kopi")

        // Jobs detail is loaded when a Job row is clicked.
        compose.onNodeWithText("Riset kopi").performClick()
        waitForText("Detail Job dimuat.")

        // Open the render form for the image asset and request a 320px scale.
        compose.onNodeWithTag("render_button_asset-image-1").performScrollTo().performClick()
        waitForText("Render gambar (ubah ukuran)")
        compose.onNodeWithTag("render_width").performScrollTo().performTextInput("320")
        compose.onNodeWithText("Render sekarang").performScrollTo().performClick()
        waitForText("QC lulus", substring = true)
        waitForText("verifikasi OK", substring = true)
        waitForText("media baru: asset-render-1", substring = true)
        waitForText("Render sampel", substring = true)

        val renderCall = recordedActions.last { it.first == "render.create" }
        assertEquals("ws-1", renderCall.second.optString("workspace_id"))
        assertEquals("pr-1", renderCall.second.optString("project_id"))
        assertEquals("asset-image-1", renderCall.second.optString("asset_id"))
        assertEquals("image_scale", renderCall.second.optString("operation"))
        assertEquals(320, renderCall.second.optJSONObject("options")?.optInt("width"))
        assertTrue(recordedActions.any { it.first == "render.verify" })
        val galleryCall = recordedActions.first { it.first == "gallery.list" }.second
        assertEquals("ws-1", galleryCall.optString("workspace_id"))
        assertEquals(1, recordedActions.count { it.first == "gallery.list" })
        assertEquals(1, recordedActions.count { it.first == "job.list" })
        assertEquals(2, recordedActions.count { it.first == "media.list" }) // initial load + post-render refresh

        compose.onNodeWithText("Render sekarang").performScrollTo()
        idle()
        compose.waitForIdle()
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
            val width = view.width.coerceAtLeast(1)
            val height = view.height.coerceAtLeast(1)
            val rendered = android.graphics.Bitmap.createBitmap(width, height, android.graphics.Bitmap.Config.ARGB_8888)
            view.draw(android.graphics.Canvas(rendered))
            bitmap = rendered
        }
        val output = File("build/reports/robolectric/library-render.png")
        output.parentFile?.mkdirs()
        output.outputStream().use { bitmap!!.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        assertTrue("Screenshot was not written", output.length() > 0)
        assertTrue("Screenshot is empty", bitmap!!.width > 0 && bitmap!!.height > 0)
    }
}
