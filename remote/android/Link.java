package in.divith.auraremote;

import java.io.*;
import java.net.URL;
import java.util.UUID;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

final class Link {
  static String id() {
    return UUID.randomUUID().toString().replace("-", "");
  }

  static JSONObject call(String host, String token, String action, String value, String id)
      throws Exception {
    if (host.isEmpty() || !host.equals(Commands.host(host))) throw new IOException();
    boolean pair = "pair".equals(action);
    JSONObject body = new JSONObject().put("action", action);
    if (pair) body.put("code", value);
    else body.put("id", id);
    if ("idea".equals(action) || "remind".equals(action)) body.put("note", value);
    HttpsURLConnection c =
        (HttpsURLConnection) new URL("https://" + host + ":8443/v1").openConnection();
    try {
      c.setUseCaches(false);
      c.setInstanceFollowRedirects(false);
      c.setConnectTimeout(10000);
      c.setReadTimeout(12000);
      c.setRequestMethod("POST");
      c.setDoOutput(true);
      c.setRequestProperty("Content-Type", "application/json");
      if (!pair) c.setRequestProperty("Authorization", "Bearer " + token);
      byte[] bytes = body.toString().getBytes("UTF-8");
      c.setFixedLengthStreamingMode(bytes.length);
      try (OutputStream out = c.getOutputStream()) {
        out.write(bytes);
      }
      int status = c.getResponseCode();
      ByteArrayOutputStream response = new ByteArrayOutputStream();
      try (InputStream in = status == 200 ? c.getInputStream() : c.getErrorStream()) {
        if (in == null) throw new IOException();
        byte[] chunk = new byte[512];
        int n;
        while ((n = in.read(chunk)) != -1) {
          response.write(chunk, 0, n);
          if (response.size() > 8192) throw new IOException();
        }
      }
      return new JSONObject(response.toString("UTF-8")).put("http", status);
    } finally {
      c.disconnect();
    }
  }
}
