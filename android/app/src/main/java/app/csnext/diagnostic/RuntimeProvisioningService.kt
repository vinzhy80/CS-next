package app.csnext.diagnostic

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log

/**
 * Foreground service that provisions the app-private Debian/PRoot runtime,
 * CS engine, and Cybara binary once. Provisioning continues when the user
 * leaves the screen or the activity is recreated; the current step and any
 * failure are written to [RuntimeStatusStore] so the product UI can show the
 * real state on resume.
 */
class RuntimeProvisioningService : Service() {
    companion object {
        const val ACTION_START = "app.csnext.diagnostic.action.START_RUNTIME"
        const val ACTION_STOP = "app.csnext.diagnostic.action.STOP_RUNTIME"
        private const val CHANNEL_ID = "csnext-runtime"
        const val NOTIFICATION_ID = 8764

        @Volatile
        var isRunning: Boolean = false

        /** Replaceable for JVM tests only; production uses [RuntimeSetup.ensureRuntime]. */
        @Volatile
        var provisionRunner: (Context, (String) -> Unit) -> Unit = { context, log ->
            RuntimeSetup.ensureRuntime(context, log)
        }

        fun requestStart(context: Context) {
            val intent = Intent(context, RuntimeProvisioningService::class.java)
                .setAction(ACTION_START)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun requestStop(context: Context) {
            context.stopService(Intent(context, RuntimeProvisioningService::class.java))
        }
    }

    private var worker: Thread? = null

    @Volatile
    private var stopping = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopping = true
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }
        startForeground(NOTIFICATION_ID, buildNotification("Menyiapkan ruang kerja…"))
        if (worker?.isAlive != true) {
            stopping = false
            isRunning = true
            RuntimeStatusStore.write(this, RuntimeStatusStore.Phase.RUNNING, "Menyiapkan ruang kerja…")
            worker = Thread({ provision() }, "cs-next-runtime").apply { start() }
        }
        return START_NOT_STICKY
    }

    private fun provision() {
        var lastLine = "Menyiapkan ruang kerja…"
        try {
            provisionRunner(this) { line ->
                if (!stopping) {
                    lastLine = line
                    RuntimeStatusStore.write(this, RuntimeStatusStore.Phase.RUNNING, line)
                    val progress = RuntimeSetupProgressMapper.fromMessage(line)
                    val notificationText = progress?.let {
                        "Tahap ${it.step}/${RuntimeSetupProgressMapper.TOTAL_STEPS}: ${it.title}"
                    } ?: "Menyiapkan komponen lokal…"
                    updateNotification(notificationText)
                    Log.i("CsNextRuntime", line)
                }
            }
            if (!stopping) {
                RuntimeStatusStore.write(this, RuntimeStatusStore.Phase.READY, "Runtime lokal siap.")
                updateNotification("Ruang kerja siap")
            }
        } catch (e: Throwable) {
            if (!stopping) {
                val message = e.message?.takeIf { it.isNotBlank() } ?: e.javaClass.simpleName
                RuntimeStatusStore.write(this, RuntimeStatusStore.Phase.FAILED, lastLine, message)
                updateNotification("Penyiapan gagal: $message")
                Log.i("CsNextRuntime", "FAIL: $message")
            }
        } finally {
            isRunning = false
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
        }
    }

    private fun updateNotification(text: String) {
        try {
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, buildNotification(text))
        } catch (_: Exception) {
            // A notification update failure must not stop provisioning.
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java)
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Penyiapan ruang kerja",
                NotificationManager.IMPORTANCE_LOW
            ).apply { description = "Keeps first-run workspace setup running in the background" }
            manager.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(text: String): Notification {
        val openIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, ProductShellActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("CS-next")
            .setContentText(text.take(120))
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentIntent(openIntent)
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .build()
    }

    override fun onDestroy() {
        stopping = true
        isRunning = false
        worker?.interrupt()
        worker = null
        super.onDestroy()
    }
}
