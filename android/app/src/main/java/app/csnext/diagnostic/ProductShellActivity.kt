package app.csnext.diagnostic

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/**
 * Minimal Compose product shell that reuses the verified authenticated Bridge
 * path. It reads the saved Bridge URL/token, checks health, and lists
 * Workspaces. This is the first product-facing screen on top of the verified
 * runtime; it does not replace the diagnostic app.
 */
class ProductShellActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val initialUrl = prefs.getString("bridge_url", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765"
        val initialToken = prefs.getString("bridge_token", "") ?: ""
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    ProductShell(initialUrl, initialToken)
                }
            }
        }
    }

    @Composable
    private fun ProductShell(initialUrl: String, initialToken: String) {
        var url by remember { mutableStateOf(initialUrl) }
        var token by remember { mutableStateOf(initialToken) }
        var status by remember { mutableStateOf("Bridge not checked yet.") }
        val workspaces = remember { mutableStateListOf<String>() }
        val scope = rememberCoroutineScope()

        Column(modifier = Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("CS-next Studio", style = MaterialTheme.typography.headlineSmall)
            OutlinedTextField(value = url, onValueChange = { url = it }, label = { Text("Bridge URL") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(
                value = token, onValueChange = { token = it }, label = { Text("Bridge token") },
                visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth()
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {
                    scope.launch {
                        status = "Checking Bridge…"
                        workspaces.clear()
                        try {
                            val client = CsBridgeClient(url.trim(), token.trim())
                            val health = withContext(Dispatchers.IO) { client.health() }
                            val ready = health.optBoolean("bridge_ready")
                            status = if (ready) "Bridge ready" else "Bridge not ready"
                            val data = withContext(Dispatchers.IO) {
                                client.execute("workspace.list", JSONObject())
                            }
                            val arr = data.optJSONArray("items") ?: data.optJSONArray("workspaces")
                            if (arr != null) {
                                for (i in 0 until arr.length()) {
                                    workspaces.add(arr.optJSONObject(i)?.optString("name").orEmpty().ifBlank { "workspace" })
                                }
                            }
                            if (workspaces.isEmpty()) workspaces.add("(no workspaces yet)")
                        } catch (e: Exception) {
                            status = "Bridge error: ${e.message}"
                        }
                    }
                }) { Text("Check & list workspaces") }
                Button(onClick = {
                    startActivity(Intent(this@ProductShellActivity, StudioActivity::class.java))
                }) { Text("Open Studio shell") }
            }
            Text(status)
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(workspaces) { name ->
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Text(name, modifier = Modifier.padding(12.dp))
                    }
                }
            }
        }
    }
}
