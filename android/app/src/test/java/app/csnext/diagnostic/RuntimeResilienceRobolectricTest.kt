package app.csnext.diagnostic

import android.app.Notification
import android.content.Context
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * JVM/Robolectric coverage for runtime resilience: readiness diagnosis,
 * durable provisioning state, the foreground provisioning service, and
 * Bridge failure reporting. No device is used.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34])
class RuntimeResilienceRobolectricTest {
    private lateinit var context: Context
    private lateinit var controller: org.robolectric.android.controller.ServiceController<RuntimeProvisioningService>

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        File(context.filesDir, "runtime-provisioning.json").delete()
        File(context.filesDir, "runtime-bridge.json").delete()
        File(context.filesDir, "logs").deleteRecursively()
        RuntimeProvisioningService.isRunning = false
    }

    @After
    fun tearDown() {
        RuntimeProvisioningService.provisionRunner = { ctx, log -> RuntimeSetup.ensureRuntime(ctx, log) }
        RuntimeProvisioningService.isRunning = false
    }

    private fun createReadyRuntimeFiles() {
        val files = context.filesDir
        val prefix = File(files, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        listOf(
            File(prefix, "bin/bash"),
            File(prefix, "bin/proot"),
            File(prefix, "libexec/proot/loader"),
            File(rootfs, "etc/os-release"),
            File(files, "csengine/engine/bridge.py"),
            File(files, "cybara/cybara"),
            File(files, "runtime-ready-v1")
        ).forEach { file ->
            file.parentFile?.mkdirs()
            file.writeText("x", Charsets.UTF_8)
            file.setExecutable(true, true)
        }
    }

    private fun startService(): RuntimeProvisioningService {
        val intent = Intent(context, RuntimeProvisioningService::class.java)
            .setAction(RuntimeProvisioningService.ACTION_START)
        controller = Robolectric.buildService(RuntimeProvisioningService::class.java, intent)
            .create()
            .startCommand(0, 1)
        return controller.get()
    }

    private fun waitUntil(timeoutMs: Long = 5_000, condition: () -> Boolean): Boolean {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            if (condition()) return true
            Thread.sleep(25)
        }
        return condition()
    }

    @Test
    fun checklistReportsMissingComponentsUntilRuntimeFilesExist() {
        val before = RuntimeRecovery.checklist(context)
        assertEquals(5, before.size)
        assertTrue(before.none { it.ready })
        assertFalse(RuntimeSetup.isRuntimeReady(context))
        val text = RuntimeRecovery.provisioningFailureText(context, "Unduhan Cybara gagal: HTTP 503")
        assertTrue(text.contains("Unduhan Cybara gagal: HTTP 503"))
        assertTrue(text.contains("Komponen belum lengkap:"))
        assertTrue(text.contains("Mesin CS (Python)"))

        createReadyRuntimeFiles()

        val after = RuntimeRecovery.checklist(context)
        assertTrue(after.all { it.ready })
        assertTrue(RuntimeSetup.isRuntimeReady(context))
        assertTrue(RuntimeRecovery.missingComponents(context).isEmpty())
    }

    @Test
    fun bridgeFailureTextIncludesBridgeStateLastLogLineAndTokenProblem() {
        val logs = File(context.filesDir, "logs/cs-bridge.log").apply { parentFile?.mkdirs() }
        logs.writeText(
            "[2026-12-27 10:00:00] started CS-next Bridge process on 127.0.0.1:8765\n" +
                "[2026-12-27 10:00:03] FAIL: Bridge token is missing or shorter than 32 characters\n" +
                "[2026-12-27 10:00:04] bridge exited with code 1\n",
            Charsets.UTF_8
        )
        RuntimeStatusStore.writeBridge(context, "failed", "Token layanan lokal hilang")
        val text = RuntimeRecovery.bridgeFailureText(
            context, "http://127.0.0.1:8765", 8765, "short"
        )
        assertTrue(text.contains("belum merespons di http://127.0.0.1:8765"))
        assertTrue(text.contains("Token layanan lokal hilang atau terlalu pendek"))
        assertTrue(text.contains("Status layanan: Token layanan lokal hilang"))
        // The last FAIL line wins over older log lines.
        assertTrue(text.contains("Log terakhir: [2026-12-27 10:00:03] FAIL: Bridge token is missing"))
        assertFalse(text.contains("bridge exited with code 1"))
        assertTrue(text.contains("Tekan Coba lagi"))
    }

    @Test
    fun provisioningServicePublishesProgressNotificationAndPersistsReadyState() {
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        RuntimeProvisioningService.provisionRunner = { _, log ->
            log("Mengunduh komponen lokal…")
            log("Memasang sistem Debian ARM64…")
            started.countDown()
            release.await(10, TimeUnit.SECONDS)
            log("Runtime lokal siap.")
        }
        val service = startService()
        try {
            assertTrue("provision runner did not start", started.await(5, TimeUnit.SECONDS))
            assertTrue(
                waitUntil { RuntimeStatusStore.read(context).message == "Memasang sistem Debian ARM64…" }
            )
            assertTrue(RuntimeProvisioningService.isRunning)
            val running = RuntimeStatusStore.read(context)
            assertEquals(RuntimeStatusStore.Phase.RUNNING, running.phase)
            assertNotNull("foreground notification was not posted", shadowOf(service).lastForegroundNotification)
            val manager = context.getSystemService(android.app.NotificationManager::class.java)
            val notification = shadowOf(manager).getNotification(RuntimeProvisioningService.NOTIFICATION_ID)
            assertNotNull("progress notification was not updated", notification)
            val notificationText = notification.extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
            assertTrue("notification text was: $notificationText", notificationText.contains("Menyiapkan komponen lokal") || notificationText.contains("Memasang sistem Debian ARM64"))

            release.countDown()
            assertTrue("service did not finish", waitUntil { !RuntimeProvisioningService.isRunning })
            val finished = RuntimeStatusStore.read(context)
            assertEquals(RuntimeStatusStore.Phase.READY, finished.phase)
            assertEquals("Runtime lokal siap.", finished.message)
        } finally {
            release.countDown()
            if (::controller.isInitialized) controller.destroy()
        }
    }

    @Test
    fun provisioningServicePersistsFailureMessageAndLastStep() {
        RuntimeProvisioningService.provisionRunner = { _, log ->
            log("Mengunduh komponen lokal…")
            throw IllegalStateException("Unduhan Cybara gagal: HTTP 503")
        }
        startService()
        try {
            assertTrue("service did not finish", waitUntil { !RuntimeProvisioningService.isRunning })
            val failed = RuntimeStatusStore.read(context)
            assertEquals(RuntimeStatusStore.Phase.FAILED, failed.phase)
            assertEquals("Mengunduh komponen lokal…", failed.message)
            assertEquals("Unduhan Cybara gagal: HTTP 503", failed.error)
            val diagnosis = RuntimeRecovery.provisioningFailureText(context, failed.error)
            assertTrue(diagnosis.contains("Unduhan Cybara gagal: HTTP 503"))
            assertTrue(diagnosis.contains("Komponen belum lengkap:"))
        } finally {
            if (::controller.isInitialized) controller.destroy()
        }
    }

    @Test
    fun stoppedProvisioningServiceLeavesRunningStateForResume() {
        val started = CountDownLatch(1)
        RuntimeProvisioningService.provisionRunner = { _, log ->
            log("Memasang sistem Debian ARM64…")
            started.countDown()
            Thread.sleep(60_000)
        }
        startService()
        try {
            assertTrue(started.await(5, TimeUnit.SECONDS))
            assertTrue(RuntimeProvisioningService.isRunning)
            controller.destroy()
            assertFalse(RuntimeProvisioningService.isRunning)
            Thread.sleep(200)
            val snapshot = RuntimeStatusStore.read(context)
            assertEquals(RuntimeStatusStore.Phase.RUNNING, snapshot.phase)
            assertTrue(RuntimeRecovery.interruptedProvisioningText(context).contains("terhenti sebelum selesai"))
        } finally {
            if (::controller.isInitialized) controller.destroy()
        }
    }
}
