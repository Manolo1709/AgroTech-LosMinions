
package com.tilth.mobile

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

internal const val PARCEL_EXTRA = "tilth_parcel_id"
internal const val DEMO_NOTICE_EXTRA = "tilth_demo_notice"
internal const val ALERT_CHANNEL = "tilth_alerts"

internal fun showDemoNotice(context: Context, parcel: Int) {
    val launch = Intent(context, MainActivity::class.java).apply {
        flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
        putExtra(PARCEL_EXTRA, parcel.toString())
        putExtra(DEMO_NOTICE_EXTRA, true)
    }
    val tap = PendingIntent.getActivity(context, parcel, launch,
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    val notification = NotificationCompat.Builder(context, ALERT_CHANNEL)
        .setSmallIcon(R.drawable.state_alerta)
        .setContentTitle("Tilth · Aviso de prueba")
        .setContentText("Toca para abrir la parcela de demostración.")
        .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
        .setContentIntent(tap)
        .setAutoCancel(true)
        .build()
    NotificationManagerCompat.from(context).notify("tilth-demo", parcel, notification)
}
