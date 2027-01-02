package in.divith.auraremote;

import java.util.Locale;
import java.util.regex.*;

final class Talk {
  private static final Pattern DELAY =
      Pattern.compile(
          "(?i)^remind me in (a|an|one|two|three|four|five|ten|fifteen|twenty|thirty|[0-9]{1,5})"
              + " (minutes?|hours?|days?) to (.+)$");

  static String[] parse(String raw, String previous, long age, long now) {
    String original = raw.trim().replaceFirst("(?i)^(hey )?aura[, ]+", "").trim();
    String s = original.toLowerCase(Locale.US).replaceFirst("[.!?]+$", "").trim();
    if (s.startsWith("ask muse ") || s.startsWith("tell muse "))
      return new String[] {"muse", original.substring(s.startsWith("ask") ? 9 : 10).trim()};
    Matcher m = DELAY.matcher(original);
    if (m.matches()) {
      String text = m.group(3).trim(), unit = m.group(2).toLowerCase(Locale.US);
      String num = m.group(1).toLowerCase(Locale.US);
      int n;
      switch (num) {
        case "a":
        case "an":
        case "one":
          n = 1;
          break;
        case "two":
          n = 2;
          break;
        case "three":
          n = 3;
          break;
        case "four":
          n = 4;
          break;
        case "five":
          n = 5;
          break;
        case "ten":
          n = 10;
          break;
        case "fifteen":
          n = 15;
          break;
        case "twenty":
          n = 20;
          break;
        case "thirty":
          n = 30;
          break;
        default:
          n = Integer.parseInt(num);
      }
      long delay = n * (unit.startsWith("day") ? 86400L : unit.startsWith("hour") ? 3600L : 60L);
      if (delay < 60 || delay > 2592000 || text.isEmpty() || text.length() > 160) return null;
      return new String[] {"remind", (now + delay) + "|" + text};
    }
    if (age >= 0 && age < 90000) {
      if ("louder".equals(previous) || "quieter".equals(previous)) {
        if (s.matches("again|more|a bit more|one more time")) return new String[] {previous, ""};
        if (s.matches("the other way|opposite"))
          return new String[] {"louder".equals(previous) ? "quieter" : "louder", ""};
      }
      if (("next".equals(previous) || "previous".equals(previous))
          && s.matches("again|another one")) return new String[] {previous, ""};
      if ("status".equals(previous) && s.matches("check again|what about now|again"))
        return new String[] {"status", ""};
    }
    return Commands.parse(raw);
  }
}
