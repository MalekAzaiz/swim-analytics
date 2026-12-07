package io.swimlogger

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import org.json.JSONObject
import java.io.BufferedWriter
import java.io.File
import java.io.FileWriter
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID
import kotlin.math.sqrt

/**
 * Foreground service that logs raw sensor events to one CSV per sensor.
 * Timestamps are SensorEvent.timestamp (ns, elapsedRealtimeNanos clock);
 * meta.json holds the anchor to convert them to epoch time.
 */
class RecorderService : Service(), SensorEventListener {

    companion object {
        const val EXTRA_WRIST = "wrist"
        const val EXTRA_POOL = "pool"
        const val EXTRA_ACTIVITY = "activity"
        const val FORMAT_VERSION = 2
        const val APP_VERSION = "0.3"
        private const val CHANNEL = "recording"
        private const val SAMPLING_US = 10_000 // 100 Hz
        private const val FLUSH_MS = 2_000L

        @Volatile var running = false
        @Volatile var startElapsedNs = 0L
        @Volatile var accCount = 0L
        @Volatile var sessionName = ""
    }

    private class Stream(val name: String, val sensor: Sensor, val writer: BufferedWriter) {
        var count = 0L
        var firstNs = 0L
        var lastNs = 0L
    }

    private lateinit var sensorManager: SensorManager
    private lateinit var thread: HandlerThread
    private lateinit var handler: Handler
    private var wakeLock: PowerManager.WakeLock? = null
    private val streams = HashMap<Sensor, Stream>()
    private lateinit var dir: File
    private lateinit var meta: JSONObject

