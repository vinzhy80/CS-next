package app.csnext.diagnostic

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay

private val Ink = Color(0xFF202522)
private val Muted = Color(0xFF69736D)
private val Paper = Color(0xFFF7F8F5)
private val Line = Color(0xFFE4E8E2)
private val Accent = Color(0xFF315C4A)

class HomeActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(247, 248, 245)
        window.navigationBarColor = android.graphics.Color.rgb(247, 248, 245)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility =
            android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or
            android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR

        setContent {
            MaterialTheme(colorScheme = lightColorScheme(
                primary = Accent,
                onPrimary = Color.White,
                background = Paper,
                surface = Color.White,
                onSurface = Ink,
                onBackground = Ink,
                outline = Line
            )) {
                FreshStudioHome(
                    onStart = { startLocalRuntime() },
                    onOpenRuntime = { openRuntimeSettings() }
                )
            }
        }
        if (!RuntimeSetup.isRuntimeReady(this)) startLocalRuntime()
        else startBridge()
    }

    private fun startLocalRuntime() {
        RuntimeProvisioningService.requestStart(this)
    }

    private fun startBridge() {
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val token = prefs.getString("bridge_token", "").orEmpty()
        if (token.length >= 32) {
            val intent = Intent(this, CsBridgeService::class.java).setAction(CsBridgeService.ACTION_START)
            androidx.core.content.ContextCompat.startForegroundService(this, intent)
        }
    }

    private fun openRuntimeSettings() {
        val intent = Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
            .setData(android.net.Uri.parse("package:$packageName"))
        startActivity(intent)
    }
}

@androidx.compose.runtime.Composable
private fun FreshStudioHome(onStart: () -> Unit, onOpenRuntime: () -> Unit) {
    var snapshot by remember { mutableStateOf(RuntimeStatusStore.Snapshot(null, "", "", 0L)) }
    var bridge by remember { mutableStateOf("" to "") }
    LaunchedEffect(Unit) {
        while (true) {
            snapshot = RuntimeStatusStore.read(androidx.compose.ui.platform.LocalContext.current)
            bridge = RuntimeStatusStore.readBridge(androidx.compose.ui.platform.LocalContext.current)
            delay(1200)
        }
    }
    val context = androidx.compose.ui.platform.LocalContext.current
    Surface(modifier = Modifier.fillMaxSize(), color = Paper) {
        Column(
            modifier = Modifier.fillMaxSize().padding(horizontal = 24.dp, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(22.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("CS-next", fontSize = 25.sp, fontWeight = FontWeight.SemiBold, color = Ink)
                    Text("CONTENT STUDIO", fontSize = 10.sp, letterSpacing = 2.sp, color = Muted)
                }
                Text("LOCAL", fontSize = 10.sp, letterSpacing = 1.5.sp, color = Accent, fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(8.dp))
            Text("Ruang kerja kreatif", fontSize = 28.sp, lineHeight = 34.sp, fontWeight = FontWeight.Medium, color = Ink)
            Text(
                "Tempat untuk mengembangkan ide, riset, merancang, dan menyiapkan konten.",
                fontSize = 14.sp, lineHeight = 21.sp, color = Muted
            )
            Column(
                modifier = Modifier.fillMaxWidth().background(Color.White, RoundedCornerShape(16.dp))
                    .padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Text("LINGKUNGAN LOKAL", fontSize = 10.sp, letterSpacing = 1.4.sp, color = Muted, fontWeight = FontWeight.SemiBold)
                Text(
                    when {
                        RuntimeSetup.isRuntimeReady(context) && bridge.first == "running" -> "Siap digunakan"
                        snapshot.phase == RuntimeStatusStore.Phase.FAILED -> "Penyiapan memerlukan perhatian"
                        snapshot.phase == RuntimeStatusStore.Phase.RUNNING -> "Menyiapkan lingkungan"
                        RuntimeSetup.isRuntimeReady(context) -> "Menyalakan layanan lokal"
                        else -> "Menyiapkan lingkungan pertama kali"
                    },
                    fontSize = 17.sp, fontWeight = FontWeight.Medium, color = Ink
                )
                Text(
                    snapshot.error.ifBlank { snapshot.message.ifBlank { bridge.second.ifBlank { "CS-next menjalankan mesin kerja di perangkat ini." } } },
                    fontSize = 13.sp, lineHeight = 19.sp, color = Muted
                )
                Button(
                    onClick = onStart,
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Accent)
                ) {
                    Text(if (snapshot.phase == RuntimeStatusStore.Phase.FAILED) "Coba lagi" else "Periksa lingkungan")
                }
            }
            Spacer(Modifier.weight(1f))
            Text("Workspace dan alur produksi akan tersedia setelah fondasi baru diimplementasikan.", fontSize = 12.sp, lineHeight = 18.sp, color = Muted)
        }
    }
}
