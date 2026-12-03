package io.github.logisticsmonitor;

import java.net.URI;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.nio.charset.StandardCharsets;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import org.json.JSONObject;

final class MonitorApi {
    static String endpoint(String value) throws Exception {
        URI u = new URI(value.trim());
        if (!"https".equalsIgnoreCase(u.getScheme()) || u.getHost()==null || u.getRawUserInfo()!=null || u.getRawQuery()!=null || u.getRawFragment()!=null || !(u.getPath().isEmpty() || "/".equals(u.getPath()))) throw new IllegalArgumentException("HTTPS origin required");
        return u.getScheme()+"://"+u.getRawAuthority();
    }
    static JSONObject call(String base,String token,String path,JSONObject body) throws Exception {
        if (!path.equals("/api/report?minutes=60") && !path.equals("/api/devices") && !path.equals("/api/devices/revoke")) throw new IllegalArgumentException("unknown route");
        HttpsURLConnection c=(HttpsURLConnection)new URL(endpoint(base)+path).openConnection();
        try {
            c.setInstanceFollowRedirects(false);c.setConnectTimeout(8000);c.setReadTimeout(10000);c.setRequestProperty("Accept","application/json");c.setRequestProperty("Authorization","Bearer "+token);
            if(body!=null){c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");try(java.io.OutputStream out=c.getOutputStream()){out.write(body.toString().getBytes(StandardCharsets.UTF_8));}}
            int status=c.getResponseCode();if(status<200||status>=300)throw new IllegalStateException("HTTP "+status);
            try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>4000000)throw new IllegalStateException("Response too large");out.write(b,0,n);}return new JSONObject(out.toString("UTF-8"));}
        }finally{c.disconnect();}
    }
}
