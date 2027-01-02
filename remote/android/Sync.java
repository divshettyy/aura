package in.divith.auraremote;

import android.app.*;
import android.app.job.*;
import android.content.*;
import java.io.IOException;
import java.util.*;
import org.json.*;

public class Sync extends JobService {
  static SharedPreferences store(Context c) {
    return c.getSharedPreferences("session", 0);
  }

  static final String CHANNEL = "aura-alerts";

  static void init(Context c) {
    NotificationManager nm = c.getSystemService(NotificationManager.class);
    nm.createNotificationChannel(
        new NotificationChannel(
            CHANNEL, "Laptop and reminders", NotificationManager.IMPORTANCE_DEFAULT));
  }

  static boolean alert(Context c, String id, String title, String msg) {
    init(c);
    NotificationManager nm = c.getSystemService(NotificationManager.class);
    if (!nm.areNotificationsEnabled() || nm.getNotificationChannel(CHANNEL).getImportance() == 0)
      return false;
    PendingIntent p =
        PendingIntent.getActivity(c, 0, new Intent(c, Main.class), PendingIntent.FLAG_IMMUTABLE);
    Notification n =
        new Notification.Builder(c, CHANNEL)
            .setContentTitle(title)
            .setContentText(msg)
            .setStyle(new Notification.BigTextStyle().bigText(msg))
            .setContentIntent(p)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setAutoCancel(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .build();
    try {
      nm.notify(id, 1, n);
      return true;
    } catch (SecurityException e) {
      return false;
    }
  }

  static void schedule(Context c) {
    JobScheduler js = c.getSystemService(JobScheduler.class);
    JobInfo.Builder b =
        new JobInfo.Builder(72, new ComponentName(c, Sync.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setPersisted(true)
            .setPeriodic(900000);
    js.schedule(b.build());
  }

  static int count(SharedPreferences p, String host) {
    int n = 0;
    for (String k : p.getAll().keySet()) if (k.startsWith("q:" + host + ":")) n++;
    return n;
  }

  static String queue(Context c, String host, String text) throws Exception {
    SharedPreferences p = store(c);
    if (text.trim().isEmpty() || text.length() > 1000 || text.matches("(?s).*\\p{Cc}.*"))
      throw new IllegalArgumentException();
    if (count(p, host) >= 100) throw new IOException("Queue full");
    String id = Link.id();
    if (!p.edit()
        .putString("q:" + host + ":" + id, Vault.crypt("idea:" + host + ":" + id, text, true))
        .commit()) throw new IOException();
    return id;
  }

  private static boolean same(SharedPreferences p, String key) {
    return key.equals(p.getString("key", ""));
  }

  static synchronized String refresh(Context c) {
    SharedPreferences p = store(c);
    String host = p.getString("host", ""), key = p.getString("key", "");
    if (key.isEmpty()) return "Pair to synchronize.";
    int sent = 0;
    try {
      String token = Vault.crypt(host, key, false);
      for (String k : p.getAll().keySet()) {
        if (!Policy.eligible(k, host) || sent >= 8) continue;
        if (!same(p, key) || Thread.currentThread().isInterrupted()) return "Sync stopped.";
        String id = k.substring(k.lastIndexOf(':') + 1);
        String note = Vault.crypt("idea:" + host + ":" + id, p.getString(k, ""), false);
        JSONObject out = Link.call(host, token, "idea", note, id);
        if (out.getInt("http") != 200) {
          if (out.getInt("http") == 400) continue;
          return out.getString("message") + " Idea queued.";
        }
        p.edit().remove(k).commit();
        sent++;
      }
      if (sent > 0) alert(c, "sync", "Ideas saved on laptop", "Synced " + sent + " idea(s).");
      if (!same(p, key) || Thread.currentThread().isInterrupted()) return "Sync stopped.";
      JSONObject result = Link.call(host, token, "updates", "", Link.id());
      String status = result.getString("message");
      if (result.getInt("http") != 200 || !same(p, key)) return status;
      int battery = Policy.battery(status);
      if (battery >= 0) {
        boolean low = battery == 1;
        if (!low
            || (!p.getBoolean("low:" + host, false)
                && alert(c, "battery", "Laptop battery low", status)))
          p.edit().putBoolean("low:" + host, low).apply();
      }
      JSONArray done = result.getJSONArray("done");
      for (int i = 0; i < done.length(); i++) {
        String id = done.getString(i);
        String k = "task:" + host + ":" + id;
        if (p.contains(k)) {
          String title = Vault.crypt(k, p.getString(k, ""), false);
          Due.cancel(c, id);
          if (alert(c, id, "Completed on laptop", title)) p.edit().remove(k).apply();
        }
      }
      int pending = count(p, host);
      return (pending > 0 ? pending + " pending. " : "")
          + (sent > 0 ? "Saved " + sent + " idea(s). " : "")
          + status;
    } catch (Exception e) {
      return "No connection. " + count(p, host) + " idea(s) waiting.";
    }
  }

  private volatile Thread worker;

  public boolean onStartJob(JobParameters params) {
    worker =
        new Thread(
            () -> {
              refresh(this);
              if (!Thread.currentThread().isInterrupted()) jobFinished(params, false);
            });
    worker.start();
    return true;
  }

  public boolean onStopJob(JobParameters params) {
    if (worker != null) worker.interrupt();
    return false;
  }
}
