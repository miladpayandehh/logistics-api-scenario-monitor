package io.github.logisticsmonitor;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Build;
import android.widget.*;
import android.view.View;
import android.text.InputType;
import com.google.firebase.FirebaseApp;
import com.google.firebase.messaging.FirebaseMessaging;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.*;

public final class MainActivity extends Activity {
    private final ExecutorService executor=Executors.newSingleThreadExecutor();
    private SettingsStore settings;private LinearLayout root,results;private TextView status;private EditText url,token;
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView text(String value,int size,int color){TextView v=new TextView(this);v.setText(value);v.setTextSize(size);v.setTextColor(color);v.setPadding(0,dp(5),0,dp(5));return v;}
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setOnClickListener(v->action.run());return b;}
    @Override public void onCreate(Bundle b){super.onCreate(b);settings=new SettingsStore(this);NotificationManager nm=getSystemService(NotificationManager.class);nm.createNotificationChannel(new NotificationChannel("incidents","API incidents",NotificationManager.IMPORTANCE_HIGH));
        ScrollView scroll=new ScrollView(this);root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(20),dp(20),dp(20),dp(20));root.setBackgroundColor(Color.rgb(244,247,250));scroll.addView(root);setContentView(scroll);
        root.addView(text("Logistics API Monitor",24,0xff142b40));root.addView(text("Scenario-level evidence · V3 / V4",14,0xff596a7b));url=new EditText(this);url.setHint("https://monitor.example.invalid");url.setSingleLine(true);url.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);url.setText(settings.url());root.addView(url);
        token=new EditText(this);token.setHint("Dashboard access token");token.setSingleLine(true);token.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);root.addView(token);
        root.addView(button("Save & refresh",()->save()));root.addView(button("Refresh measurements",()->refresh()));root.addView(button("Enable push notifications",()->enablePush()));root.addView(button("Disconnect device",()->disconnect()));
        status=text("Configure your HTTPS dashboard.",14,0xff596a7b);root.addView(status);results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);root.addView(results);if(!settings.url().isEmpty())refresh();
    }
    private void save(){try{String base=MonitorApi.endpoint(url.getText().toString()),secret=token.getText().toString().trim();if(secret.isEmpty()&&base.equals(settings.url()))secret=settings.token();if(secret.length()<32)throw new IllegalArgumentException("Use a dashboard token of at least 32 characters");if(!settings.device().isEmpty()&&!base.equals(settings.url())){status.setText("Disconnect the existing device before changing servers.");return;}settings.save(base,secret);token.setText("");refresh();}catch(Exception e){status.setText("Invalid settings. HTTPS and a valid token are required.");}}
    private void refresh(){String base=settings.url(),secret=settings.token();if(base.isEmpty()||secret.isEmpty()){status.setText("Configure the dashboard first.");return;}status.setText("Loading…");executor.execute(()->{try{JSONObject d=MonitorApi.call(base,secret,"/api/report?minutes=60",null);runOnUiThread(()->render(d));}catch(Exception e){runOnUiThread(()->status.setText("Unable to retrieve report. Check endpoint, TLS and credentials."));}});}
    private void render(JSONObject d){try{results.removeAllViews();status.setText("Updated: "+d.getString("as_of"));JSONObject o=d.getJSONObject("orders");results.addView(text("Follow-up: "+o.getInt("followup")+"  |  Verified: "+o.getInt("verified"),18,0xff142b40));JSONArray a=d.getJSONArray("series");for(int i=0;i<a.length();i++){JSONObject s=a.getJSONObject(i);LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(10),dp(8),dp(10),dp(8));card.setBackgroundColor(Color.WHITE);card.addView(text(s.getString("version").toUpperCase()+" / "+s.getString("service"),17,0xff142b40));card.addView(text(s.getDouble("coverage")+"% coverage · "+s.getInt("good")+" good / "+s.getInt("bad")+" bad / "+s.getInt("missing")+" missing",13,0xff596a7b));JSONArray samples=s.getJSONArray("samples");for(int r=0;r<samples.length();r+=30){LinearLayout line=new LinearLayout(this);for(int j=r;j<Math.min(r+30,samples.length());j++){JSONObject sample=samples.getJSONObject(j);String g=sample.getString("grade");View v=new View(this);v.setBackgroundColor(g.equals("BAD")?0xffbd4357:g.equals("SLOW")?0xffd39633:g.equals("GOOD")||g.equals("HTTP_OK")?0xff218567:0xffb7c1cc);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(12),1);lp.setMargins(dp(1),dp(1),dp(1),dp(1));line.addView(v,lp);v.setContentDescription(g+" "+sample.optString("reason"));v.setOnClickListener(w->status.setText(g+" · "+sample.optString("reason")+" · HTTP "+sample.optString("http","—")+" · "+sample.optString("elapsed_ms","—")+" ms"));}card.addView(line);}LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(6),0,dp(6));results.addView(card,lp);}}catch(JSONException e){status.setText("Unexpected report format.");}}
    private void enablePush(){if(settings.url().isEmpty()||settings.token().isEmpty()){status.setText("Configure the dashboard first.");return;}if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},1);
        if(FirebaseApp.getApps(this).isEmpty()){status.setText("FCM not configured in this build. Add your own Firebase configuration.");return;}FirebaseMessaging.getInstance().getToken().addOnSuccessListener(t->executor.execute(()->{try{String id=MonitorApi.call(settings.url(),settings.token(),"/api/devices",new JSONObject().put("token",t)).getString("id");settings.device(id);runOnUiThread(()->status.setText("Push registration successful."));}catch(Exception e){runOnUiThread(()->status.setText("Push registration failed."));}})).addOnFailureListener(e->status.setText("FCM token unavailable."));}
    private void disconnect(){executor.execute(()->{try{if(!settings.device().isEmpty())MonitorApi.call(settings.url(),settings.token(),"/api/devices/revoke",new JSONObject().put("id",settings.device()));settings.clear();runOnUiThread(()->{url.setText("");token.setText("");results.removeAllViews();status.setText("Disconnected.");});}catch(Exception e){runOnUiThread(()->status.setText("Could not revoke device; retry while connected."));}});}
    @Override protected void onDestroy(){executor.shutdownNow();super.onDestroy();}
}
