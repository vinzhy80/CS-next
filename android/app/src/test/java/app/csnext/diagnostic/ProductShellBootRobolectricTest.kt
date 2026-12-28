package app.csnext.diagnostic

import android.content.Context
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket

/**
 * JVM screen test (no device): when Bridge startup cannot succeed, the
 * product shell shows the persisted provisioning failure, the missing
 * components, and a retry control instead of a generic message.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34], qualifiers = "w411dp-h891dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ProductShellBootRobolectricTest {
    @get:Rule(order = 0)
    val compose = createEmptyComposeRule()

    private var scenario: ActivityScenario<ProductShellActivity>? = null

    @After
    fun tearDown() {
        scenario?.close()
        RuntimeProvisioningService.isRunning = false
    }

    private fun unusedLoopbackPort(): Int {
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { return it.localPort }
    }

    private fun waitFor(timeoutMs: Long = 15_000, predicate: () -> Boolean): Boolean {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            shadowOf(Looper.getMainLooper()).idle()
            compose.waitForIdle()
            if (predicate()) return true
            Thread.sleep(50)
        }
        return predicate()
    }

    @Test
    fun failedProvisioningShowsReasonMissingComponentsAndRetry() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        File(context.filesDir, "runtime-provisioning.json").delete()
        File(context.filesDir, "runtime-bridge.json").delete()
        context.getSharedPreferences(CsBridgeService.PREFS, Context.MODE_PRIVATE).edit()
            .putString("bridge_url", "http://127.0.0.1:${unusedLoopbackPort()}")
            .putString("bridge_token", "0123456789abcdef0123456789abcdef")
            .commit()
        context.getSharedPreferences("studio-settings", Context.MODE_PRIVATE).edit().clear().commit()
        RuntimeStatusStore.write(
            context,
            RuntimeStatusStore.Phase.FAILED,
            "Mengunduh Cybara v1.0.2628 Linux ARM64…",
            "Unduhan Cybara gagal: HTTP 503"
        )

        scenario = ActivityScenario.launch(Intent(context, ProductShellActivity::class.java))
        compose.waitForIdle()

        assertTrue(
            "failure screen was not shown",
            waitFor {
                compose.onAllNodes(hasText("Ruang kerja belum siap")).fetchSemanticsNodes().isNotEmpty()
            }
        )
        assertTrue(
            "provisioning reason was not shown",
            compose.onAllNodes(hasText("Unduhan Cybara gagal: HTTP 503", substring = true))
                .fetchSemanticsNodes().isNotEmpty()
        )
        assertTrue(
            "missing components were not listed",
            compose.onAllNodes(hasText("Komponen belum lengkap:", substring = true))
                .fetchSemanticsNodes().isNotEmpty()
        )
        assertTrue(
            "retry button is missing",
            compose.onAllNodes(hasText("Lanjutkan penyiapan") and hasClickAction()).fetchSemanticsNodes().isNotEmpty()
        )
        val started = shadowOf(RuntimeEnvironment.getApplication()).nextStartedService
        assertTrue(
            "provisioning service was not requested: $started",
            started != null && started.component?.className == RuntimeProvisioningService::class.java.name
        )
        // Retry asks for provisioning again and returns to the same visible error.
        compose.onNodeWithText("Lanjutkan penyiapan").performClick()
        compose.waitForIdle()
        assertTrue(
            waitFor {
                compose.onAllNodes(hasText("Ruang kerja belum siap")).fetchSemanticsNodes().isNotEmpty()
            }
        )
    }
}
