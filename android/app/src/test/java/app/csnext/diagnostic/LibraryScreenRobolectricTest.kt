package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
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
    private var editingRecord: JSONObject? = null
    private val editingHistory = mutableListOf<JSONObject>()
    private val queueJobs = mutableListOf<JSONObject>()
    private val variantRecords = mutableListOf<JSONObject>()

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

    private fun withIds(data: JSONObject): JSONObject {
        val tracks = data.optJSONArray("tracks") ?: JSONArray()
        for (ti in 0 until tracks.length()) {
            val track = tracks.optJSONObject(ti) ?: continue
            if (track.optString("id").isBlank()) track.put("id", "track-${ti + 1}")
            val clips = track.optJSONArray("clips") ?: JSONArray()
            for (ci in 0 until clips.length()) {
                val clip = clips.optJSONObject(ci) ?: continue
                if (clip.optString("id").isBlank()) clip.put("id", "clip-${ti + 1}-${ci + 1}")
            }
        }
        return data
    }

    private fun bumpEditing(block: (JSONObject) -> Unit): JSONObject {
        val current = editingRecord ?: throw IllegalArgumentException("missing edit project")
        editingHistory.add(JSONObject()
            .put("revision", current.optInt("revision"))
            .put("title", current.optString("title"))
            .put("data", JSONObject(current.optJSONObject("data")?.toString() ?: "{}")))
        block(current)
        current.put("revision", current.optInt("revision") + 1)
        return current
    }

    private fun findTrack(record: JSONObject, trackId: String): JSONObject? {
        val tracks = record.optJSONObject("data")?.optJSONArray("tracks") ?: return null
        for (i in 0 until tracks.length()) {
            val track = tracks.optJSONObject(i) ?: continue
            if (track.optString("id") == trackId) return track
        }
        return null
    }

    private fun findClip(record: JSONObject, clipId: String): Pair<JSONObject, JSONObject>? {
        val tracks = record.optJSONObject("data")?.optJSONArray("tracks") ?: return null
        for (i in 0 until tracks.length()) {
            val track = tracks.optJSONObject(i) ?: continue
            val clips = track.optJSONArray("clips") ?: continue
            for (j in 0 until clips.length()) {
                val clip = clips.optJSONObject(j) ?: continue
                if (clip.optString("id") == clipId) return track to clip
            }
        }
        return null
    }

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
            "workspace_account.performance.record" -> {
                val snapshot = JSONObject()
                    .put("id", "snapshot-${performanceSnapshots.size + 1}")
                    .put("account_id", data.optString("account_id"))
                    .put("period_start", data.optString("period_start"))
                    .put("period_end", data.optString("period_end"))
                    .put("source", data.optString("source"))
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
            "editing.project.create" -> {
                val created = JSONObject()
                    .put("id", "edit-1").put("title", data.optString("title"))
                    .put("revision", 1).put("status", "draft")
                    .put("data", withIds(JSONObject((data.optJSONObject("data") ?: JSONObject()).toString())))
                editingRecord = created
                editingHistory.clear()
                created
            }
            "editing.project.from_scene_plan" -> {
                val video = JSONObject().put("clip_type", "video").put("asset_id", "asset-video-1")
                    .put("title", "Scene visual").put("start_ms", 0).put("duration_ms", 2000)
                    .put("source_in_ms", 0)
                val second = JSONObject().put("clip_type", "video").put("asset_id", "asset-video-1")
                    .put("title", "Scene visual 2").put("start_ms", 2000).put("duration_ms", 3000)
                    .put("source_in_ms", 0)
                val audio = JSONObject().put("clip_type", "audio").put("asset_id", "asset-audio-1")
                    .put("title", "Scene audio").put("start_ms", 0).put("duration_ms", 2000)
                    .put("source_in_ms", 0)
                val data = withIds(JSONObject().put("deliverable_type", "video")
                    .put("tracks", JSONArray()
                        .put(JSONObject().put("name", "Track Visual").put("track_type", "video")
                            .put("clips", JSONArray().put(video).put(second)))
                        .put(JSONObject().put("name", "Track Audio").put("track_type", "audio")
                            .put("clips", JSONArray().put(audio)))))
                val created = JSONObject()
                    .put("id", "edit-1").put("title", data.optString("edit_title", "Edit Project"))
                    .put("revision", 1).put("status", "draft")
                    .put("scene_plan_revision", 3)
                    .put("data", data)
                    .put("scene_plan", JSONObject().put("scene_count", 2)
                        .put("totals", JSONObject().put("scenes", 2).put("accepted", 5).put("rejected", 1)))
                    .put("build", JSONObject().put("build_count", 1)
                        .put("totals", JSONObject().put("scenes", 2).put("accepted", 5).put("rejected", 1)))
                editingRecord = created
                editingHistory.clear()
                created
            }
            "editing.project.builds.list" -> JSONObject().put("builds", JSONArray().put(JSONObject()
                .put("id", "build-001").put("edit_project_id", "edit-1").put("scene_plan_revision", 3)
                .put("created_at", "2026-12-26T10:00:00+00:00")
                .put("manifest", JSONObject().put("totals", JSONObject()
                    .put("scenes", 2).put("accepted", 5).put("rejected", 1)))))
            "render.queue.submit" -> {
                val job = JSONObject()
                    .put("id", "queue-${queueJobs.size + 1}")
                    .put("status", "queued")
                    .put("job_kind", data.optString("job_kind", "timeline"))
                    .put("edit_project_id", data.optString("edit_project_id"))
                    .put("title", "Render job ${queueJobs.size + 1}")
                    .put("preview", data.optBoolean("preview"))
                    .put("error", "").put("output", JSONObject())
                    .put("cancellable", true).put("retryable", false).put("active", true)
                queueJobs.add(0, job)
                JSONObject(job.toString())
            }
            "render.queue.list" -> JSONObject().put("jobs", JSONArray().apply {
                val filter = data.optString("edit_project_id")
                queueJobs.forEach {
                    if (filter.isBlank() || it.optString("edit_project_id") == filter) put(JSONObject(it.toString()))
                }
            })
            "render.queue.get" -> {
                val job = queueJobs.firstOrNull { it.optString("id") == data.optString("id") }
                    ?: throw IllegalArgumentException("missing job")
                JSONObject(job.toString())
            }
            "render.queue.cancel" -> {
                val job = queueJobs.firstOrNull { it.optString("id") == data.optString("id") }
                    ?: throw IllegalArgumentException("missing job")
                job.put("status", "cancelled").put("error", "Dibatalkan pengguna")
                    .put("cancellable", false).put("retryable", true).put("active", false)
                JSONObject(job.toString())
            }
            "render.queue.retry" -> {
                val job = queueJobs.firstOrNull { it.optString("id") == data.optString("id") }
                    ?: throw IllegalArgumentException("missing job")
                job.put("status", "queued").put("error", "")
                    .put("cancellable", true).put("retryable", false).put("active", true)
                JSONObject(job.toString())
            }
            "variant.create" -> {
                val destination = data.optString("destination")
                val labels = mapOf(
                    "youtube_shorts" to "YouTube Shorts", "instagram_reels" to "Instagram Reels",
                    "tiktok" to "TikTok", "youtube_long" to "YouTube",
                    "instagram_feed" to "Instagram Feed", "instagram_carousel" to "Instagram Carousel",
                    "article_document" to "Dokumen Artikel",
                )
                val revision = editingRecord?.optInt("revision") ?: 1
                val record = JSONObject()
                    .put("kind", "csnext_platform_variant")
                    .put("id", "variant-${variantRecords.size + 1}")
                    .put("destination", destination)
                    .put("destination_label", labels[destination] ?: destination)
                    .put("master_edit_id", data.optString("master_edit_id"))
                    .put("captured_master_revision", revision)
                    .put("current_master_revision", revision)
                    .put("stale", false).put("variant_edit_id", "edit-variant-1")
                    .put("warnings", JSONArray()).put("metadata", JSONObject())
                    .put("adaptation", JSONObject())
                variantRecords.add(record)
                JSONObject(record.toString())
            }
            "variant.list" -> JSONObject().put("variants", JSONArray().apply {
                val filter = data.optString("master_edit_id")
                variantRecords.forEach {
                    if (filter.isBlank() || it.optString("master_edit_id") == filter) put(JSONObject(it.toString()))
                }
            })
            "variant.get", "variant.verify" -> {
                val record = variantRecords.firstOrNull { it.optString("id") == data.optString("id") }
                    ?: throw IllegalArgumentException("missing variant")
                JSONObject(record.toString())
            }
            "editing.captions.generate" -> {
                val record = bumpEditing { current ->
                    val dataObj = current.optJSONObject("data") ?: JSONObject()
                    val tracks = dataObj.optJSONArray("tracks") ?: JSONArray()
                    val clips = JSONArray().put(JSONObject()
                        .put("id", "cap-1").put("clip_type", "text")
                        .put("start_ms", 0).put("duration_ms", 1500)
                        .put("properties", JSONObject().put("text", "Narasi pertama")))
                    tracks.put(JSONObject()
                        .put("id", "track-captions").put("name", "Caption otomatis")
                        .put("track_type", "captions").put("enabled", true)
                        .put("muted", false).put("locked", false)
                        .put("order", tracks.length()).put("clips", clips))
                }
                JSONObject()
                    .put("kind", "csnext_caption_generation")
                    .put("edit_project_id", "edit-1")
                    .put("revision", record.optInt("revision"))
                    .put("caption_count", 1)
                    .put("track_id", "track-captions").put("track_name", "Caption otomatis")
                    .put("source_type", "script").put("source_title", "Script workflow")
                    .put("estimated_timing", true).put("speech_recognition_used", false)
                    .put("review_required", true)
                    .put("warnings", JSONArray().put("Waktu caption adalah perkiraan."))
                    .put("captions", JSONArray().put(JSONObject().put("text", "Narasi pertama")))
            }
            "editing.captions.export_srt" -> JSONObject()
                .put("kind", "csnext_caption_srt_export")
                .put("edit_project_id", "edit-1").put("cue_count", 1)
                .put("srt", "1\n00:00:00,000 --> 00:00:01,500\nNarasi pertama\n")
                .put("warnings", JSONArray()).put("review_required", true)
            "editing.captions.list" -> JSONObject().put("captions", JSONArray())
            "editing.project.list" -> JSONObject().put("edit_projects", JSONArray().apply {
                editingRecord?.let { put(JSONObject(it.toString())) }
            })
            "editing.project.get" -> editingRecord ?: throw IllegalArgumentException("missing edit project")
            "editing.project.update" -> {
                val current = editingRecord ?: throw IllegalArgumentException("missing edit project")
                editingHistory.add(JSONObject()
                    .put("revision", current.optInt("revision"))
                    .put("title", current.optString("title"))
                    .put("data", JSONObject(current.optJSONObject("data")?.toString() ?: "{}")))
                current.put("data", withIds(JSONObject((data.optJSONObject("data") ?: JSONObject()).toString())))
                current.put("revision", current.optInt("revision") + 1)
                current
            }
            "editing.clip.split" -> bumpEditing { current ->
                val found = findClip(current, data.optString("clip_id"))
                    ?: throw IllegalArgumentException("missing clip")
                val clips = found.first.optJSONArray("clips") ?: JSONArray()
                val clip = found.second
                val at = data.optInt("at_ms")
                val second = JSONObject(clip.toString())
                second.put("id", "${clip.optString("id")}-b")
                second.put("start_ms", clip.optLong("start_ms") + at)
                second.put("duration_ms", clip.optLong("duration_ms") - at)
                second.put("source_in_ms", clip.optLong("source_in_ms") + at)
                clip.put("duration_ms", at)
                clips.put(second)
            }
            "editing.clip.trim" -> bumpEditing { current ->
                val found = findClip(current, data.optString("clip_id"))
                    ?: throw IllegalArgumentException("missing clip")
                found.second.put("duration_ms", data.optLong("duration_ms"))
            }
            "editing.clip.move" -> bumpEditing { current ->
                val found = findClip(current, data.optString("clip_id"))
                    ?: throw IllegalArgumentException("missing clip")
                val clip = found.second
                val sourceClips = found.first.optJSONArray("clips") ?: JSONArray()
                val remaining = JSONArray()
                for (i in 0 until sourceClips.length()) {
                    val item = sourceClips.optJSONObject(i) ?: continue
                    if (item.optString("id") != clip.optString("id")) remaining.put(item)
                }
                val sourceId = data.optString("track_id")
                val targetId = data.optString("target_track_id").ifBlank { sourceId }
                val target = findTrack(current, targetId) ?: throw IllegalArgumentException("missing target track")
                val targetClips = if (targetId == sourceId) remaining else (target.optJSONArray("clips") ?: JSONArray())
                if (targetId != sourceId) found.first.put("clips", remaining)
                val position = if (data.has("position")) data.optInt("position") else targetClips.length()
                val ordered = JSONArray()
                for (i in 0 until position) ordered.put(targetClips.optJSONObject(i))
                ordered.put(clip)
                for (i in position until targetClips.length()) ordered.put(targetClips.optJSONObject(i))
                var cursor = 0L
                for (i in 0 until ordered.length()) {
                    val item = ordered.optJSONObject(i)
                    item.put("start_ms", cursor)
                    cursor += item.optLong("duration_ms")
                }
                target.put("clips", ordered)
            }
            "editing.clip.remove" -> bumpEditing { current ->
                val found = findClip(current, data.optString("clip_id"))
                    ?: throw IllegalArgumentException("missing clip")
                val clips = found.first.optJSONArray("clips") ?: JSONArray()
                val kept = JSONArray()
                for (i in 0 until clips.length()) {
                    val item = clips.optJSONObject(i) ?: continue
                    if (item.optString("id") != data.optString("clip_id")) kept.put(item)
                }
                found.first.put("clips", kept)
            }
            "editing.clip.add" -> bumpEditing { current ->
                val track = findTrack(current, data.optString("track_id"))
                    ?: throw IllegalArgumentException("missing track")
                val clips = track.optJSONArray("clips") ?: JSONArray()
                clips.put(JSONObject().put("id", "clip-${track.optString("id")}-${clips.length() + 1}")
                    .put("clip_type", data.optString("clip_type"))
                    .put("asset_id", data.optString("asset_id"))
                    .put("title", data.optString("title"))
                    .put("start_ms", data.optLong("start_ms"))
                    .put("duration_ms", data.optLong("duration_ms"))
                    .put("source_in_ms", data.optLong("source_in_ms"))
                    .put("properties", JSONObject((data.optJSONObject("properties") ?: JSONObject()).toString())))
                track.put("clips", clips)
            }
            "editing.clip.update" -> bumpEditing { current ->
                val found = findClip(current, data.optString("clip_id"))
                    ?: throw IllegalArgumentException("missing clip")
                val props = found.second.optJSONObject("properties") ?: JSONObject()
                for (key in listOf("gain_db", "fade_in_ms", "fade_out_ms")) {
                    if (data.has(key)) props.put(key, data.opt(key))
                }
                val patch = data.optJSONObject("properties")
                if (patch != null) {
                    val keys = patch.keys()
                    while (keys.hasNext()) {
                        val key = keys.next()
                        props.put(key, patch.opt(key))
                    }
                }
                found.second.put("properties", props)
                if (data.has("keyframes")) {
                    found.second.put("keyframes", JSONArray(data.optJSONArray("keyframes")?.toString() ?: "[]"))
                }
            }
            "editing.track.add" -> bumpEditing { current ->
                val tracks = current.optJSONObject("data")?.optJSONArray("tracks") ?: JSONArray()
                val trackId = if (tracks.length() == 1) "track-new" else "track-new-${tracks.length() + 1}"
                tracks.put(JSONObject().put("id", trackId)
                    .put("name", data.optString("name").ifBlank { "Track ${tracks.length() + 1}" })
                    .put("track_type", data.optString("track_type"))
                    .put("order", data.optInt("order", tracks.length()))
                    .put("enabled", true).put("muted", false).put("locked", false)
                    .put("clips", JSONArray()))
                current.optJSONObject("data")?.put("tracks", tracks)
            }
            "editing.track.update" -> bumpEditing { current ->
                val track = findTrack(current, data.optString("track_id"))
                    ?: throw IllegalArgumentException("missing track")
                for (key in listOf("enabled", "muted", "locked")) {
                    if (data.has(key)) track.put(key, data.optBoolean(key))
                }
            }
            "editing.revisions.list" -> {
                val current = editingRecord ?: throw IllegalArgumentException("missing edit project")
                val revisions = JSONArray().put(JSONObject()
                    .put("revision", current.optInt("revision"))
                    .put("title", current.optString("title"))
                    .put("data", JSONObject(current.optJSONObject("data")?.toString() ?: "{}")))
                editingHistory.asReversed().forEach { revisions.put(JSONObject(it.toString())) }
                JSONObject().put("revisions", revisions)
            }
            "editing.revision.restore" -> {
                val current = editingRecord ?: throw IllegalArgumentException("missing edit project")
                current.put("revision", current.optInt("revision") + 1)
                current
            }
            "render.create" -> {
                rendered = true
                renderedAssetType = if (data.optString("operation").startsWith("video_")) "video" else "image"
                JSONObject().put("id", "11111111-1111-1111-1111-111111111111")
                    .put("operation", data.optString("operation"))
                    .put("qc", JSONObject().put("passed", true).put("width", 320).put("height", 180)
                        .put("size_bytes", 5000).put("duration_seconds", 2.5))
                    .put("output", JSONObject().put("asset_id", "asset-render-1")
                        .put("title", "Render sampel").put("asset_type", renderedAssetType))
            }
            "render.verify" -> JSONObject().put("verified", true)
                .put("output_asset_id", "asset-render-1")
            "render.timeline" -> {
                val current = editingRecord ?: throw IllegalArgumentException("missing edit project")
                rendered = true
                renderedAssetType = "video"
                JSONObject().put("id", "22222222-2222-2222-2222-222222222222")
                    .put("kind", "csnext_timeline_render").put("operation", "timeline_sequence")
                    .put("edit_project_id", data.optString("edit_project_id"))
                    .put("rendered_revision", current.optInt("revision"))
                    .put("audio_included", true)
                    .put("qc", JSONObject().put("passed", true).put("width", 320).put("height", 180)
                        .put("size_bytes", 4000).put("duration_seconds", 2.0).put("clip_count", 2)
                        .put("has_audio", true).put("audio_expected", true)
                        .put("audio_source_count", 2).put("audio_codec", "aac")
                        .put("audio_peak_dbfs", -1.5).put("audio_clipping", false)
                        .put("audio_integrated_lufs", -15.8).put("audio_loudness_target_lufs", -16.0))
                    .put("audio_mix", JSONObject().put("loudness_target_lufs", -16.0)
                        .put("ducking", JSONObject().put("applied", true)))
                    .put("output", JSONObject().put("asset_id", "asset-render-1")
                        .put("title", "Timeline Edit Project").put("asset_type", "video"))
            }
            "render.timeline.verify" -> JSONObject().put("verified", true)
                .put("stale", false)
                .put("output_asset_id", "asset-render-1")
                .put("rendered_revision", editingRecord?.optInt("revision") ?: 1)
                .put("current_revision", editingRecord?.optInt("revision") ?: 1)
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

    private fun studioPrefs() = ApplicationProvider.getApplicationContext<Context>()
        .getSharedPreferences("studio-settings", Context.MODE_PRIVATE)

    private fun launchLibrary() {
        scenario?.close()
        val context = ApplicationProvider.getApplicationContext<Context>()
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
        throw AssertionError("Text not found within ${timeoutMs}ms: $text")
    }

    @Test
    fun editingProjectCreatesTimelineAppendsClipAndRestoresRevision() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_asset_asset-video-1").performScrollTo().performClick()
        compose.onNodeWithTag("editing_create").performScrollTo().performClick()
        waitForText("Edit Project tersimpan", substring = true)
        compose.onNodeWithTag("editing_append_edit-1").performScrollTo().performClick()
        waitForText("Clip ditambahkan", substring = true)
        val update = recordedActions.last { it.first == "editing.project.update" }
        val tracks = update.second.optJSONObject("data")?.optJSONArray("tracks")
        assertEquals(1, tracks?.length())
        assertEquals(2, tracks?.optJSONObject(0)?.optJSONArray("clips")?.length())
        assertEquals(5000L, tracks?.optJSONObject(0)?.optJSONArray("clips")?.optJSONObject(1)?.optLong("start_ms"))
        compose.onNodeWithTag("editing_history_edit-1").performScrollTo().performClick()
        waitForText("Pulihkan revisi 1")
        compose.onNodeWithTag("editing_restore_1").performScrollTo().performClick()
        waitForText("Revisi 1 dipulihkan", substring = true)
        assertTrue(recordedActions.any { it.first == "editing.revision.restore" })

        // Render the contiguous visual sequence and verify the stored output.
        compose.onNodeWithTag("editing_render_edit-1").performScrollTo().performClick()
        waitForText("verifikasi OK", substring = true)
        waitForText("media baru: asset-render-1", substring = true)
        waitForText("audio aac dari 2 sumber", substring = true)
        waitForText("puncak -1.5 dBFS", substring = true)
        waitForText("loudness -15.8 LUFS (target -16.0 LUFS)", substring = true)
        waitForText("ducking aktif", substring = true)
        val timelineCall = recordedActions.last { it.first == "render.timeline" }
        assertEquals("edit-1", timelineCall.second.optString("edit_project_id"))
        assertTrue(recordedActions.any { it.first == "render.timeline.verify" })

        // Preview uses the same renderer with preview flag and bounded duration.
        compose.onNodeWithTag("editing_preview_edit-1").performScrollTo().performClick()
        waitForText("Preview 5 dtk · QC lulus", substring = true)
        val previewCall = recordedActions.last { it.first == "render.timeline" }.second
        assertEquals("edit-1", previewCall.optString("edit_project_id"))
        assertTrue(previewCall.optBoolean("preview"))
        assertEquals(5000, previewCall.optInt("preview_duration_ms"))
    }

    @Test
    fun editingQueueVariantsAndCaptionsWorkThroughTheBridgeContract() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_asset_asset-video-1").performScrollTo().performClick()
        compose.onNodeWithTag("editing_create").performScrollTo().performClick()
        waitForText("Edit Project tersimpan", substring = true)

        // Submit a queued render, cancel it, retry it, then reload the queue.
        compose.onNodeWithTag("editing_queue_edit-1").performScrollTo().performClick()
        waitForText("Render job queue-1", substring = true)
        val submit = recordedActions.last { it.first == "render.queue.submit" }.second
        assertEquals("timeline", submit.optString("job_kind"))
        assertEquals("edit-1", submit.optString("edit_project_id"))
        compose.onNodeWithTag("editing_queue_cancel_queue-1").performScrollTo().performClick()
        waitForText("Render job queue-1…: cancelled.", substring = true)
        compose.onNodeWithTag("editing_queue_retry_queue-1").performScrollTo().performClick()
        waitForText("Render job queue-1… diulang: queued.", substring = true)
        compose.onNodeWithTag("editing_queue_refresh").performScrollTo().performClick()
        waitForText("1 render job dimuat.", substring = true)

        // Create a platform variant and show its staleness state.
        compose.onNodeWithTag("editing_variant_destination").performScrollTo()
        compose.onNodeWithTag("editing_variant_edit-1").performScrollTo().performClick()
        waitForText("Varian YouTube Shorts dibuat", substring = true)
        waitForText("YouTube Shorts · edit-var…", substring = true)
        val variant = recordedActions.last { it.first == "variant.create" }.second
        assertEquals("edit-1", variant.optString("master_edit_id"))
        assertEquals("youtube_shorts", variant.optString("destination"))

        // Generate estimated captions from the Script and show the new track.
        compose.onNodeWithTag("editing_generate_captions").performScrollTo().performClick()
        waitForText("1 caption dari script \"Script workflow\"", substring = true)
        waitForText("perlu ditinjau", substring = true)
        waitForText("Caption otomatis", substring = true)
        val captions = recordedActions.last { it.first == "editing.captions.generate" }.second
        assertEquals("edit-1", captions.optString("id"))
    }

    @Test
    fun editingTimelineManagesClipsAndTracksThroughTheBridgeContract() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_asset_asset-video-1").performScrollTo().performClick()
        compose.onNodeWithTag("editing_create").performScrollTo().performClick()
        waitForText("Edit Project tersimpan", substring = true)
        compose.onNodeWithTag("editing_append_edit-1").performScrollTo().performClick()
        waitForText("Clip ditambahkan", substring = true)
        compose.onNodeWithTag("editing_timeline_edit-1").performScrollTo().performClick()
        waitForText("Timeline · revisi", substring = true)

        // Select the first clip, split it at 2 s, then trim it to 1 s.
        compose.onNodeWithTag("editing_clip_clip-1-1").performScrollTo().performClick()
        waitForText("Clip terpilih", substring = true)
        compose.onNodeWithTag("editing_split_at").performScrollTo().performTextInput("2")
        compose.onNodeWithTag("editing_split").performScrollTo().performClick()
        waitForText("Clip dipecah 2000 ms", substring = true)
        val split = recordedActions.last { it.first == "editing.clip.split" }.second
        assertEquals("track-1", split.optString("track_id"))
        assertEquals("clip-1-1", split.optString("clip_id"))
        assertEquals(2000, split.optInt("at_ms"))

        compose.onNodeWithTag("editing_trim_duration").performScrollTo().performTextInput("1")
        compose.onNodeWithTag("editing_trim").performScrollTo().performClick()
        waitForText("Durasi clip menjadi 1000 ms", substring = true)
        val trim = recordedActions.last { it.first == "editing.clip.trim" }.second
        assertEquals(1000, trim.optInt("duration_ms"))
        assertTrue(trim.optBoolean("ripple"))

        // Set clip audio gain and fades through the update action.
        compose.onNodeWithTag("editing_clip_gain").performScrollTo().performTextInput("-6")
        compose.onNodeWithTag("editing_clip_fade_in").performScrollTo().performTextInput("0.5")
        compose.onNodeWithTag("editing_clip_fade_out").performScrollTo().performTextInput("0.25")
        compose.onNodeWithTag("editing_clip_update").performScrollTo().performClick()
        waitForText("Audio clip diperbarui", substring = true)
        val clipUpdate = recordedActions.last { it.first == "editing.clip.update" }.second
        assertEquals("clip-1-1", clipUpdate.optString("clip_id"))
        assertEquals(-6.0, clipUpdate.optDouble("gain_db"), 0.001)
        assertEquals(500, clipUpdate.optLong("fade_in_ms"))
        assertEquals(250, clipUpdate.optLong("fade_out_ms"))

        // Add a gain_db keyframe to the selected clip through editing.clip.update.
        compose.onNodeWithTag("editing_keyframe_prop_gain_db").performScrollTo().performClick()
        compose.onNodeWithTag("editing_keyframe_time").performScrollTo().performTextInput("0.5")
        compose.onNodeWithTag("editing_keyframe_value").performScrollTo().performTextInput("-3")
        compose.onNodeWithTag("editing_keyframe_interpolation").performScrollTo().performTextReplacement("ease_in")
        compose.onNodeWithTag("editing_add_keyframe").performScrollTo().performClick()
        waitForText("Keyframe gain_db ditambahkan pada 500 ms", substring = true)
        val keyframeUpdate = recordedActions.last { it.first == "editing.clip.update" }.second
        val keyframes = keyframeUpdate.optJSONArray("keyframes")
        assertEquals(1, keyframes?.length())
        assertEquals("gain_db", keyframes?.optJSONObject(0)?.optString("property"))
        assertEquals(500, keyframes?.optJSONObject(0)?.optInt("time_ms"))
        assertEquals(-3.0, keyframes?.optJSONObject(0)?.optDouble("value") ?: 0.0, 0.001)
        assertEquals("ease_in", keyframes?.optJSONObject(0)?.optString("interpolation"))

        // Save a loudness target into the edit settings as a new revision.
        compose.onNodeWithTag("editing_loudness_target").performScrollTo().performTextInput("-16")
        compose.onNodeWithTag("editing_apply_loudness").performScrollTo().performClick()
        waitForText("Target loudness -16.0 LUFS disimpan", substring = true)
        val loudnessUpdate = recordedActions.last { it.first == "editing.project.update" }.second
        assertEquals(-16.0, loudnessUpdate.optJSONObject("data")?.optJSONObject("settings")
            ?.optDouble("loudness_target_lufs") ?: 0.0, 0.001)

        // Reorder the selected clip upward (later) in its track.
        compose.onNodeWithTag("editing_clip_later_clip-1-1").performScrollTo().performClick()
        waitForText("Clip dipindah ke posisi", substring = true)
        val move = recordedActions.last { it.first == "editing.clip.move" }.second
        assertEquals(1, move.optInt("position"))

        // Mute the visual track, then add an empty video track and move the clip there.
        compose.onNodeWithTag("editing_track_mute_track-1").performScrollTo().performClick()
        waitForText("Track diperbarui: muted=ya", substring = true)
        compose.onNodeWithTag("editing_new_track_video").performScrollTo().performClick()
        compose.onNodeWithTag("editing_track_add").performScrollTo().performClick()
        waitForText("Track kosong video ditambahkan.", substring = true)
        compose.onNodeWithTag("editing_move_to_track-new").performScrollTo().performClick()
        waitForText("Clip dipindah ke track lain", substring = true)
        val crossMove = recordedActions.last { it.first == "editing.clip.move" }.second
        assertEquals("track-new", crossMove.optString("target_track_id"))

        // Remove the selected clip and confirm the clip list shrinks.
        compose.onNodeWithTag("editing_remove").performScrollTo().performClick()
        waitForText("Clip dihapus", substring = true)
        assertTrue(recordedActions.any { it.first == "editing.clip.remove" })
        val added = recordedActions.last { it.first == "editing.track.add" }.second
        assertEquals("video", added.optString("track_type"))
    }

    @Test
    fun scenePlanBuildShowsBuildSummaryHistoryAndRenderedOutput() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_build_scene_plan").performScrollTo().performClick()
        waitForText("Build dari Scene Plan revisi 3", substring = true)
        waitForText("5 media diterima", substring = true)
        waitForText("build ke-1", substring = true)
        val buildCall = recordedActions.last { it.first == "editing.project.from_scene_plan" }
        assertEquals("ws-1", buildCall.second.optString("workspace_id"))
        assertEquals("pr-1", buildCall.second.optString("project_id"))

        compose.onNodeWithTag("editing_builds_edit-1").performScrollTo().performClick()
        waitForText("build-001 · Scene Plan revisi 3", substring = true)
        waitForText("1 build dari Scene Plan.")

        compose.onNodeWithTag("editing_render_edit-1").performScrollTo().performClick()
        waitForText("verifikasi OK", substring = true)
        waitForText("media baru: asset-render-1", substring = true)
        compose.onNodeWithTag("editing_play_output").performScrollTo()
        assertTrue(recordedActions.any { it.first == "render.timeline.verify" })
    }

    @Test
    fun editingTimelineAddsTextAndOverlayLayersThroughTheBridgeContract() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_asset_asset-video-1").performScrollTo().performClick()
        compose.onNodeWithTag("editing_create").performScrollTo().performClick()
        waitForText("Edit Project tersimpan", substring = true)
        compose.onNodeWithTag("editing_timeline_edit-1").performScrollTo().performClick()
        waitForText("Timeline · revisi", substring = true)

        compose.onNodeWithTag("editing_text_content").performScrollTo().performTextInput("Halo")
        compose.onNodeWithTag("editing_add_text").performScrollTo().performClick()
        waitForText("Teks ditambahkan", substring = true)
        val textAdd = recordedActions.last { it.first == "editing.clip.add" }.second
        assertEquals("text", textAdd.optString("clip_type"))
        assertEquals("Halo", textAdd.optJSONObject("properties")?.optString("text"))
        assertTrue(recordedActions.any { it.first == "editing.track.add" && it.second.optString("track_type") == "text" })

        compose.onNodeWithTag("editing_overlay_scale").performScrollTo().performTextInput("0.5")
        compose.onNodeWithTag("editing_add_overlay").performScrollTo().performClick()
        waitForText("Overlay video ditambahkan", substring = true)
        val overlayAdd = recordedActions.last { it.first == "editing.clip.add" }.second
        assertEquals("video", overlayAdd.optString("clip_type"))
        assertEquals(0.5, overlayAdd.optJSONObject("properties")?.optDouble("scale") ?: 0.0, 0.001)

        compose.onNodeWithTag("editing_clip_clip-track-new-3-1").performScrollTo().performClick()
        waitForText("Clip terpilih", substring = true)
        compose.onNodeWithTag("editing_visual_scale").performScrollTo().performTextReplacement("0.25")
        compose.onNodeWithTag("editing_clip_update_visual").performScrollTo().performClick()
        waitForText("Properti overlay diperbarui", substring = true)
        val visualUpdate = recordedActions.last { it.first == "editing.clip.update" }.second
        assertEquals(0.25, visualUpdate.optJSONObject("properties")?.optDouble("scale") ?: 0.0, 0.001)
    }

    @Test
    fun libraryRecoversSavedEditProjectAndRenderedOutputAfterRestart() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_asset_asset-video-1").performScrollTo().performClick()
        compose.onNodeWithTag("editing_create").performScrollTo().performClick()
        waitForText("Edit Project tersimpan", substring = true)
        compose.onNodeWithTag("editing_render_edit-1").performScrollTo().performClick()
        waitForText("verifikasi OK", substring = true)
        assertEquals("edit-1", studioPrefs().getString("edit_project_id", ""))
        assertEquals("asset-render-1", studioPrefs().getString("edit_output_asset_id_pr-1", ""))
        assertEquals("video/mp4", studioPrefs().getString("edit_output_mime_pr-1", ""))

        recordedActions.clear()
        launchLibrary()
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_load").performScrollTo().performClick()
        waitForText("Timeline · revisi", substring = true)
        assertTrue(recordedActions.any { it.first == "editing.project.get" && it.second.optString("id") == "edit-1" })
        compose.onNodeWithTag("editing_play_output").performScrollTo().assertIsEnabled()
        assertEquals("edit-1", studioPrefs().getString("edit_project_id", ""))
        assertEquals("asset-render-1", studioPrefs().getString("edit_output_asset_id_pr-1", ""))
    }

    @Test
    fun libraryClearsStaleSavedEditProjectWhenItNoLongerExists() {
        studioPrefs().edit().putString("edit_project_id", "edit-missing").commit()
        launchLibrary()
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Edit").performClick()
        compose.onNodeWithTag("editing_load").performScrollTo().performClick()
        waitForText("0 Edit Project.")
        assertEquals("", studioPrefs().getString("edit_project_id", ""))
        assertTrue(recordedActions.none {
            it.first == "editing.project.get" && it.second.optString("id") == "edit-missing"
        })
    }

    @Test
    fun videoSpeedControlCallsTheBridgeWithValidatedSpeedAndRefreshesMedia() {
        includeVideo = true
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Foto sampel")
        compose.onAllNodesWithText("Media")[0].performClick()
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
    fun performanceWorkspaceLoadsLinkedAccountAndRecordsManualSnapshot() {
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Akun").performClick()
        compose.onNodeWithText("Muat akun tertaut").performScrollTo().performClick()
        waitForText("Channel utama", substring = true)
        compose.onNodeWithTag("performance_period_start").performScrollTo().performTextInput("2026-12-01")
        compose.onNodeWithTag("performance_period_end").performScrollTo().performTextInput("2026-12-08")
        compose.onNodeWithTag("performance_views").performScrollTo().performTextInput("1200")
        compose.onNodeWithTag("performance_save").performScrollTo().performClick()
        waitForText("Snapshot performa tersimpan.")
        waitForText("Snapshot tersimpan: 1", substring = true)
        waitForText("views=1200", substring = true)
        val record = recordedActions.last { it.first == "workspace_account.performance.record" }
        assertEquals("account-1", record.second.optString("account_id"))
        assertEquals("2026-12-01", record.second.optString("period_start"))
        assertEquals(1200, record.second.optJSONObject("metrics")?.optInt("views"))
        assertEquals("manual", record.second.optString("source"))
        assertTrue(recordedActions.any { it.first == "workspace_account.performance.trend" })
    }

    @Test
    fun galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract() {
        waitForText("Galeri & aktivitas")
        compose.onNodeWithText("Muat semua").performClick()
        waitForText("Naskah kopi")
        waitForText("Foto sampel")
        compose.onNodeWithText("Antrean").performClick()
        waitForText("Riset kopi")

        // Jobs detail is loaded when a Job row is clicked.
        compose.onNodeWithText("Riset kopi").performScrollTo().performClick()
        waitForText("Detail Job dimuat.")

        // Open the render form for the image asset and request a 320px scale.
        compose.onNodeWithText("Media").performScrollTo().performClick()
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
