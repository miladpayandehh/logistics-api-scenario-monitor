package io.github.logisticsmonitor;

import android.app.*;
import android.content.Intent;
import android.os.Build;
import android.content.pm.PackageManager;
import android.Manifest;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;
import org.json.JSONObject;

public final class MessagingService extends FirebaseMessagingService {
    @Override public void onNewToken(String token){SettingsStore s=new SettingsStore(this);if(s.url().isEmpty()||s.token().isEmpty()||s.device().isEmpty())return;new Thread(()->{try{String previous=s.device();String id=MonitorApi.call(s.url(),s.token(),"/api/devices",new JSONObject().put("token",token)).getString("id");if(!previous.equals(id))MonitorApi.call(s.url(),s.token(),"/api/devices/revoke",new JSONObject().put("id",previous));s.device(id);}catch(Exception ignored){/* User can re-register from settings. */}}).start();}
    @Override public void onMessageReceived(RemoteMessage m){String id=m.getData().get("id"),level=m.getData().get("level"),message=m.getData().get("message");if(id==null||level==null||message==null||!(level.equals("warning")||level.equals("critical")||level.equals("recovery")))return;if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return;
        NotificationManager nm=getSystemService(NotificationManager.class);nm.createNotificationChannel(new NotificationChannel("incidents","API incidents",NotificationManager.IMPORTANCE_HIGH));PendingIntent pi=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);Notification n=new Notification.Builder(this,"incidents").setSmallIcon(R.drawable.ic_notification).setContentTitle("API "+level).setContentText(message).setStyle(new Notification.BigTextStyle().bigText(message)).setAutoCancel(true).setContentIntent(pi).build();nm.notify(id,id.hashCode(),n);}
}
