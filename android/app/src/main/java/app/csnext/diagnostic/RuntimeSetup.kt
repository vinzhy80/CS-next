package app.csnext.diagnostic

import android.content.Context
import android.system.Os
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.util.zip.ZipInputStream

/**
 * One-tap local runtime provisioning shared by the diagnostic screen and the
 * product app: Termux bootstrap, Debian ARM64 rootfs (PRoot), CS engine and the
 * Cybara ARM64 binary. No user shell is needed and nothing is downloaded
 * outside the pinned bootstrap and the existing RuntimeProvisioner sources.
 */
internal object RuntimeSetup {
    private const val READY_MARKER = "runtime-ready-v1"

    val scripts = listOf(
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

    fun extractScripts(context: Context) {
        val dir = File(context.filesDir, "runtime-scripts").apply { mkdirs() }
        for (name in scripts) {
            context.assets.open(name).use { input ->
                File(dir, name).outputStream().use { output -> input.copyTo(output) }
            }
            File(dir, name).setExecutable(true, true)
        }
    }

    fun isRuntimeReady(context: Context): Boolean {
        val files = context.filesDir
        val prefix = File(files, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        return File(files, READY_MARKER).isFile &&
            File(prefix, "bin/bash").canExecute() &&
            File(prefix, "bin/proot").canExecute() &&
            File(prefix, "libexec/proot/loader").exists() &&
            File(rootfs, "etc/os-release").isFile &&
            File(files, "csengine/engine/bridge.py").isFile &&
            File(files, "cybara/cybara").isFile
    }

    /** Provisions the local runtime once and records a marker for later starts. */
    fun ensureRuntime(context: Context, log: (String) -> Unit) {
        if (isRuntimeReady(context)) {
            log("Runtime lokal sudah siap.")
            return
        }
        provision(context, log)
        check(isRuntimeReady(context)) { "Runtime lokal belum lengkap setelah penyiapan." }
    }

    fun provision(context: Context, log: (String) -> Unit) {
        check(android.os.Build.SUPPORTED_ABIS.any { it == "arm64-v8a" }) {
            "Aplikasi ini hanya mendukung perangkat ARM64; ABIs=${android.os.Build.SUPPORTED_ABIS.joinToString()}"
        }
        val prefix = File(context.filesDir, "usr")
        val home = File(context.filesDir, "home")
        prefix.mkdirs()
        home.mkdirs()
        if (!File(prefix, "bin/bash").canExecute()) {
            log("Mengekstrak bootstrap Termux ARM64…")
            installBootstrap(context, prefix, log)
        } else {
            log("Bootstrap sudah tersedia.")
        }
        verifyBootstrap(prefix, log)
        configureApt(context, prefix)
        extractScripts(context)
        val scriptDir = File(context.filesDir, "runtime-scripts")
        val env = mapOf(
            "PREFIX" to prefix.absolutePath,
            "TERMUX_PREFIX" to prefix.absolutePath,
            "CS_RUNTIME_HOME" to home.absolutePath,
            "PROOT_PREFIX" to prefix.absolutePath,
            "PROOT_BIN" to File(prefix, "bin/proot").absolutePath,
            "DEBIAN_ROOTFS" to File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs").absolutePath,
            "TERMUX_APP__PACKAGE_NAME" to context.packageName
        )
        runScript(context, File(scriptDir, "prepare-proot.sh"), env, log)
        runScript(context, File(scriptDir, "install-debian-rootfs.sh"), env, log)
        runScript(context, File(scriptDir, "run-debian-proot-probe.sh"), env, log)
        RuntimeProvisioner.ensureCsEngine(context, log)
        RuntimeProvisioner.ensureCybaraBinary(context, log)
        File(context.filesDir, READY_MARKER).writeText(
            "cybara=${RuntimeProvisioner.CYBARA_VERSION}\n", Charsets.UTF_8
        )
        log("Runtime lokal siap: Debian ARM64 + CS engine + Cybara v${RuntimeProvisioner.CYBARA_VERSION}.")
    }

    private fun runScript(context: Context, script: File, env: Map<String, String>, log: (String) -> Unit) {
        log("> ${script.name}")
        val prefix = File(context.filesDir, "usr")
        val home = File(context.filesDir, "home")
        val runtimeTmp = File(prefix, "tmp/csnext-proot").apply { mkdirs() }
        val process = ProcessBuilder(File(prefix, "bin/bash").absolutePath, script.absolutePath)
            .directory(context.filesDir)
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
        process.inputStream.bufferedReader().useLines { lines -> lines.forEach(log) }
        val code = process.waitFor()
        check(code == 0) { "${script.name} keluar dengan kode $code" }
    }

    private fun verifyBootstrap(prefix: File, log: (String) -> Unit) {
        listOf("bin/bash", "bin/apt-get", "bin/dpkg", "bin/env").forEach { relative ->
            val file = File(prefix, relative)
            check(file.isFile && file.canExecute()) {
                "Executable bootstrap hilang atau tidak dapat dijalankan: $relative"
            }
        }
        val sources = File(prefix, "etc/apt/sources.list")
        check(sources.isFile && sources.readText().isNotBlank()) { "Sumber APT bootstrap hilang atau kosong" }
        log("Pemeriksaan bootstrap lulus: Bash, APT, dpkg, env, dan sumber paket.")
    }

    private fun installBootstrap(context: Context, prefix: File, log: (String) -> Unit) {
        val staging = File(context.filesDir, "usr-staging")
        staging.deleteRecursively()
        check(staging.mkdirs()) { "Tidak dapat membuat direktori staging bootstrap" }
        val pendingLinks = mutableListOf<Pair<String, File>>()
        val termuxPrefix = "/data/data/com.termux/files/usr"
        context.assets.open("bootstrap-aarch64.zip").use { source ->
            ZipInputStream(source).use { zip ->
                var entry = zip.nextEntry
                val buffer = ByteArray(8192)
                while (entry != null) {
                    if (entry.name == "SYMLINKS.txt") {
                        val text = zip.readBytes().toString(Charsets.UTF_8)
                        text.lineSequence().filter { it.isNotBlank() }.forEach { line ->
                            val separator = line.indexOf('←')
                            require(separator > 0 && separator == line.lastIndexOf('←')) { "Baris SYMLINKS tidak valid" }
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
        check(pendingLinks.isNotEmpty()) { "SYMLINKS.txt bootstrap tidak ada" }
        pendingLinks.forEach { (target, link) ->
            link.delete()
            Os.symlink(target, link.absolutePath)
        }
        prefix.deleteRecursively()
        check(staging.renameTo(prefix)) { "Tidak dapat mengaktifkan bootstrap" }
        File(context.filesDir, "home").mkdirs()
        File(prefix, "tmp").mkdirs()
        configureApt(context, prefix)
        log("Bootstrap diekstrak.")
    }

    private fun safeEntry(root: File, name: String): File {
        require(name.isNotBlank() && !name.startsWith("/") && !name.contains('\\'))
        require(name.split('/').none { it == ".." })
        val base = root.canonicalFile
        val result = File(base, name).canonicalFile
        require(result.path.startsWith(base.path + File.separator)) { "Path arsip keluar dari staging: $name" }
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
        require(limit <= 8192) { "Shebang skrip bootstrap melebihi 8192 byte: ${file.name}" }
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

    private fun configureApt(context: Context, prefix: File) {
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
                check(termuxUsr.delete()) { "Tidak dapat menghapus tautan apt-root lama: ${termuxUsr.absolutePath}" }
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
                .replace("com.termux", context.packageName)
            require(!Regex("(?im)^\\s*deb(?:-src)?\\s+(?:\\[[^\\r\\n]*\\]\\s+)?http://").containsMatchIn(updated))
            require(!Regex("(?i)\\btrusted\\s*=\\s*yes\\b").containsMatchIn(updated))
            sources.writeText(updated)
        }
        listOf(
            "var/lib/dpkg/info", "var/lib/dpkg/updates", "var/lib/dpkg/triggers",
            "var/cache/apt/archives/partial", "var/lib/apt/lists/partial"
        ).forEach { File(prefix, it).mkdirs() }
    }
}
