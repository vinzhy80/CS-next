package app.csnext.diagnostic

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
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
 * path. It reads the saved Bridge URL/token, checks health, lists Workspaces,
 * then lists Projects for a selected Workspace and shows a selected Project's
 * brief via project.get. This is the first product-facing screen on top of the
 * verified runtime; it does not replace the diagnostic app.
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

    private data class NamedId(val id: String, val name: String)

    @Composable
    private fun ProductShell(initialUrl: String, initialToken: String) {
        var url by remember { mutableStateOf(initialUrl) }
        var token by remember { mutableStateOf(initialToken) }
        var status by remember { mutableStateOf("Bridge not checked yet.") }
        val workspaces = remember { mutableStateListOf<NamedId>() }
        val projects = remember { mutableStateListOf<NamedId>() }
        var selectedWorkspace by remember { mutableStateOf<NamedId?>(null) }
        var projectTitle by remember { mutableStateOf("") }
        var projectBrief by remember { mutableStateOf("") }
        var selectedProjectId by remember { mutableStateOf("") }
        val scope = rememberCoroutineScope()

        fun client(): CsBridgeClient = CsBridgeClient(url.trim(), token.trim())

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
                        workspaces.clear(); projects.clear()
                        selectedWorkspace = null; selectedProjectId = ""; projectTitle = ""; projectBrief = ""
                        try {
                            val c = client()
                            val health = withContext(Dispatchers.IO) { c.health() }
                            status = if (health.optBoolean("bridge_ready")) "Bridge ready" else "Bridge not ready"
                            val data = withContext(Dispatchers.IO) { c.execute("workspace.list", JSONObject()) }
                            val arr = data.optJSONArray("workspaces")
                            if (arr != null) for (i in 0 until arr.length()) {
                                val o = arr.optJSONObject(i) ?: continue
                                workspaces.add(NamedId(o.optString("id"), o.optString("name").ifBlank { "workspace" }))
                            }
                            if (workspaces.isEmpty()) status = "$status · (no workspaces)"
                        } catch (e: Exception) {
                            status = "Bridge error: ${e.message}"
                        }
                    }
                }) { Text("Check & list workspaces") }
                Button(onClick = { startActivity(Intent(this@ProductShellActivity, StudioActivity::class.java)) }) { Text("Open Studio shell") }
            }
            Text(status)

            if (selectedWorkspace == null) {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(workspaces) { ws ->
                        Card(modifier = Modifier.fillMaxWidth().clickable {
                            selectedWorkspace = ws
                            scope.launch {
                                status = "Loading projects…"
                                projects.clear(); selectedProjectId = ""; projectTitle = ""; projectBrief = ""
                                try {
                                    val c = client()
                                    val data = withContext(Dispatchers.IO) { c.execute("project.list", JSONObject().put("workspace_id", ws.id)) }
                                    val arr = data.optJSONArray("projects")
                                    if (arr != null) for (i in 0 until arr.length()) {
                                        val o = arr.optJSONObject(i) ?: continue
                                        projects.add(NamedId(o.optString("id"), o.optString("title").ifBlank { "project" }))
                                    }
                                    status = "Workspace: ${ws.name} · ${projects.size} project(s)"
                                } catch (e: Exception) { status = "Project list error: ${e.message}" }
                            }
                        }) {
                            Text(ws.name, modifier = Modifier.padding(12.dp))
                        }
                    }
                }
            } else {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { selectedWorkspace = null; projects.clear(); selectedProjectId = ""; projectTitle = ""; projectBrief = "" }) { Text("Back to workspaces") }
                }
                if (selectedProjectId.isBlank()) {
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(projects) { pr ->
                            Card(modifier = Modifier.fillMaxWidth().clickable {
                                selectedProjectId = pr.id
                                scope.launch {
                                    status = "Loading project…"
                                    try {
                                        val c = client()
                                        val data = withContext(Dispatchers.IO) { c.execute("project.get", JSONObject().put("workspace_id", selectedWorkspace!!.id).put("project_id", pr.id)) }
                                        projectTitle = data.optString("title")
                                        projectBrief = data.optString("brief")
                                        status = "Project loaded"
                                    } catch (e: Exception) { status = "Project get error: ${e.message}" }
                                }
                            }) { Text(pr.name, modifier = Modifier.padding(12.dp)) }
                        }
                    }
                } else {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(projectTitle.ifBlank { "(untitled)" }, style = MaterialTheme.typography.titleMedium)
                            Text("Brief:", style = MaterialTheme.typography.labelMedium)
                            Text(projectBrief.ifBlank { "(no brief)" })
                        }
                    }
                    Button(onClick = { selectedProjectId = ""; projectTitle = ""; projectBrief = "" }) { Text("Back to projects") }
                }
            }
        }
    }
}
