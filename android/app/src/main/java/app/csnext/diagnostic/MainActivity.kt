package app.csnext.diagnostic

import android.app.Activity
import android.os.Bundle
import android.system.Os
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.util.concurrent.Executors
import java.util.zip.ZipInputStream

class MainActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var output: TextView
    private lateinit var runButton: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        output = TextView(this).apply {
            textSize = 12f
            setPadding(16, 16, 16, 16)
            text = "CS-next · Android runtime diagnostic\nPoco/ARM64 target · no product UI"
        }
        runButton = Button(this).apply {
            text = "Install & test Debian runtime"
            setOnClickListener {
                isEnabled = false
                appendLog("\nStarting setup…")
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
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(16, 16, 16, 16)
            addView(runButton)
            addView(ScrollView(this@MainActivity).apply {
                addView(output)
            }, LinearLayout.LayoutParams(-1, 0, 1f))
        }
        setContentView(root)
    }

    private fun appendLog(line: String) {
        runOnUiThread { output.append("\n$line") }
    }

    private fun runDiagnostic() {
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

        val scriptNames = listOf(
            "prepare-proot.sh",
            "install-debian-rootfs.sh",
            "run-debian-proot-probe.sh"
        )
        for (name in scriptNames) {
            assets.open(name).use { input ->
                File(scripts, name).outputStream().use { input.copyTo(it) }
            }
            File(scripts, name).setExecutable(true, true)
        }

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
        appendLog("\nPASS: Debian ARM64 runtime probe completed.")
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
Dir::Bin::Methods "${prefix.absolutePath}/lib/apt/methods/";
Acquire::https::Verify-Peer "true";
Acquire::https::Verify-Host "true";
Dpkg::Options:: "--force-configure-any";
Dpkg::Options:: "--force-bad-path";
Dpkg::Options:: "--instdir=${prefix.absolutePath}";
"""
        )
        File(prefix, "var/log/apt").mkdirs()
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