    private val flusher = object : Runnable {
        override fun run() {
            streams.values.forEach { it.writer.flush() }
            accCount = streams.values.firstOrNull { it.name == "acc" }?.count ?: 0
            handler.postDelayed(this, FLUSH_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (running) return START_NOT_STICKY
        startForegroundCompat()

        wakeLock = (getSystemService(Context.POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "motionlogger:rec")
            .apply { acquire(4 * 60 * 60 * 1000L) } // safety cap: 4 h

        val startEpochMs = System.currentTimeMillis()
        val startElapsed = SystemClock.elapsedRealtimeNanos()
        val fmt = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US)
        sessionName = fmt.format(Date(startEpochMs))
        dir = File(getExternalFilesDir(null), "sessions/$sessionName").apply { mkdirs() }

        sensorManager = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val wanted = listOf(
            "acc" to Sensor.TYPE_ACCELEROMETER,
            "gyro" to Sensor.TYPE_GYROSCOPE,
            "mag" to Sensor.TYPE_MAGNETIC_FIELD,
            "rot" to Sensor.TYPE_ROTATION_VECTOR,
            "baro" to Sensor.TYPE_PRESSURE,
            "hr" to Sensor.TYPE_HEART_RATE,
        )
        val sensorsMeta = JSONObject()
        for ((name, type) in wanted) {
            val s = sensorManager.getDefaultSensor(type) ?: continue
            val w = BufferedWriter(FileWriter(File(dir, "$name.csv")), 1 shl 16)
            w.write(
                when (name) {
                    "hr" -> "t_ns,bpm,accuracy\n"
                    "rot" -> "t_ns,qx,qy,qz,qw\n"
                    "baro" -> "t_ns,hpa\n"
                    else -> "t_ns,x,y,z\n"
                }
            )
            streams[s] = Stream(name, s, w)
            sensorsMeta.put(name, JSONObject().put("name", s.name).put("vendor", s.vendor)
                .put("min_delay_us", s.minDelay).put("max_range", s.maximumRange.toDouble())
                .put("resolution", s.resolution.toDouble()))
        }

        val activity = intent?.getStringExtra(EXTRA_ACTIVITY) ?: "swim"
        meta = JSONObject()
            .put("format_version", FORMAT_VERSION)
            .put("session_id", UUID.randomUUID().toString())
            .put("app_version", APP_VERSION)
            .put("activity", activity)
            .put("device_model", Build.MODEL)
            .put("device_manufacturer", Build.MANUFACTURER)
            .put("android_sdk", Build.VERSION.SDK_INT)
            .put("wrist", intent?.getStringExtra(EXTRA_WRIST) ?: "unknown")
            .put("pool_length_m", if (activity == "swim") intent?.getIntExtra(EXTRA_POOL, 0) ?: 0 else JSONObject.NULL)
            .put("timezone", TimeZone.getDefault().id)
            .put("start_epoch_ms", startEpochMs)
            .put("start_elapsed_ns", startElapsed)
            .put("battery_start_pct", battery())
            .put("battery_start_temp_c", batteryTemp())
            .put("requested_rate_hz", 1_000_000 / SAMPLING_US)
            .put("units", JSONObject().put("acc", "m/s2 (gravity included)")
                .put("gyro", "rad/s").put("mag", "uT").put("hr", "bpm")
                .put("rot", "unit quaternion, Android ROTATION_VECTOR (earth frame)")
                .put("baro", "hPa"))
            .put("t_ns_clock", "elapsedRealtimeNanos; epoch_ns = t_ns - start_elapsed_ns + start_epoch_ms*1e6")
            .put("sensors", sensorsMeta)
            .put("completed", false)
        writeMeta()

        thread = HandlerThread("sensors", android.os.Process.THREAD_PRIORITY_URGENT_DISPLAY).apply { start() }
        handler = Handler(thread.looper)
        for (st in streams.values) {
            sensorManager.registerListener(this, st.sensor, SAMPLING_US, 0, handler)
        }
        handler.postDelayed(flusher, FLUSH_MS)

        startElapsedNs = startElapsed
        accCount = 0
        running = true
        return START_NOT_STICKY
    }

    override fun onSensorChanged(e: SensorEvent) {
        val st = streams[e.sensor] ?: return
        val v = e.values
        val line = when (st.name) {
            "hr" -> "${e.timestamp},${v[0]},${e.accuracy}\n"
            "baro" -> "${e.timestamp},${v[0]}\n"
            "rot" -> {
                // w (values[3]) is optional on some devices: rebuild it from the unit norm
                val w = if (v.size > 3) v[3]
                else sqrt(maxOf(0f, 1f - v[0] * v[0] - v[1] * v[1] - v[2] * v[2]))
                "${e.timestamp},${v[0]},${v[1]},${v[2]},$w\n"
            }
            else -> "${e.timestamp},${v[0]},${v[1]},${v[2]}\n"
        }
        st.writer.write(line)
        if (st.count == 0L) st.firstNs = e.timestamp
        st.lastNs = e.timestamp
        st.count++
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onDestroy() {
        if (running) {
            sensorManager.unregisterListener(this)
            // finish on the sensor thread so no write races the close
            handler.removeCallbacks(flusher)
            handler.post {
                val stats = JSONObject()
                for (st in streams.values) {
                    st.writer.flush(); st.writer.close()
                    val dur = (st.lastNs - st.firstNs) / 1e9
                    stats.put(st.name, JSONObject().put("samples", st.count)
                        .put("duration_s", dur)
                        .put("measured_rate_hz", if (dur > 0) (st.count - 1) / dur else 0.0))
                }
                meta.put("stop_epoch_ms", System.currentTimeMillis())
                    .put("stop_elapsed_ns", SystemClock.elapsedRealtimeNanos())
                    .put("stats", stats)
                    .put("battery_end_pct", battery())
                    .put("battery_end_temp_c", batteryTemp())
                    .put("completed", true)
                writeMeta()
                thread.quitSafely()
            }
            running = false
        }
        wakeLock?.let { if (it.isHeld) it.release() }
        super.onDestroy()
    }

    private fun battery(): Int =
        (getSystemService(Context.BATTERY_SERVICE) as BatteryManager)
            .getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)

    private fun batteryTemp(): Double {
        val i = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        return (i?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / 10.0
    }

    private fun writeMeta() = File(dir, "meta.json").writeText(meta.toString(2))

    private fun startForegroundCompat() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Recording", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        val n = Notification.Builder(this, CHANNEL)
            .setContentTitle("Motion Logger")
            .setContentText("Enregistrement en cours")
            .setSmallIcon(R.drawable.ic_stat_logger)
            .setContentIntent(open)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH)
        } else {
            startForeground(1, n)
        }
    }
}
