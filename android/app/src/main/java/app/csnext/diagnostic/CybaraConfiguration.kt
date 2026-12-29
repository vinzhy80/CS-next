package app.csnext.diagnostic

import android.content.Context
import android.system.Os
import java.io.File

/**
 * Shared Cybara configuration operations used by both the Studio and
 * diagnostic entry points. Keeps provider, policy and MCP setup on one path.
 */
internal object CybaraConfiguration {
    private val scripts = listOf(
        "run-debian-register-provider.sh",
        "register-provider.sh",
        "run-debian-apply-gateway-policy.sh",
        "apply-gateway-policy.sh",
        "run-debian-register-mcp-servers.sh",
        "register-mcp-servers.sh"
    )
    private val loopbackUrl = Regex("^http://(127\\.0\\.0\\.1|localhost|\\[::1\\]):[0-9]{1,5}$")
    private val uuidPair = Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

    fun prepareGatewayCredentials(context: Context, gatewayKey: String, port: Int = 4269) {
        require(gatewayKey.length >= 32) { "Kunci gateway harus memiliki minimal 32 karakter" }
        require(gatewayKey.none { it.isWhitespace() }) { "Kunci gateway tidak boleh mengandung spasi" }
        require(port in 1024..65535) { "Port gateway tidak valid" }
        check(
            context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
                .putString("gateway_api_key", gatewayKey)
                .putInt("gateway_port", port)
                .putString("gateway_url", "http://127.0.0.1:$port")
                .commit()
        ) { "Tidak dapat menyimpan kredensial gateway lokal" }
    }

    fun registerProvider(
        context: Context, provider: String, model: String, providerKey: String,
        gatewayUrl: String, gatewayKey: String, confirmFreeTier: Boolean, log: (String) -> Unit
    ) {
        require(model.isNotBlank()) { "Masukkan ID model yang tepat" }
        require(loopbackUrl.matches(gatewayUrl)) { "URL gateway harus loopback HTTP" }
        require(gatewayKey.isNotBlank()) { "Kunci API gateway Cybara belum diisi" }
        if (provider != "kilo") require(providerKey.isNotBlank()) { "API key provider belum diisi" }
        val dataDir = File(context.filesDir, "csdata").apply { mkdirs() }
        val prefix = File(context.filesDir, "usr")
        val keyFile = File(context.filesDir, "provider-key-input")
        try {
            keyFile.delete()
            if (providerKey.isNotEmpty()) {
                keyFile.writeText(providerKey, Charsets.UTF_8)
                Os.chmod(keyFile.absolutePath, 384)
            }
            val env = baseEnv(context).apply {
                put("CS_DATA_DIR", dataDir.absolutePath)
                put("CYBARA_GATEWAY_URL", gatewayUrl)
                put("CYBARA_API_KEY", gatewayKey)
                put("CYBARA_PROVIDER", provider)
                put("CYBARA_MODEL", model)
                if (providerKey.isNotEmpty()) put("CYBARA_PROVIDER_KEY_FILE", keyFile.absolutePath)
                if (confirmFreeTier) {
                    put("CYBARA_CONFIRM_GROQ_FREE", "1")
                    put("CYBARA_CONFIRM_GOOGLE_FREE", "1")
                }
            }
            var registeredAgentId = ""
            run(context, "run-debian-register-provider.sh", env) { line ->
                if (line.startsWith("agent_id=")) registeredAgentId = line.substringAfter('=').trim()
                log(line)
            }
            require(Regex("^[A-Za-z0-9_-]{1,128}$").matches(registeredAgentId)) {
                "Cybara tidak mengembalikan ID Agent CS-next yang valid"
            }
            // Persist the exact configured agent only after provider/agent registration succeeds.
            check(
                context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
                    .putString("provider", provider).putString("model", model)
                    .putString("agent_id", registeredAgentId)
                    .putString("gateway_url", gatewayUrl).putString("gateway_api_key", gatewayKey)
                    .putInt("gateway_port", gatewayUrl.substringAfterLast(':').toInt())
                    .commit()
            ) { "Tidak dapat menyimpan pengaturan provider, Agent, dan gateway" }
            log("PASS: provider '$provider' tersimpan di Cybara.")
        } finally {
            keyFile.delete()
        }
    }

