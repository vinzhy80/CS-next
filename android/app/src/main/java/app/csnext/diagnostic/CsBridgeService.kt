package app.csnext.diagnostic

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Foreground service that runs the authenticated CS-next Python Bridge inside
 * the app-private Debian ARM64 guest under PRoot. The app owns the Bridge
 * token and stores it only in private SharedPreferences.
 */
class CsBridgeService : Service() {
    companion object {
        const val ACTION_START = "app.csnext.diagnostic.action.START_BRIDGE"
        const val ACTION_STOP = "app.csnext.diagnostic.action.STOP_BRIDGE"
        const val PREFS = "bridge-settings"
        private const val CHANNEL_ID = "csnext-bridge"
        private const val NOTIFICATION_ID = 8765
        private const val RESTART_DELAY_MS = 3000L

        @Volatile
        var isRunning: Boolean = false
    }

    private val logLock = Any()
    private var supervisor: Thread? = null
    private var currentProcess: Process? = null

    @Volatile
    private var stopping = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopBridge()
            return START_NOT_STICKY
        }
        startForeground(NOTIFICATION_ID, buildNotification("Menyiapkan layanan data lokal…"))
        RuntimeStatusStore.writeBridge(this, "starting", "Menyiapkan layanan data lokal")
        startSupervisor()
        return START_STICKY
    }

    private fun startSupervisor() {
        if (supervisor?.isAlive == true) return
        stopping = false
        isRunning = true
        supervisor = Thread({ supervise() }, "cs-next-bridge").apply { start() }
    }

    private fun supervise() {
        val prefix = File(filesDir, "usr")
        val rootfs = File(prefix, "var/lib/proot-distro/containers/cs-debian/rootfs")
        val engine = try {
            RuntimeProvisioner.ensureCsEngine(this) { log(it) }
        } catch (e: Exception) {
            log("FAIL: cannot extract bundled CS engine: ${e.javaClass.simpleName}: ${e.message}")
            stopBridge("failed", "Mesin CS tidak dapat diekstrak")
            return
        }
        if (!File(engine, "engine/bridge.py").isFile) {
            log("FAIL: CS engine is missing under ${engine.absolutePath}; provide filesDir/csengine/engine/bridge.py")
            stopBridge("failed", "Berkas Bridge tidak ditemukan")
            return
        }
        val dataDir = File(filesDir, "csdata").apply { mkdirs() }
        val importDir = File(dataDir, "import-staging").apply { mkdirs() }
        val script = try {
            extractBridgeScript()
        } catch (e: Exception) {
            log("FAIL: cannot extract Bridge script: ${e.javaClass.simpleName}: ${e.message}")
            stopBridge("failed", "Skrip Bridge tidak dapat diekstrak")
            return
        }

        while (!stopping) {
            // Re-read the saved token/port on every attempt so a port change
            // changes made in the app take effect after a service restart.
            val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
            val token = prefs.getString("bridge_token", "").orEmpty().trim()
            val port = prefs.getInt("bridge_port", 8765)
            if (token.length < 32) {
                log("FAIL: Bridge token is missing or shorter than 32 characters")
                stopBridge("failed", "Token layanan lokal hilang atau kurang dari 32 karakter")
                return
            }
            if (port !in 1024..65535) {
                log("FAIL: Bridge port is invalid: $port")
                stopBridge("failed", "Port layanan lokal tidak valid: $port")
                return
            }
            val process = try {
                val home = File(filesDir, "home")
                val runtimeTmp = File(prefix, "tmp/csnext-proot")
                runtimeTmp.mkdirs()
                ProcessBuilder(File(prefix, "bin/bash").absolutePath, script.absolutePath)
                    .directory(filesDir)
                    .redirectErrorStream(true)
                    .apply {
                        environment().apply {
                            put("PREFIX", prefix.absolutePath)
                            put("TERMUX_PREFIX", prefix.absolutePath)
                            put("TERMUX__PREFIX", prefix.absolutePath)
                            put("TERMUX__HOME", home.absolutePath)
                            put("HOME", home.absolutePath)
                            put("PATH", "${prefix.absolutePath}/bin")
                            put("LD_LIBRARY_PATH", "${prefix.absolutePath}/lib")
                            put("TMPDIR", runtimeTmp.absolutePath)
                            put("PROOT_PREFIX", prefix.absolutePath)
                            put("PROOT_BIN", File(prefix, "bin/proot").absolutePath)
                            put("DEBIAN_ROOTFS", rootfs.absolutePath)
                            put("CS_ENGINE_DIR", engine.absolutePath)
                            put("CS_DATA_DIR", dataDir.absolutePath)
                            put("CS_IMPORT_DIR", importDir.absolutePath)
                            put("CSNEXT_BRIDGE_PORT", port.toString())
                            put("CSNEXT_BRIDGE_TOKEN", token)
                            remove("LD_PRELOAD")
                        }
                    }
                    .start()
            } catch (e: Exception) {
                if (stopping) break
                log("bridge start failed: ${e.javaClass.simpleName}: ${e.message}")
                RuntimeStatusStore.writeBridge(this, "restarting", "Proses Bridge gagal dimulai: ${e.message ?: e.javaClass.simpleName}")
                updateNotification("Layanan gagal dimulai; mencoba lagi…")
                sleepBeforeRestart()
                continue
            }
            currentProcess = process
            log("started CS-next Bridge process on 127.0.0.1:$port")
            RuntimeStatusStore.writeBridge(this, "running", "127.0.0.1:$port")
            updateNotification("Bridge aktif di 127.0.0.1:$port")
            try {
                process.inputStream.bufferedReader().useLines { lines ->
                    lines.forEach { appendLog(it) }
                }
                val code = process.waitFor()
                log("bridge exited with code $code")
                RuntimeStatusStore.writeBridge(this, "restarting", "Proses Bridge berhenti dengan kode $code")
            } catch (e: Exception) {
                if (!stopping) log("bridge stream error: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                currentProcess = null
            }
            if (!stopping) {
                updateNotification("Bridge berhenti; memulai ulang…")
                sleepBeforeRestart()
            }
        }
        isRunning = false
    }

    private fun sleepBeforeRestart() {
        if (stopping) return
        log("restarting Bridge in ${RESTART_DELAY_MS / 1000}s")
        try {
            Thread.sleep(RESTART_DELAY_MS)
        } catch (_: InterruptedException) {
            // Service is stopping.
        }
    }

    private fun stopBridge(status: String = "stopped", detail: String = "") {
        stopping = true
        isRunning = false
        RuntimeStatusStore.writeBridge(this, status, detail)
        currentProcess?.destroy()
        currentProcess = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun updateNotification(text: String) {
        try {
            getSystemService(NotificationManager::class.java)
                .notify(NOTIFICATION_ID, buildNotification(text))
        } catch (_: Exception) {
            // A notification update failure must not stop the supervisor.
        }
    }

    private fun extractBridgeScript(): File {
        val scripts = File(filesDir, "runtime-scripts")
        scripts.mkdirs()
        val script = File(scripts, "run-debian-bridge.sh")
        assets.open("run-debian-bridge.sh").use { input ->
            script.outputStream().use { output -> input.copyTo(output) }
        }
        script.setExecutable(true, true)
        return script
    }

    private fun logDir(): File = File(filesDir, "logs").apply { mkdirs() }

    private fun logFile(): File = File(logDir(), "cs-bridge.log")

    private fun appendLog(line: String) {
        synchronized(logLock) {
            try {
                logFile().appendText(line + "\n")
            } catch (_: Exception) {
                // Never crash the supervisor on a log write failure.
            }
        }
    }

    private fun log(message: String) {
        val stamp = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
        appendLog("[$stamp] $message")
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java)
            val channel = NotificationChannel(
                CHANNEL_ID,
                "CS-next Bridge",
                NotificationManager.IMPORTANCE_LOW
            ).apply { description = "Keeps the authenticated local CS-next Bridge running" }
            manager.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(text: String): Notification {
        val openIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, HomeActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("CS-next Bridge")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentIntent(openIntent)
            .setOngoing(true)
            .build()
    }

    override fun onDestroy() {
        stopping = true
        isRunning = false
        currentProcess?.destroy()
        currentProcess = null
        val previous = RuntimeStatusStore.readBridge(this).first
        if (previous == "running" || previous == "starting" || previous == "restarting") {
            RuntimeStatusStore.writeBridge(this, "stopped", "Layanan data lokal dihentikan")
        }
        supervisor?.interrupt()
        supervisor = null
        super.onDestroy()
    }
}
