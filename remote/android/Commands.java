package in.divith.auraremote;

import java.util.Locale;

final class Commands {
  static String host(String input) {
    String h =
        input
            .trim()
            .toLowerCase(Locale.US)
            .replaceFirst("^https://", "")
            .replaceFirst("(:8443)?/?$", "");
    return h.length() < 254
            && h.matches("[a-z0-9][a-z0-9-]{0,62}[.][a-z0-9][a-z0-9-]{0,62}[.]ts[.]net")
        ? h
        : "";
  }

  static String[] parse(String input) {
    String raw = input.trim().replaceFirst("(?i)^(hey )?aura[, ]+", "").trim();
    String s = raw.toLowerCase(Locale.US).replaceFirst("[.!?]+$", "").trim();
    String action;
    switch (s) {
      case "volume up":
      case "turn up the volume":
      case "louder":
        action = "louder";
        break;
      case "volume down":
      case "turn down the volume":
      case "quieter":
        action = "quieter";
        break;
      case "toggle mute":
      case "mute":
      case "unmute":
        action = "mute";
        break;
      case "toggle playback":
      case "play pause":
      case "play":
      case "pause":
        action = "play";
        break;
      case "next":
      case "next song":
      case "next track":
        action = "next";
        break;
      case "previous":
      case "previous song":
      case "previous track":
        action = "previous";
        break;
      case "open calculator":
      case "calculator":
        action = "calculator";
        break;
      case "open notepad":
      case "notepad":
        action = "notepad";
        break;
      case "battery":
      case "battery status":
      case "laptop status":
      case "check battery":
      case "status":
        action = "status";
        break;
      case "lock laptop":
      case "lock my laptop":
      case "lock the laptop":
        action = "lock";
        break;
      default:
        for (String prefix :
            new String[] {"save idea ", "save an idea ", "take a note ", "remember "})
          if (s.startsWith(prefix))
            return new String[] {"idea", raw.substring(prefix.length()).trim()};
        return null;
    }
    return new String[] {action, ""};
  }
}