    fun applyGatewayPolicy(context: Context, gatewayUrl: String, gatewayKey: String, log: (String) -> Unit) {
        require(loopbackUrl.matches(gatewayUrl)) { "URL gateway harus loopback HTTP" }
        require(gatewayKey.isNotBlank()) { "Kunci API gateway Cybara belum diisi" }
        val env = baseEnv(context).apply {
            put("CS_DATA_DIR", File(context.filesDir, "csdata").apply { mkdirs() }.absolutePath)
            put("CYBARA_GATEWAY_URL", gatewayUrl)
            put("CYBARA_API_KEY", gatewayKey)
        }
        run(context, "run-debian-apply-gateway-policy.sh", env, log)
        val saved = context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
            .putString("gateway_url", gatewayUrl).putString("gateway_api_key", gatewayKey)
            .putInt("gateway_port", gatewayUrl.substringAfterLast(':').toInt())
            .commit()
        check(saved) { "Tidak dapat menyimpan pengaturan gateway" }
        log("PASS: kebijakan keamanan gateway Cybara diterapkan.")
    }

    fun registerMcpServers(
        context: Context, scope: String, gatewayUrl: String, gatewayKey: String,
        allowExtensions: Boolean, log: (String) -> Unit
    ) {
        require(loopbackUrl.matches(gatewayUrl)) { "URL gateway harus loopback HTTP" }
        require(gatewayKey.isNotBlank()) { "Kunci API gateway Cybara belum diisi" }
        require(uuidPair.matches(scope)) { "Scope MCP harus WORKSPACE_UUID:PROJECT_UUID" }
        val dataDir = File(context.filesDir, "csdata").apply { mkdirs() }
        File(dataDir, "workspaces").mkdirs()
        val env = baseEnv(context).apply {
            put("CS_DATA_DIR", dataDir.absolutePath)
            put("CYBARA_GATEWAY_URL", gatewayUrl)
            put("CYBARA_API_KEY", gatewayKey)
            put("CS_ALLOW_SCOPE", scope)
            put("CYBARA_EXTENSION_INSTALL", if (allowExtensions) "1" else "0")
        }
        val csEngine = RuntimeProvisioner.ensureCsEngine(context, log)
        if (File(csEngine, "engine/cs_mcp_server.py").isFile) env.put("CS_ENGINE_DIR", csEngine.absolutePath)
        run(context, "run-debian-register-mcp-servers.sh", env, log)
        val saved = context.getSharedPreferences("provider-settings", Context.MODE_PRIVATE).edit()
            .putString("gateway_url", gatewayUrl).putString("gateway_api_key", gatewayKey)
            .putInt("gateway_port", gatewayUrl.substringAfterLast(':').toInt())
            .putString("mcp_scope", scope).putBoolean("mcp_allow_extensions", allowExtensions)
            .commit()
        check(saved) { "Tidak dapat menyimpan pengaturan MCP gateway" }
        log("PASS: CS MCP servers terdaftar (extensions ${if (allowExtensions) "enabled" else "read-only"}).")
    }

    private fun baseEnv(context: Context): MutableMap<String, String> {
        val prefix = File(context.filesDir, "usr")
        return mutableMapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to File(context.filesDir, "home").absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
            "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath
        )
    }

    private fun run(context: Context, scriptName: String, env: MutableMap<String, String>, log: (String) -> Unit) {
        val scriptDir = File(context.filesDir, "runtime-scripts").apply { mkdirs() }
        scripts.forEach { name ->
            context.assets.open(name).use { input -> File(scriptDir, name).outputStream().use { output -> input.copyTo(output) } }
            File(scriptDir, name).setExecutable(true, true)
        }
        val prefix = File(context.filesDir, "usr")
        val home = File(context.filesDir, "home")
        val tmp = File(prefix, "tmp/csnext-proot").apply { mkdirs() }
        log("> $scriptName")
        val process = ProcessBuilder(File(prefix, "bin/bash").absolutePath, File(scriptDir, scriptName).absolutePath)
            .directory(context.filesDir).redirectErrorStream(true).redirectInput(File("/dev/null"))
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
                    put("TMPDIR", tmp.absolutePath)
                    put("APT_CONFIG", "${prefix.absolutePath}/etc/apt/apt.conf")
                    put("DEBIAN_FRONTEND", "noninteractive")
                    remove("LD_PRELOAD")
                }
            }.start()
        val outputLines = mutableListOf<String>()
        process.inputStream.bufferedReader().useLines { lines ->
            lines.forEach { line ->
                outputLines.add(line)
                log(line)
            }
        }
        val code = process.waitFor()
        check(code == 0) {
            val detail = outputLines
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .takeLast(4)
                .joinToString(" | ")
                .take(600)
            if (detail.isBlank()) "$scriptName gagal dengan kode $code"
            else "$scriptName gagal dengan kode $code: $detail"
        }
    }
}
