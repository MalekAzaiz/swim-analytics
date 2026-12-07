package io.swimlogger

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {

    private val activities = listOf("swim" to "Natation", "run" to "Course", "bike" to "Vélo", "other" to "Autre")

    private val ui = Handler(Looper.getMainLooper())
    private lateinit var status: TextView
    private lateinit var startStop: Button
    private lateinit var activityBtn: Button
    private lateinit var wristBtn: Button
    private lateinit var poolBtn: Button
    private var activity = "swim"
    private var wrist = "left"
    private var pool = 25

    private val tick = object : Runnable {
        override fun run() { refresh(); ui.postDelayed(this, 1000) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("cfg", Context.MODE_PRIVATE)
        activity = prefs.getString("activity", "swim")!!
        wrist = prefs.getString("wrist", "left")!!
        pool = prefs.getInt("pool", 25)

        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(24, 40, 24, 40)
        }
        status = TextView(this).apply { textSize = 14f; gravity = Gravity.CENTER; setTextColor(Color.WHITE) }
        startStop = Button(this).apply { setOnClickListener { toggle() } }
        activityBtn = Button(this).apply {
            setOnClickListener {
                val i = activities.indexOfFirst { it.first == activity }
                activity = activities[(i + 1) % activities.size].first
                prefs.edit().putString("activity", activity).apply(); refresh()
            }
        }
        wristBtn = Button(this).apply {
            setOnClickListener {
                wrist = if (wrist == "left") "right" else "left"
                prefs.edit().putString("wrist", wrist).apply(); refresh()
            }
        }
        poolBtn = Button(this).apply {
            setOnClickListener {
                pool = if (pool == 25) 50 else 25
                prefs.edit().putInt("pool", pool).apply(); refresh()
            }
        }
        listOf(status, startStop, activityBtn, wristBtn, poolBtn).forEach { col.addView(it) }
        setContentView(ScrollView(this).apply { addView(col) })

        requestPermissions(arrayOf(Manifest.permission.BODY_SENSORS,
            Manifest.permission.POST_NOTIFICATIONS), 1)
    }

    override fun onResume() { super.onResume(); ui.post(tick) }
    override fun onPause() { super.onPause(); ui.removeCallbacks(tick) }

    private fun toggle() {
        val i = Intent(this, RecorderService::class.java)
        if (RecorderService.running) {
            stopService(i)
        } else {
            i.putExtra(RecorderService.EXTRA_ACTIVITY, activity)
                .putExtra(RecorderService.EXTRA_WRIST, wrist)
                .putExtra(RecorderService.EXTRA_POOL, pool)
            startForegroundService(i)
        }
        ui.postDelayed({ refresh() }, 300)
    }

    private fun refresh() {
        val rec = RecorderService.running
        startStop.text = if (rec) "STOP" else "START"
        startStop.setBackgroundColor(if (rec) Color.rgb(180, 30, 30) else Color.rgb(20, 120, 60))
        activityBtn.text = "Activité : " + activities.first { it.first == activity }.second
        wristBtn.text = "Poignet : " + if (wrist == "left") "gauche" else "droit"
        poolBtn.text = "Bassin : $pool m"
        poolBtn.visibility = if (activity == "swim") View.VISIBLE else View.GONE
        listOf(activityBtn, wristBtn, poolBtn).forEach { it.isEnabled = !rec }
        status.text = if (rec) {
            val s = (SystemClock.elapsedRealtimeNanos() - RecorderService.startElapsedNs) / 1_000_000_000
            val hz = if (s > 2) RecorderService.accCount / s.toDouble() else 0.0
            "%d:%02d:%02d\n~%.0f Hz".format(s / 3600, s / 60 % 60, s % 60, hz)
        } else "Motion Logger v${RecorderService.APP_VERSION}\nPrêt"
    }
}
