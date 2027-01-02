package in.divith.auraremote;

public class Check {
  public static void main(String[] args) {
    String[][] samples = {
      {"Hey Aura, volume up!", "louder"},
      {"Volume down", "quieter"},
      {"toggle mute", "mute"},
      {"play", "play"},
      {"next song", "next"},
      {"previous track", "previous"},
      {"battery status", "status"},
      {"open calculator", "calculator"},
      {"open notepad", "notepad"},
      {"lock my laptop.", "lock"},
      {"Save idea Open Calculator", "idea"}
    };
    for (String[] sample : samples)
      assert Commands.parse(sample[0])[0].equals(sample[1]) : sample[0];
    assert Commands.parse("Save idea Open Calculator")[1].equals("Open Calculator");
    for (String s :
        new String[] {
          "don't lock my laptop", "open notepad and lock", "", "save idea", "restart computer"
        }) assert Commands.parse(s) == null : s;
    for (String s :
        new String[] {
          "http://a.b.ts.net",
          "a.b.ts.net.example.com",
          "a.b.ts.net/foo",
          "evil@a.b.ts.net",
          "localhost"
        }) assert Commands.host(s).isEmpty() : s;
    assert Commands.host("https://Laptop.home.ts.net:8443/").equals("laptop.home.ts.net");
    System.out.println("23 Java checks passed");
  }
}
