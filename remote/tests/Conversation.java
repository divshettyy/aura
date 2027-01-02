package in.divith.auraremote;

public class Conversation {
  static int n;

  static void check(String speech, String past, long age, String expected) {
    String[] r = Talk.parse(speech, past, age, 100000);
    String result = r == null ? "" : r[0] + ":" + r[1];
    if (!result.equals(expected)) throw new AssertionError(speech + " -> " + result);
    n++;
  }

  public static void main(String[] args) {
    check("Hey Aura, remind me in five minutes to call Mum", "", 0, "remind:100300|call Mum");
    check("Remind me in 2 hours to Review PR", "", 0, "remind:107200|Review PR");
    check("Remind me in a day to review", "", 0, "remind:186400|review");
    check("remind me in 0 minutes to wait", "", 0, "");
    check("remind me in 31 days to review", "", 0, "");
    check("Remind me in 10 minutes", "", 0, "");
    check("Ask Muse plan my week", "", 0, "muse:plan my week");
    check("tell Muse to review my calendar", "", 0, "muse:to review my calendar");
    check("ask muse", "", 0, "");
    check("do not ask muse about my week", "", 0, "");
    check("save idea ask muse tomorrow", "", 0, "idea:ask muse tomorrow");
    check("Again!", "louder", 89000, "louder:");
    check("Again", "louder", 90000, "");
    check("again", "lock", 1, "");
    check("a bit more", "quieter", 2, "quieter:");
    check("the other way", "louder", 15, "quieter:");
    check("what about now?", "status", 15, "status:");
    check("another one", "next", 20, "next:");
    check("again", "muse", 5, "");
    check("again", "remind", 5, "");
    check("again and lock", "louder", 15, "");
    System.out.println(n + " conversational checks passed");
  }
}
