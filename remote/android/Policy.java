package in.divith.auraremote;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class Policy {
  static boolean eligible(String entry, String host) {
    if (host.isEmpty() || !host.equals(Commands.host(host))) return false;
    String prefix = "q:" + host + ":";
    return entry.startsWith(prefix) && entry.substring(prefix.length()).matches("[a-f0-9]{32}");
  }

  static int battery(String message) {
    Matcher m = Pattern.compile("^Battery ([0-9]{1,3})%").matcher(message);
    if (!m.find()) return -1;
    int n = Integer.parseInt(m.group(1));
    return n > 100 ? -1 : (n <= 20 && message.contains("On battery") ? 1 : 0);
  }
}
