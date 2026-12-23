package app.csnext.diagnostic

import android.app.Activity
import android.app.ActivityManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.system.Os
import android.text.InputType
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.ServerSocket
import java.net.URL
import java.security.SecureRandom
import java.util.concurrent.Executors
import java.util.zip.ZipInputStream

class MainActivity : Activity() {
    private data class ProviderOption(val id: String, val label: String, val defaultModel: String)

    private val providers = listOf(
        ProviderOption("kilo", "Kilo Gateway (free, key optional)", "kilo-auto/free"),
        ProviderOption("groq", "Groq (free tier key)", ""),
        ProviderOption("google", "Google AI (free tier key)", ""),
        ProviderOption("openrouter", "OpenRouter (:free model)", ""),
        ProviderOption("z.ai", "Z.AI (GLM Flash)", "")
    )
    private val runtimeScripts = listOf(
        "prepare-proot.sh",
        "install-debian-rootfs.sh",
        "run-with-termux-prefix.sh",
        "run-debian-proot-probe.sh",
        "run-debian-register-provider.sh",
        "register-provider.sh",
        "run-debian-apply-gateway-policy.sh",
        "apply-gateway-policy.sh",
        "run-debian-register-mcp-servers.sh",
        "register-mcp-servers.sh",
        "run-debian-cybara-gateway.sh",
        "run-debian-agent-check.sh",
        "run-agent-check.sh"
    )
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var output: TextView
    private lateinit var openStudioButton: Button
    private lateinit var openProductButton: Button
    private lateinit var runButton: Button
    private lateinit var providerSpinner: Spinner
    private lateinit var modelInput: EditText
    private lateinit var keyInput: EditText
    private lateinit var gatewayUrlInput: EditText
    private lateinit var gatewayKeyInput: EditText
    private lateinit var confirmFree: CheckBox
    private lateinit var mcpScopeInput: EditText
    private lateinit var allowExtensionsCheck: CheckBox
    private lateinit var registerButton: Button
    private lateinit var policyButton: Button
    private lateinit var registerMcpButton: Button
    private lateinit var startGatewayButton: Button
    private lateinit var stopGatewayButton: Button
    private lateinit var selfCheckButton: Button
    private lateinit var agentCheckButton: Button
    private lateinit var copyLogButton: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        output = TextView(this).apply {
            textSize = 12f
            setPadding(16, 16, 16, 16)
            setTextIsSelectable(true)
            text = "CS-next · Android runtime diagnostic\nARM64 target · 1-Tap setup (no ADB needed)"
        }
        openStudioButton = Button(this).apply {
            text = "Open Content Studio shell (Step 2)"
            setOnClickListener {
                startActivity(Intent(this@MainActivity, StudioActivity::class.java))
            }
        }
        openProductButton = Button(this).apply {
            text = "Open product shell (Compose)"
            setOnClickListener {
                startActivity(Intent(this@MainActivity, ProductShellActivity::class.java))
            }
        }
        runButton = Button(this).apply {
            text = "1-Tap Setup (Debian + Engine + Cybara)"
            setOnClickListener {
                isEnabled = false
                appendLog("\nStarting 1-tap setup…")
                worker.execute {
                    try {
                        runDiagnostic()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { runButton.isEnabled = true }
                    }
                }
            }
        }
        selfCheckButton = Button(this).apply {
            text = "Run Step 3 self-check (Bridge + Cybara + flock)"
            setOnClickListener {
                isEnabled = false
                appendLog("\nStarting Step 3 self-check…")
                worker.execute {
                    try {
                        runStep3SelfCheck()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { selfCheckButton.isEnabled = true }
                    }
                }
            }
        }
        agentCheckButton = Button(this).apply {
            text = "Run Step 4 agent check (provider chat + CS tool)"
            setOnClickListener {
                isEnabled = false
                appendLog("\nStarting Step 4 agent check…")
                worker.execute {
                    try {
                        runStep4AgentCheck()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { agentCheckButton.isEnabled = true }
                    }
                }
            }
        }
        copyLogButton = Button(this).apply {
            text = "Copy log"
            setOnClickListener {
                val cm = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("CS-next log", output.text))
                appendLog("\nLog copied to clipboard.")
            }
        }
        providerSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@MainActivity,
                android.R.layout.simple_spinner_item,
                providers.map { it.label }
            ).apply { setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item) }
            onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
                override fun onNothingSelected(parent: android.widget.AdapterView<*>?) {}
                override fun onItemSelected(parent: android.widget.AdapterView<*>?, view: android.view.View?, position: Int, id: Long) {
                    if (!::modelInput.isInitialized) return
                    val option = providers[position]
                    val previousDefaults = providers.map { it.defaultModel }.filter { it.isNotBlank() }
                    if (modelInput.text.isBlank() || modelInput.text.toString() in previousDefaults) {
                        modelInput.setText(option.defaultModel)
                    }
                }
            }
        }
        modelInput = EditText(this).apply {
            hint = "Exact free model ID"
            setText(providers[0].defaultModel)
        }
        keyInput = EditText(this).apply {
            hint = "Provider API key (optional for Kilo anonymous)"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        gatewayUrlInput = EditText(this).apply {
            hint = "Cybara gateway loopback URL"
            setText("http://127.0.0.1:4269")
        }
        gatewayKeyInput = EditText(this).apply {
            hint = "Cybara gateway API key"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        gatewayKeyInput.setText(gatewayApiKey())
        confirmFree = CheckBox(this).apply {
            text = "I confirmed this model is on the provider's free tier (Groq / Google AI)"
        }
        mcpScopeInput = EditText(this).apply {
            hint = "MCP scope: WORKSPACE_UUID:PROJECT_UUID"
        }
        allowExtensionsCheck = CheckBox(this).apply {
            text = "Allow agent to save skills and install MCP/skills (audited)"
            isChecked = true
        }
        registerButton = Button(this).apply {
            text = "Save provider to Cybara"
            setOnClickListener {
                isEnabled = false
                appendLog("\nRegistering provider…")
                worker.execute {
                    try {
                        registerProvider()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { registerButton.isEnabled = true }
                    }
                }
            }
        }
        policyButton = Button(this).apply {
            text = "Apply security policy to Cybara"
            setOnClickListener {
                isEnabled = false
                appendLog("\nApplying gateway security policy…")
                worker.execute {
                    try {
                        applyGatewayPolicy()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { policyButton.isEnabled = true }
                    }
                }
            }
        }
        registerMcpButton = Button(this).apply {
            text = "Register CS MCP servers"
            setOnClickListener {
                isEnabled = false
                appendLog("\nRegistering CS MCP servers in Cybara…")
                worker.execute {
                    try {
                        registerMcpServers()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { registerMcpButton.isEnabled = true }
                    }
                }
            }
        }
        startGatewayButton = Button(this).apply {
            text = "Start Cybara gateway"
            setOnClickListener {
                isEnabled = false
                worker.execute {
                    try {
                        startGateway()
                    } catch (e: Exception) {
                        appendLog("\nFAIL: ${e.javaClass.simpleName}: ${e.message}")
                    } finally {
                        runOnUiThread { startGatewayButton.isEnabled = true }
                    }
                }
            }
        }
        stopGatewayButton = Button(this).apply {
            text = "Stop Cybara gateway"
            setOnClickListener {
                stopService(Intent(this@MainActivity, CybaraGatewayService::class.java))
                appendLog("Cybara gateway stop requested.")
            }
        }
        val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        gatewayUrlInput.setText(prefs.getString("gateway_url", "http://127.0.0.1:4269"))
        val savedProvider = providers.indexOfFirst { it.id == prefs.getString("provider", "kilo") }
        if (savedProvider > 0) providerSpinner.setSelection(savedProvider)
        prefs.getString("model", null)?.let { modelInput.setText(it) }
        prefs.getString("mcp_scope", null)?.let { mcpScopeInput.setText(it) }
        allowExtensionsCheck.isChecked = prefs.getBoolean("mcp_allow_extensions", true)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(16, 16, 16, 16)
            addView(runButton)
            addView(openStudioButton)
            addView(openProductButton)
            addView(selfCheckButton)
            addView(agentCheckButton)
            addView(copyLogButton)
            addView(providerSpinner)
            addView(modelInput)
            addView(keyInput)
            addView(gatewayUrlInput)
            addView(gatewayKeyInput)
            addView(confirmFree)
            addView(mcpScopeInput)
            addView(allowExtensionsCheck)
            addView(startGatewayButton)
            addView(stopGatewayButton)
            addView(registerButton)
            addView(policyButton)
            addView(registerMcpButton)
            addView(ScrollView(this@MainActivity).apply {
                addView(output)
            }, LinearLayout.LayoutParams(-1, 0, 1f))
        }
        setContentView(root)
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 1)
        }
    }

    private fun gatewayApiKey(): String {
        val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val existing = prefs.getString("gateway_api_key", null)
        if (!existing.isNullOrBlank()) return existing
        val bytes = ByteArray(32)
        SecureRandom().nextBytes(bytes)
        val key = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        prefs.edit().putString("gateway_api_key", key).commit()
        return key
    }

    private fun startGateway() {
        var gatewayUrl = gatewayUrlInput.text.toString().trim()
        var gatewayKey = gatewayKeyInput.text.toString().trim()
        if (gatewayKey.isEmpty()) {
            gatewayKey = gatewayApiKey()
            runOnUiThread { gatewayKeyInput.setText(gatewayKey) }
        }
        check(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$").matches(gatewayUrl)) {
            "Gateway URL must be a loopback http URL such as http://127.0.0.1:4269"
        }
        check(gatewayKey.isNotEmpty()) { "Enter the Cybara gateway API key" }
        val preferredPort = Uri.parse(gatewayUrl).port
        check(preferredPort in 1024..65535) { "Gateway port must be between 1024 and 65535" }
        // Another CS-next diagnostic package can hold the same loopback port.
        // Check the port saved in prefs first (may differ from the text field
        // when Step 3 started the gateway on a different port), then the
        // preferred port from the text field, then pick a free one.
        val prefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val savedPort = prefs.getInt("gateway_port", 0)
        val savedOurs = if (savedPort in 1024..65535) {
            try { httpStatusNoProxy("http://127.0.0.1:$savedPort/api/sessions", gatewayKey) == 200 } catch (_: Exception) { false }
        } else false
        val preferredOurs = if (preferredPort != savedPort) {
            try { httpStatusNoProxy("$gatewayUrl/api/sessions", gatewayKey) == 200 } catch (_: Exception) { false }
        } else savedOurs
        val port = when {
            savedOurs -> savedPort
            preferredOurs -> preferredPort
            else -> pickFreeLoopbackPort(preferredPort)
        }
        if (port == savedPort && savedPort != preferredPort) {
            appendLog("Reusing Cybara gateway on 127.0.0.1:$port (already running).")
        } else if (port != preferredPort) {
            appendLog("Gateway port $preferredPort is busy; using 127.0.0.1:$port instead.")
        }
        if (port != preferredPort) {
            gatewayUrl = "http://127.0.0.1:$port"
            runOnUiThread { gatewayUrlInput.setText(gatewayUrl) }
        }
        getSharedPreferences("provider-settings", MODE_PRIVATE).edit()
            .putString("gateway_url", gatewayUrl)
            .putString("gateway_api_key", gatewayKey)
            .putInt("gateway_port", port)
            .commit()
        extractRuntimeScripts()
        val intent = Intent(this, CybaraGatewayService::class.java)
            .setAction(CybaraGatewayService.ACTION_START)
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
            startForegroundService(intent)
        } else {
            startService(intent)
        }
        appendLog("Cybara gateway start requested on 127.0.0.1:$port")
        appendLog("Gateway log: ${File(filesDir, "logs/cybara-gateway.log").absolutePath}")
    }

    private fun appendLog(line: String) {
        runOnUiThread { output.append("\n$line") }
    }

    private fun logDeviceSummary() {
        val am = getSystemService(ACTIVITY_SERVICE) as ActivityManager
        val mi = ActivityManager.MemoryInfo()
        am.getMemoryInfo(mi)
        appendLog(
            "Device: ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} · " +
                "Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT}) · " +
                "ABIs=${android.os.Build.SUPPORTED_ABIS.joinToString()} · " +
                "targetSdk=${applicationInfo.targetSdkVersion}"
        )
        appendLog(
            "Storage free: ${RuntimeProvisioner.availableStorageMb(this)} MB · " +
                "RAM avail/total: ${mi.availMem / (1024 * 1024)}/${mi.totalMem / (1024 * 1024)} MB"
        )
    }

    private fun runDiagnostic() {
        logDeviceSummary()
        check(android.os.Build.SUPPORTED_ABIS.any { it == "arm64-v8a" }) {
            "This diagnostic APK supports ARM64 only; device ABIs=${android.os.Build.SUPPORTED_ABIS.joinToString()}"
        }
        val prefix = File(filesDir, "usr")
        val home = File(filesDir, "home")
        val scripts = File(filesDir, "runtime-scripts")
        prefix.mkdirs(); home.mkdirs(); scripts.mkdirs()

        if (!File(prefix, "bin/bash").canExecute()) {
            appendLog("Extracting pinned Termux ARM64 bootstrap…")
            installBootstrap(prefix)
        } else {
            appendLog("Bootstrap already present.")
        }
        verifyBootstrap(prefix)
        configureApt(prefix)

        extractRuntimeScripts()

        val env = mapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to home.absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
            "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath,
            "TERMUX_APP__PACKAGE_NAME" to packageName
        )
        runScript(File(scripts, "prepare-proot.sh"), env)
        runScript(File(scripts, "install-debian-rootfs.sh"), env)
        runScript(File(scripts, "run-debian-proot-probe.sh"), env)
        RuntimeProvisioner.ensureCsEngine(this, ::appendLog)
        RuntimeProvisioner.ensureCybaraBinary(this, ::appendLog)
        logDeviceSummary()
        appendLog("\nPASS: 1-tap setup completed (Debian ARM64 + CS engine + Cybara v${RuntimeProvisioner.CYBARA_VERSION}).")
        appendLog("Next: tap 'Open Content Studio shell (Step 2)', 'Run Step 3 self-check', or 'Run Step 4 agent check'.")
    }

    private fun ensureBridgeToken(): String {
        val prefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        var token = prefs.getString("bridge_token", null)?.trim().orEmpty()
        if (token.length < 32) {
            val bytes = ByteArray(32)
            SecureRandom().nextBytes(bytes)
            token = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        }
        val preferredPort = prefs.getInt("bridge_port", 8765).let { if (it in 1024..65535) it else 8765 }
        val ours = try {
            httpStatusNoProxy("http://127.0.0.1:$preferredPort/v1/health", token) == 200
        } catch (_: Exception) {
            false
        }
        val port = if (ours) preferredPort else pickFreeLoopbackPort(preferredPort)
        if (port != preferredPort) {
            appendLog("Bridge port $preferredPort is busy; using 127.0.0.1:$port instead.")
        }
        check(prefs.edit()
            .putString("bridge_url", "http://127.0.0.1:$port")
            .putInt("bridge_port", port)
            .putString("bridge_token", token)
            .commit()) { "Cannot save Bridge settings in private storage" }
        return token
    }

    private fun loopbackPortFree(port: Int): Boolean {
        if (port !in 1024..65535) return false
        return try {
            ServerSocket().use { socket ->
                socket.reuseAddress = true
                socket.bind(InetSocketAddress(InetAddress.getByName("127.0.0.1"), port))
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun pickFreeLoopbackPort(preferred: Int): Int {
        val candidates = (preferred..minOf(preferred + 200, 65535)).toList() + (20000..20200).toList()
        for (port in candidates) {
            if (loopbackPortFree(port)) return port
        }
        error("No free loopback port available between 1024 and 65535")
    }

    private fun pickFirstId(array: JSONArray?): String? {
        if (array == null) return null
        for (i in 0 until array.length()) {
            val id = array.optJSONObject(i)?.optString("id", "").orEmpty().trim()
            if (id.isNotEmpty()) return id
        }
        return null
    }

    private fun httpStatusNoProxy(url: String, bearerToken: String? = null): Int {
        val conn = (URL(url).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            instanceFollowRedirects = false
            connectTimeout = 5000
            readTimeout = 5000
            requestMethod = "GET"
            if (!bearerToken.isNullOrBlank()) {
                setRequestProperty("Authorization", "Bearer $bearerToken")
            }
        }
        return try {
            conn.responseCode
        } finally {
            conn.disconnect()
        }
    }

    private fun waitForHttp(url: String, expectedCode: Int, timeoutMs: Long, bearerToken: String? = null): Int {
        val deadline = System.currentTimeMillis() + timeoutMs
        var lastCode = -1
        while (System.currentTimeMillis() < deadline) {
            lastCode = try {
                httpStatusNoProxy(url, bearerToken)
            } catch (_: Exception) {
                -1
            }
            if (lastCode == expectedCode) return lastCode
            Thread.sleep(1000)
        }
        return lastCode
    }

    private fun runStep3SelfCheck() {
        logDeviceSummary()
        val prefix = File(filesDir, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        val prootBin = File(prefix, "bin/proot")
        check(prootBin.canExecute() && rootfs.isDirectory) {
            "Debian ARM64 runtime not provisioned yet; tap '1-Tap Setup' first"
        }
        RuntimeProvisioner.ensureCsEngine(this, ::appendLog)
        if (!File(filesDir, "cybara/cybara").canExecute()) {
            RuntimeProvisioner.ensureCybaraBinary(this, ::appendLog)
        }
        extractRuntimeScripts()

        val bridgeToken = ensureBridgeToken()
        val bridgePrefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val bridgePort = bridgePrefs.getInt("bridge_port", 8765)
        val bridgeBase = "http://127.0.0.1:$bridgePort"

        val gatewayKey = gatewayApiKey()
        val gatewayPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val preferredGatewayPort = gatewayPrefs.getInt("gateway_port", 4269).let { if (it in 1024..65535) it else 4269 }
        val gatewayOurs = try {
            httpStatusNoProxy("http://127.0.0.1:$preferredGatewayPort/api/sessions", gatewayKey) == 200
        } catch (_: Exception) {
            false
        }
        val gatewayPort = if (gatewayOurs) preferredGatewayPort else pickFreeLoopbackPort(preferredGatewayPort)
        if (gatewayPort != preferredGatewayPort) {
            appendLog("Gateway port $preferredGatewayPort is busy; using 127.0.0.1:$gatewayPort instead.")
        }
        gatewayPrefs.edit().putInt("gateway_port", gatewayPort).commit()
        val gatewayBase = "http://127.0.0.1:$gatewayPort"

        startRuntimeServices()
        ensureBridgeReady(bridgeBase, bridgeToken)
        ensureGatewayReady(gatewayBase, gatewayKey)

        val scripts = File(filesDir, "runtime-scripts")
        val dataDir = File(filesDir, "csdata").apply { mkdirs() }
        val env = mapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to File(filesDir, "home").absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to prootBin.absolutePath,
            "DEBIAN_ROOTFS" to rootfs.absolutePath,
            "CS_DATA_DIR" to dataDir.absolutePath,
            "CYBARA_GATEWAY_URL" to gatewayBase,
            "CYBARA_API_KEY" to gatewayKey
        )
        runScript(File(scripts, "run-debian-apply-gateway-policy.sh"), env)
        appendLog("PASS: Cybara baseline security policy applied.")

        // Verify POSIX flock inside the Debian ARM64 PRoot guest.
        val flockProc = ProcessBuilder(
            prootBin.absolutePath,
            "--kill-on-exit", "--link2symlink", "--change-id=0:0",
            "--rootfs=${rootfs.absolutePath}",
            "--cwd=/root",
            "--bind=/dev/null:/dev/null",
            "--bind=/dev/zero:/dev/zero",
            "--bind=/dev/urandom:/dev/urandom",
            "--bind=/proc",
            "/usr/bin/env", "-i", "HOME=/root",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "/usr/bin/python3", "-c",
            "import fcntl, tempfile; f=tempfile.TemporaryFile(); fcntl.flock(f.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB); print('FLOCK_OK')"
        ).directory(filesDir).redirectErrorStream(true).apply {
            environment().apply {
                remove("LD_PRELOAD")
                put("LD_LIBRARY_PATH", "${prefix.absolutePath}/lib")
                put("PROOT_LOADER", "${prefix.absolutePath}/libexec/proot/loader")
                put("PROOT_TMP_DIR", "${prefix.absolutePath}/tmp/csnext-proot")
            }
        }.start()
        val flockOut = flockProc.inputStream.bufferedReader().readText().trim()
        val flockCode = flockProc.waitFor()
        check(flockCode == 0 && flockOut.contains("FLOCK_OK")) {
            "Debian PRoot flock check failed (exit=$flockCode): $flockOut"
        }
        appendLog("PASS: POSIX flock works inside Debian ARM64 PRoot.")
        logDeviceSummary()
        appendLog("\nPASS: Step 3 self-check completed. Tap 'Copy log' to share results.")
    }

    private fun startRuntimeServices() {
        val bridgeIntent = Intent(this, CsBridgeService::class.java).setAction(CsBridgeService.ACTION_START)
        val gatewayIntent = Intent(this, CybaraGatewayService::class.java).setAction(CybaraGatewayService.ACTION_START)
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
            startForegroundService(bridgeIntent)
            startForegroundService(gatewayIntent)
        } else {
            startService(bridgeIntent)
            startService(gatewayIntent)
        }
        appendLog("Started CsBridgeService and CybaraGatewayService.")
    }

    private fun ensureBridgeReady(bridgeBase: String, bridgeToken: String) {
        val bridgeStart = System.currentTimeMillis()
        val bridgeAuth = waitForHttp("$bridgeBase/v1/health", 200, 30_000, bridgeToken)
        check(bridgeAuth == 200) { "Bridge authenticated /v1/health returned HTTP $bridgeAuth" }
        val bridgeUnauth = httpStatusNoProxy("$bridgeBase/v1/health", null)
        check(bridgeUnauth == 401) { "Bridge unauthenticated /v1/health returned HTTP $bridgeUnauth (expected 401)" }
        appendLog("PASS: Bridge ready in ${System.currentTimeMillis() - bridgeStart}ms (auth=200, unauth=401).")
    }

    private fun ensureGatewayReady(gatewayBase: String, gatewayKey: String) {
        val cybaraStart = System.currentTimeMillis()
        val cybaraHealth = waitForHttp("$gatewayBase/api/health", 200, 45_000, null)
        check(cybaraHealth == 200) { "Cybara /api/health returned HTTP $cybaraHealth" }
        val cybaraUnauth = httpStatusNoProxy("$gatewayBase/api/sessions", null)
        check(cybaraUnauth == 401) { "Cybara unauthenticated /api/sessions returned HTTP $cybaraUnauth (expected 401)" }
        val cybaraAuth = httpStatusNoProxy("$gatewayBase/api/sessions", gatewayKey)
        check(cybaraAuth == 200) { "Cybara authenticated /api/sessions returned HTTP $cybaraAuth" }
        appendLog("PASS: Cybara ready in ${System.currentTimeMillis() - cybaraStart}ms (health=200, unauth=401, auth=200).")
    }

    private fun runStep4AgentCheck() {
        logDeviceSummary()
        val prefix = File(filesDir, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        val prootBin = File(prefix, "bin/proot")
        check(prootBin.canExecute() && rootfs.isDirectory) {
            "Debian ARM64 runtime not provisioned yet; tap '1-Tap Setup' first"
        }
        check(modelInput.text.toString().trim().isNotEmpty()) { "Choose a provider and model first" }
        if (!File(filesDir, "cybara/cybara").canExecute()) {
            RuntimeProvisioner.ensureCybaraBinary(this, ::appendLog)
        }
        extractRuntimeScripts()

        val bridgeToken = ensureBridgeToken()
        val bridgePrefs = getSharedPreferences(CsBridgeService.PREFS, MODE_PRIVATE)
        val bridgePort = bridgePrefs.getInt("bridge_port", 8765)
        val bridgeBase = "http://127.0.0.1:$bridgePort"
        startGateway()
        startRuntimeServices()
        ensureBridgeReady(bridgeBase, bridgeToken)
        val providerPrefs = getSharedPreferences("provider-settings", MODE_PRIVATE)
        val gatewayBase = providerPrefs.getString("gateway_url", "http://127.0.0.1:4269")?.trim().orEmpty()
        val gatewayKey = providerPrefs.getString("gateway_api_key", "")?.trim().orEmpty()
        check(gatewayBase.isNotEmpty() && gatewayKey.isNotEmpty()) {
            "Gateway settings are missing; tap 'Start Cybara gateway' first"
        }
        ensureGatewayReady(gatewayBase, gatewayKey)

        registerProvider(gatewayBase, gatewayKey)
        applyGatewayPolicy(gatewayBase, gatewayKey)
        val scope = ensureMcpScope(bridgeBase, bridgeToken)
        registerMcpServers(scope, gatewayBase, gatewayKey)

        val scripts = File(filesDir, "runtime-scripts")
        val dataDir = File(filesDir, "csdata").apply { mkdirs() }
        val providerId = providerPrefs.getString("provider", "kilo") ?: "kilo"
        val env = mapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to File(filesDir, "home").absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to prootBin.absolutePath,
            "DEBIAN_ROOTFS" to rootfs.absolutePath,
            "CS_DATA_DIR" to dataDir.absolutePath,
            "CYBARA_GATEWAY_URL" to gatewayBase,
            "CYBARA_API_KEY" to gatewayKey,
            "CYBARA_AGENT_NAME" to "CS-next $providerId agent",
            "CS_ALLOW_SCOPE" to scope
        )
        runScript(File(scripts, "run-debian-agent-check.sh"), env)
        logDeviceSummary()
        appendLog("\nPASS: Step 4 agent check completed (provider-backed chat + read-only CS tool call). Tap 'Copy log' to share results.")
    }

    private fun ensureMcpScope(bridgeBase: String, bridgeToken: String): String {
        val client = CsBridgeClient(bridgeBase, bridgeToken)
        val uuidPair = Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
        val zero = "00000000-0000-0000-0000-000000000000"
        val current = mcpScopeInput.text.toString().trim()
        if (uuidPair.matches(current)) {
            val ws = current.substringBefore(":")
            val pr = current.substringAfter(":")
            if (ws != zero && pr != zero) {
                try {
                    client.execute("workspace.get", JSONObject().put("workspace_id", ws))
                    client.execute("project.get", JSONObject().put("workspace_id", ws).put("project_id", pr))
                    appendLog("Using the Workspace/Project scope from the MCP scope field.")
                    return current
                } catch (_: Exception) {
                    appendLog("Saved MCP scope was not found in local CS data; selecting a Workspace and Project through the Bridge.")
                }
            }
        }
        val existingWorkspace = pickFirstId(client.execute("workspace.list", JSONObject()).optJSONArray("workspaces"))
        val workspaceId = existingWorkspace ?: client.execute(
            "workspace.create",
            JSONObject()
                .put("name", "CS-next Android Workspace")
                .put("description", "Workspace created by the Android runtime diagnostic.")
                .put("dna", JSONObject())
        ).optString("id", "").also {
            check(it.isNotBlank()) { "Bridge did not return a Workspace ID" }
            appendLog("Created Workspace through the authenticated Bridge.")
        }
        val existingProject = pickFirstId(
            client.execute("project.list", JSONObject().put("workspace_id", workspaceId)).optJSONArray("projects")
        )
        val projectId = existingProject ?: client.execute(
            "project.create",
            JSONObject()
                .put("workspace_id", workspaceId)
                .put("title", "Android Agent Check")
                .put("brief", "Project used to verify the Android Cybara agent runtime.")
                .put("creative_overrides", JSONObject())
        ).optString("id", "").also {
            check(it.isNotBlank()) { "Bridge did not return a Project ID" }
            appendLog("Created Project through the authenticated Bridge.")
        }
        val scope = "$workspaceId:$projectId"
        getSharedPreferences("provider-settings", MODE_PRIVATE).edit().putString("mcp_scope", scope).commit()
        runOnUiThread { mcpScopeInput.setText(scope) }
        appendLog("PASS: MCP scope ready ($scope).")
        return scope
    }

    private fun extractRuntimeScripts() {
        val scripts = File(filesDir, "runtime-scripts")
        scripts.mkdirs()
        for (name in runtimeScripts) {
            assets.open(name).use { input ->
                File(scripts, name).outputStream().use { input.copyTo(it) }
            }
            File(scripts, name).setExecutable(true, true)
        }
    }

    private fun registerProvider(gatewayUrlOverride: String? = null, gatewayKeyOverride: String? = null) {
        val option = providers[providerSpinner.selectedItemPosition]
        val model = modelInput.text.toString().trim()
        val gatewayUrl = gatewayUrlOverride ?: gatewayUrlInput.text.toString().trim()
        val gatewayKey = gatewayKeyOverride ?: gatewayKeyInput.text.toString().trim()
        val providerKey = keyInput.text.toString().trim()
        check(model.isNotEmpty()) { "Enter an exact model ID" }
        check(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$").matches(gatewayUrl)) {
            "Gateway URL must be a loopback http URL such as http://127.0.0.1:4269"
        }
        check(gatewayKey.isNotEmpty()) { "Enter the Cybara gateway API key" }
        if (option.id != "kilo") check(providerKey.isNotEmpty()) { "Enter the provider API key" }

        getSharedPreferences("provider-settings", MODE_PRIVATE).edit()
            .putString("provider", option.id)
            .putString("model", model)
            .putString("gateway_url", gatewayUrl)
            .apply()

        extractRuntimeScripts()
        val scripts = File(filesDir, "runtime-scripts")
        val dataDir = File(filesDir, "csdata")
        dataDir.mkdirs()
        val prefix = File(filesDir, "usr")
        val keyFile = File(filesDir, "provider-key-input")
        try {
            keyFile.delete()
            if (providerKey.isNotEmpty()) {
                keyFile.outputStream().use { it.write(providerKey.toByteArray(Charsets.UTF_8)) }
                Os.chmod(keyFile.absolutePath, 384)
            }
            val env = mutableMapOf(
                "PREFIX" to prefix.absolutePath,
                "TERMUX_PREFIX" to prefix.absolutePath,
                "CS_RUNTIME_HOME" to File(filesDir, "home").absolutePath,
                "PROOT_PREFIX" to prefix.absolutePath,
                "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
                "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath,
                "CS_DATA_DIR" to dataDir.absolutePath,
                "CYBARA_GATEWAY_URL" to gatewayUrl,
                "CYBARA_API_KEY" to gatewayKey,
                "CYBARA_PROVIDER" to option.id,
                "CYBARA_MODEL" to model
            )
            if (providerKey.isNotEmpty()) {
                env["CYBARA_PROVIDER_KEY_FILE"] = keyFile.absolutePath
            }
            if (confirmFree.isChecked) {
                env["CYBARA_CONFIRM_GROQ_FREE"] = "1"
                env["CYBARA_CONFIRM_GOOGLE_FREE"] = "1"
            }
            runScript(File(scripts, "run-debian-register-provider.sh"), env)
            appendLog("PASS: provider '${option.id}' saved to Cybara.")
        } finally {
            keyFile.delete()
        }
    }

    private fun registerMcpServers(scopeOverride: String? = null, gatewayUrlOverride: String? = null, gatewayKeyOverride: String? = null) {
        val gatewayUrl = gatewayUrlOverride ?: gatewayUrlInput.text.toString().trim()
        val gatewayKey = gatewayKeyOverride ?: gatewayKeyInput.text.toString().trim()
        val scope = scopeOverride ?: mcpScopeInput.text.toString().trim()
        check(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$").matches(gatewayUrl)) {
            "Gateway URL must be a loopback http URL such as http://127.0.0.1:4269"
        }
        check(gatewayKey.isNotEmpty()) { "Enter the Cybara gateway API key" }
        check(Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$").matches(scope)) {
            "MCP scope must be WORKSPACE_UUID:PROJECT_UUID"
        }
        val allowExtensions = allowExtensionsCheck.isChecked
        getSharedPreferences("provider-settings", MODE_PRIVATE).edit()
            .putString("gateway_url", gatewayUrl)
            .putString("mcp_scope", scope)
            .putBoolean("mcp_allow_extensions", allowExtensions)
            .apply()

        extractRuntimeScripts()
        val scripts = File(filesDir, "runtime-scripts")
        val dataDir = File(filesDir, "csdata").apply { mkdirs() }
        File(dataDir, "workspaces").mkdirs()
        val prefix = File(filesDir, "usr")
        val env = mutableMapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to File(filesDir, "home").absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
            "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath,
            "CS_DATA_DIR" to dataDir.absolutePath,
            "CYBARA_GATEWAY_URL" to gatewayUrl,
            "CYBARA_API_KEY" to gatewayKey,
            "CS_ALLOW_SCOPE" to scope,
            "CYBARA_EXTENSION_INSTALL" to if (allowExtensions) "1" else "0"
        )
        val csEngine = RuntimeProvisioner.ensureCsEngine(this, ::appendLog)
        if (File(csEngine, "engine/cs_mcp_server.py").isFile) {
            env["CS_ENGINE_DIR"] = csEngine.absolutePath
        }
        runScript(File(scripts, "run-debian-register-mcp-servers.sh"), env)
        appendLog("PASS: CS MCP servers registered in Cybara (extensions ${if (allowExtensions) "enabled" else "read-only"}).")
    }

    private fun applyGatewayPolicy(gatewayUrlOverride: String? = null, gatewayKeyOverride: String? = null) {
        val gatewayUrl = gatewayUrlOverride ?: gatewayUrlInput.text.toString().trim()
        val gatewayKey = gatewayKeyOverride ?: gatewayKeyInput.text.toString().trim()
        check(Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$").matches(gatewayUrl)) {
            "Gateway URL must be a loopback http URL such as http://127.0.0.1:4269"
        }
        check(gatewayKey.isNotEmpty()) { "Enter the Cybara gateway API key" }

        extractRuntimeScripts()
        val scripts = File(filesDir, "runtime-scripts")
        val dataDir = File(filesDir, "csdata")
        dataDir.mkdirs()
        val prefix = File(filesDir, "usr")
        val env = mutableMapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to File(filesDir, "home").absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
            "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath,
            "CS_DATA_DIR" to dataDir.absolutePath,
            "CYBARA_GATEWAY_URL" to gatewayUrl,
            "CYBARA_API_KEY" to gatewayKey
        )
        runScript(File(scripts, "run-debian-apply-gateway-policy.sh"), env)
        appendLog("PASS: Cybara gateway security policy applied.")
    }

    private fun runScript(script: File, env: Map<String, String>) {
        appendLog("\n> ${script.name}")
        val prefix = File(filesDir, "usr")
        val home = File(filesDir, "home")
        val runtimeTmp = File(prefix, "tmp/csnext-proot")
        runtimeTmp.mkdirs()
        val process = ProcessBuilder(File(prefix, "bin/bash").absolutePath, script.absolutePath)
            .directory(filesDir)
            .redirectErrorStream(true)
            .redirectInput(File("/dev/null"))
            .apply {
                environment().apply {
                    putAll(env)
                    put("PREFIX", prefix.absolutePath)
                    put("TERMUX_PREFIX", prefix.absolutePath)
                    put("TERMUX__PREFIX", prefix.absolutePath)
                    put("TERMUX__HOME", home.absolutePath)
                    put("HOME", home.absolutePath)
                    put("PATH", "${prefix.absolutePath}/bin")
                    put("LD_LIBRARY_PATH", "${prefix.absolutePath}/lib")
                    put("TMPDIR", runtimeTmp.absolutePath)
                    put("APT_CONFIG", "${prefix.absolutePath}/etc/apt/apt.conf")
                    put("DEBIAN_FRONTEND", "noninteractive")
                    remove("LD_PRELOAD")
                }
            }
            .start()
        process.inputStream.bufferedReader().useLines { lines ->
            lines.forEach { appendLog(it) }
        }
        val code = process.waitFor()
        check(code == 0) { "${script.name} exited with code $code" }
    }

    private fun verifyBootstrap(prefix: File) {
        val requiredExecutables = listOf(
            "bin/bash",
            "bin/apt-get",
            "bin/dpkg",
            "bin/env"
        )
        requiredExecutables.forEach { relative ->
            val file = File(prefix, relative)
            check(file.isFile && file.canExecute()) {
                "Bootstrap executable missing or not executable: ${file.absolutePath}"
            }
        }
        val sources = File(prefix, "etc/apt/sources.list")
        check(sources.isFile && sources.readText().isNotBlank()) {
            "Bootstrap APT sources.list is missing or empty: ${sources.absolutePath}"
        }
        appendLog("Bootstrap preflight passed: Bash, APT, dpkg, env, and package sources.")
    }

    private fun installBootstrap(prefix: File) {
        val staging = File(filesDir, "usr-staging")
        staging.deleteRecursively()
        check(staging.mkdirs()) { "Cannot create bootstrap staging directory" }
        val pendingLinks = mutableListOf<Pair<String, File>>()
        val termuxPrefix = "/data/data/com.termux/files/usr"
        assets.open("bootstrap-aarch64.zip").use { source ->
            ZipInputStream(source).use { zip ->
                var entry = zip.nextEntry
                val buffer = ByteArray(8192)
                while (entry != null) {
                    if (entry.name == "SYMLINKS.txt") {
                        val text = zip.readBytes().toString(Charsets.UTF_8)
                        text.lineSequence().filter { it.isNotBlank() }.forEach { line ->
                            val separator = line.indexOf('←')
                            require(separator > 0 && separator == line.lastIndexOf('←')) { "Bad symlink manifest line" }
                            var target = line.substring(0, separator).trim()
                            val rel = line.substring(separator + 1).trim()
                            val link = safeEntry(staging, rel)
                            if (target == termuxPrefix || target.startsWith("$termuxPrefix/")) {
                                target = prefix.absolutePath + target.removePrefix(termuxPrefix)
                            }
                            validateLinkTarget(staging, link, target, prefix)
                            link.parentFile?.mkdirs()
                            pendingLinks += target to link
                        }
                    } else {
                        val file = safeEntry(staging, entry.name)
                        if (entry.isDirectory) file.mkdirs() else {
                            file.parentFile?.mkdirs()
                            FileOutputStream(file).use { out ->
                                var count = zip.read(buffer)
                                while (count >= 0) {
                                    if (count > 0) out.write(buffer, 0, count)
                                    count = zip.read(buffer)
                                }
                            }
                            rewriteScriptShebang(file, prefix)
                            if (entry.name.startsWith("bin/") || entry.name.startsWith("libexec/") ||
                                entry.name.startsWith("lib/apt/methods/") || entry.name.startsWith("lib/bash/") ||
                                entry.name.contains("/bin/") || entry.name.endsWith(".so")) {
                                Os.chmod(file.absolutePath, 448)
                            }
                        }
                    }
                    zip.closeEntry()
                    entry = zip.nextEntry
                }
            }
        }
        check(pendingLinks.isNotEmpty()) { "Bootstrap SYMLINKS.txt missing" }
        pendingLinks.forEach { (target, link) ->
            link.delete()
            Os.symlink(target, link.absolutePath)
        }
        prefix.deleteRecursively()
        check(staging.renameTo(prefix)) { "Cannot activate extracted bootstrap" }
        File(filesDir, "home").mkdirs()
        File(prefix, "tmp").mkdirs()
        configureApt(prefix)
        appendLog("Bootstrap extracted.")
    }

    private fun safeEntry(root: File, name: String): File {
        require(name.isNotBlank() && !name.startsWith("/") && !name.contains('\\'))
        require(name.split('/').none { it == ".." })
        val base = root.canonicalFile
        val result = File(base, name).canonicalFile
        require(result.path.startsWith(base.path + File.separator)) { "Archive path escapes staging: $name" }
        return result
    }

    private fun validateLinkTarget(root: File, link: File, target: String, prefix: File) {
        require(target.isNotBlank() && !target.contains('\\'))
        val rootPath = root.canonicalPath.trimEnd(File.separatorChar) + File.separator
        if (File(target).isAbsolute) {
            val normalized = File(target).canonicalPath
            val finalPrefix = prefix.canonicalPath.trimEnd(File.separatorChar)
            require(normalized == finalPrefix || normalized.startsWith(finalPrefix + File.separator))
        } else {
            val resolved = File(link.parentFile, target).canonicalPath
            require(resolved.startsWith(rootPath))
        }
    }


    private fun rewriteScriptShebang(file: File, prefix: File) {
        val firstTwo = ByteArray(2)
        RandomAccessFile(file, "r").use { raf ->
            if (raf.read(firstTwo) != 2 || firstTwo[0] != '#'.code.toByte() || firstTwo[1] != '!'.code.toByte()) return
        }
        val bytes = file.readBytes()
        val newline = bytes.indexOf(10)
        val limit = if (newline >= 0) newline else bytes.size
        require(limit <= 8192) { "Bootstrap script shebang exceeds 8192 bytes: ${file.name}" }
        val oldLine = bytes.copyOfRange(0, limit).toString(Charsets.UTF_8)
        val oldPrefix = "/data/data/com.termux/files/usr/"
        var newLine = oldLine.replace(oldPrefix, prefix.absolutePath.trimEnd('/') + "/")
        if (newLine.startsWith("#!/usr/bin/env ")) {
            newLine = newLine.replaceFirst("#!/usr/bin/env ", "#${'!'}${prefix.absolutePath}/bin/env ")
        } else if (newLine.startsWith("#!/usr/bin/")) {
            newLine = newLine.replaceFirst("#!/usr/bin/", "#${'!'}${prefix.absolutePath}/bin/")
        }
        if (newLine != oldLine) {
            val remainder = if (newline >= 0) bytes.copyOfRange(newline, bytes.size) else ByteArray(0)
            file.outputStream().use { out ->
                out.write(newLine.toByteArray(Charsets.UTF_8))
                out.write(remainder)
            }
        }
    }

    private fun configureApt(prefix: File) {
        // Termux packages ship payload paths rooted at /data/data/com.termux/files/usr.
        // Give dpkg a private install root whose Termux path is a symlink to the
        // app-private prefix, so package files land in <prefix>/bin and friends
        // without writing to the unavailable /data/data/com.termux location.
        val aptRoot = File(prefix.parentFile, "apt-root")
        val termuxUsr = File(aptRoot, "data/data/com.termux/files/usr")
        termuxUsr.parentFile?.mkdirs()
        val existingTarget = try {
            Os.readlink(termuxUsr.absolutePath)
        } catch (_: Exception) {
            null
        }
        if (existingTarget != prefix.absolutePath) {
            if (existingTarget != null || termuxUsr.exists()) {
                check(termuxUsr.delete()) { "Cannot remove stale apt-root link: ${termuxUsr.absolutePath}" }
            }
            Os.symlink(prefix.absolutePath, termuxUsr.absolutePath)
        }
        val conf = File(prefix, "etc/apt/apt.conf")
        conf.parentFile?.mkdirs()
        conf.writeText(
            """Dir "/";
Dir::State "${prefix.absolutePath}/var/lib/apt/";
Dir::State::status "${prefix.absolutePath}/var/lib/dpkg/status";
Dir::Cache "${prefix.absolutePath}/var/cache/apt/";
Dir::Log "${prefix.absolutePath}/var/log/apt/";
Dir::Etc "${prefix.absolutePath}/etc/apt/";
Dir::Etc::SourceList "${prefix.absolutePath}/etc/apt/sources.list";
Dir::Etc::SourceParts "";
Dir::Bin::dpkg "${prefix.absolutePath}/bin/dpkg";
Dir::Bin::apt-key "${prefix.absolutePath}/bin/apt-key";
DPkg::Path "${prefix.absolutePath}/bin";
Dir::Bin::Methods "${prefix.absolutePath}/lib/apt/methods/";
Acquire::https::Verify-Peer "true";
Acquire::https::Verify-Host "true";
Acquire::https::CaInfo "${prefix.absolutePath}/etc/tls/cert.pem";
Dpkg::Options:: "--force-configure-any";
Dpkg::Options:: "--force-bad-path";
Dpkg::Options:: "--force-confdef";
Dpkg::Options:: "--force-confold";
Dpkg::Options:: "--force-script-chrootless";
Dpkg::Options:: "--admindir=${prefix.absolutePath}/var/lib/dpkg";
Dpkg::Options:: "--instdir=${aptRoot.absolutePath}";
"""
        )
        File(prefix, "var/log/apt").mkdirs()
        File(prefix, "etc/apt/apt.conf.d").mkdirs()
        val sources = File(prefix, "etc/apt/sources.list")
        if (sources.exists()) {
            val updated = sources.readText()
                .replace("https://packages-cf.termux.dev", "https://packages.termux.dev")
                .replace("com.termux", packageName)
            require(!Regex("(?im)^\\s*deb(?:-src)?\\s+(?:\\[[^\\r\\n]*\\]\\s+)?http://").containsMatchIn(updated))
            require(!Regex("(?i)\\btrusted\\s*=\\s*yes\\b").containsMatchIn(updated))
            sources.writeText(updated)
        }
        listOf("var/lib/dpkg/info", "var/lib/dpkg/updates", "var/lib/dpkg/triggers",
            "var/cache/apt/archives/partial", "var/lib/apt/lists/partial").forEach {
            File(prefix, it).mkdirs()
        }
    }

    override fun onDestroy() {
        worker.shutdown()
        super.onDestroy()
    }
}
