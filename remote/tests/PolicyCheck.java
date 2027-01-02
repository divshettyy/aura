package in.divith.auraremote;

public class PolicyCheck {
  public static void main(String[] args) {
    String id = "0123456789abcdef0123456789abcdef";
    String h = "laptop.private.ts.net";
    assert Policy.eligible("q:" + h + ":" + id, h);
    assert !Policy.eligible("q::" + id, h);
    assert !Policy.eligible("q::" + id, "");
    assert !Policy.eligible("q:home.private.ts.net:" + id, h);
    assert !Policy.eligible("q:" + h + ":" + id, "mobile.private.ts.net");
    assert !Policy.eligible("q:" + h + ":" + id + "x", h);
    assert !Policy.eligible("task:" + h + ":" + id, h);
    assert Policy.battery("Battery 20% · On battery") == 1;
    assert Policy.battery("Battery 0% · On battery") == 1;
    assert Policy.battery("Battery 21% · On battery") == 0;
    assert Policy.battery("Battery 10% · Plugged in") == 0;
    assert Policy.battery("Battery unavailable") == -1;
    assert Policy.battery("Battery 255% · On battery") == -1;
    System.out.println("13 sync and battery checks passed");
  }
}
