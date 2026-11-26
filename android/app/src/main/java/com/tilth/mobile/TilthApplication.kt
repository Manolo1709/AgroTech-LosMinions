
package com.tilth.mobile

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessagingService
import org.json.JSONObject

class TilthApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel("tilth_alerts", "Avisos de parcelas", NotificationManager.IMPORTANCE_HIGH)
        )
        if (FirebaseApp.getApps(this).isNotEmpty()) return
        runCatching {
            val config = assets.open("google-services.json").bufferedReader().use { JSONObject(it.readText()) }
            val project = config.getJSONObject("project_info")
            val client = config.getJSONArray("client").objects().first {
                it.getJSONObject("client_info").getJSONObject("android_client_info")
                    .getString("package_name") == packageName
            }
            FirebaseApp.initializeApp(this, FirebaseOptions.Builder()
                .setApplicationId(client.getJSONObject("client_info").getString("mobilesdk_app_id"))
                .setApiKey(client.getJSONArray("api_key").getJSONObject(0).getString("current_key"))
                .setGcmSenderId(project.getString("project_number"))
                .setProjectId(project.getString("project_id")).build())
        }
    }
}

class TilthMessaging : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        val store = LocalData(applicationContext)
        val login = store.login() ?: return
        runCatching {
            TilthApi(login.server, login.token).execute("/push-devices", "PUT", JSONObject().put("token", token))
        }
    }
}

fun firebaseReady(context: Context): Boolean = FirebaseApp.getApps(context).isNotEmpty()
