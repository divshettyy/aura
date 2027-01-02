package in.divith.auraremote;

import android.app.*;
import android.content.*;
import android.net.Uri;

public class Due extends BroadcastReceiver {
  static PendingIntent intent(Context c, String id) {
    return PendingIntent.getBroadcast(
        c,
        0,
        new Intent(c, Due.class).setData(Uri.parse("aura://due/" + id)),
        PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
  }

  static void schedule(Context c, String id, long at) {
    Sync.store(c).edit().putLong("due:" + id, at).apply();
    c.getSystemService(AlarmManager.class)
        .setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, intent(c, id));
  }

  static void cancel(Context c, String id) {
    Sync.store(c).edit().remove("due:" + id).apply();
    c.getSystemService(AlarmManager.class).cancel(intent(c, id));
  }

  public void onReceive(Context c, Intent i) {
    SharedPreferences p = Sync.store(c);
    if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) {
      for (String k : p.getAll().keySet())
        if (k.startsWith("due:")) schedule(c, k.substring(4), p.getLong(k, 0));
      return;
    }
    if (i.getData() == null) return;
    String id = i.getData().getLastPathSegment();
    if (!p.contains("due:" + id)) return;
    for (String k : p.getAll().keySet())
      if (k.startsWith("task:") && k.endsWith(":" + id)) {
        try {
          Sync.alert(c, id, "Aura reminder", Vault.crypt(k, p.getString(k, ""), false));
        } catch (Exception ignored) {
        }
      }
    p.edit().remove("due:" + id).apply();
  }
}
