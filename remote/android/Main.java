package in.divith.auraremote;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.hardware.biometrics.BiometricPrompt;
import android.net.Uri;
import android.os.*;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.util.*;
import org.json.JSONObject;

public class Main extends Activity {
  static final int BG = 0xff0c1521,
      PANEL = 0xff19293a,
      TEXT = 0xfff1f6fd,
      SUB = 0xffadc1d6,
      MINT = 0xff7aebcb;
  SharedPreferences prefs;
  String host = "", token = "";
  LinearLayout root;
  TextView feedback;
  EditText address, code, manual;
  boolean busy = false, ready = false;
  TextToSpeech tts;
  String last = "";
  boolean captureOnly = false;
  long lastAt = 0;
  Button syncButton;
  CancellationSignal gate;
  Handler timer = new Handler(Looper.getMainLooper());
  Runnable poll =
      new Runnable() {
        public void run() {
          if (!busy && !token.isEmpty()) refresh(false);
          timer.postDelayed(this, 60000);
        }
      };

  int dp(int x) {
    return Math.round(getResources().getDisplayMetrics().density * x);
  }

  GradientDrawable shape(int col, int radius) {
    GradientDrawable d = new GradientDrawable();
    d.setColor(col);
    d.setCornerRadius(dp(radius));
    return d;
  }

  TextView label(String s, int size, int color, int gap) {
    TextView v = new TextView(this);
    v.setText(s);
    v.setTextSize(size);
    v.setTextColor(color);
    v.setPadding(0, dp(gap), 0, dp(5));
    v.setLineSpacing(dp(2), 1);
    root.addView(v);
    return v;
  }

  EditText field(String hint, int type) {
    EditText v = new EditText(this);
    v.setHint(hint);
    v.setTextColor(TEXT);
    v.setHintTextColor(SUB);
    v.setTextSize(16);
    v.setSingleLine(true);
    v.setInputType(type);
    v.setBackground(shape(PANEL, 14));
    v.setPadding(dp(15), dp(15), dp(15), dp(15));
    v.setSaveEnabled(false);
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
    p.topMargin = dp(8);
    root.addView(v, p);
    return v;
  }

  LinearLayout row() {
    LinearLayout r = new LinearLayout(this);
    root.addView(r);
    return r;
  }

  Button button(LinearLayout row, String s, boolean accent, Runnable fn) {
    Button b = new Button(this);
    b.setText(s);
    b.setTextSize(15);
    b.setAllCaps(false);
    b.setMinWidth(0);
    b.setMinimumWidth(0);
    b.setTextColor(accent ? BG : TEXT);
    b.setBackground(shape(accent ? MINT : PANEL, 15));
    b.setPadding(dp(4), dp(10), dp(4), dp(10));
    b.setOnClickListener(
        v -> {
          if (!busy) fn.run();
        });
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
    p.setMargins(dp(3), dp(5), dp(3), 0);
    b.setMinHeight(dp(accent ? 60 : 52));
    row.addView(b, p);
    return b;
  }

  public void onCreate(Bundle saved) {
    super.onCreate(saved);
    getWindow().setStatusBarColor(BG);
    getWindow().setNavigationBarColor(BG);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    prefs = getSharedPreferences("session", MODE_PRIVATE);
    host = Commands.host(prefs.getString("host", ""));
    try {
      if (!host.isEmpty()) token = Vault.crypt(host, prefs.getString("key", ""), false);
    } catch (Exception ignored) {
      token = "";
    }
    Sync.init(this);
    tts =
        new TextToSpeech(
            this,
            status -> {
              if (status == TextToSpeech.SUCCESS && tts != null) {
                int r = tts.setLanguage(new Locale("en", "IN"));
                ready = r >= 0 || tts.setLanguage(Locale.US) >= 0;
              }
            });
    show();
    if (Build.VERSION.SDK_INT >= 33
        && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != 0
        && !prefs.getBoolean("asked", false)) {
      prefs.edit().putBoolean("asked", true).apply();
      requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, 55);
    }
  }

  protected void onResume() {
    super.onResume();
    timer.removeCallbacks(poll);
    timer.postDelayed(poll, 3000);
  }

  protected void onPause() {
    timer.removeCallbacks(poll);
    super.onPause();
  }

  protected void onDestroy() {
    if (gate != null) gate.cancel();
    if (tts != null) {
      tts.stop();
      tts.shutdown();
    }
    super.onDestroy();
  }

  void show() {
    ScrollView scroll = new ScrollView(this);
    scroll.setBackgroundColor(BG);
    root = new LinearLayout(this);
    root.setOrientation(LinearLayout.VERTICAL);
    root.setPadding(dp(20), dp(21), dp(20), dp(36));
    scroll.addView(root);
    setContentView(scroll);
    TextView brand = label("A U R A    /    R E M O T E    0 2", 13, MINT, 0);
    brand.setTypeface(Typeface.DEFAULT_BOLD);
    if (token.isEmpty()) {
      label("Pair your laptop", 30, TEXT, 18).setTypeface(Typeface.DEFAULT_BOLD);
      label(
          "Connect both devices to the same Tailscale account. Run Aura Tray.cmd on Windows."
              + " Right-click the tray icon for pairing details.",
          16,
          SUB,
          8);
      label("Laptop address", 14, TEXT, 16);
      address =
          field(
              "laptop.example.ts.net",
              InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
      address.setText(host);
      label("10-digit code", 14, TEXT, 12);
      code =
          field(
              "From the laptop window",
              InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
      feedback = label("The code expires in 5 minutes.", 14, SUB, 12);
      button(
          row(),
          "Pair laptop",
          true,
          () -> {
            String h = Commands.host(address.getText().toString()),
                pin = code.getText().toString().trim();
            if (h.isEmpty() || !pin.matches("[0-9]{10}")) {
              say("Check the .ts.net name and 10-digit code.");
              return;
            }
            host = h;
            send("pair", pin);
          });
      LinearLayout offline = row();
      button(
          offline,
          "Dictate idea",
          false,
          () -> {
            captureOnly = true;
            listen();
          });
      button(
          offline,
          "Type idea",
          false,
          () -> input("Save on phone", "Pair later to sync", this::localDraft));
      button(row(), "Ask Muse", false, this::museInput);
      label("Private connection", 17, TEXT, 24);
      label(
          "One phone per session. Closing the companion revokes access. Only enter the address"
              + " shown on your own laptop.",
          14,
          SUB,
          4);
    } else {
      label(host.split("[.]")[0], 29, TEXT, 8).setTypeface(Typeface.DEFAULT_BOLD);
      feedback = label("Paired  ·  Tap Status to check the connection.", 15, SUB, 3);
      feedback.setMinHeight(dp(58));
      button(
              row(),
              "Tap to speak",
              true,
              () -> {
                captureOnly = false;
                listen();
              })
          .setTextSize(20);
      label("Try “volume up”, then “a bit more”.", 14, SUB, 8);
      manual = field("Or type a voice command", InputType.TYPE_CLASS_TEXT);
      LinearLayout bar = row();
      button(bar, "Send", false, () -> parse(manual.getText().toString()));
      button(bar, "Phrases", false, this::help);
      label("ASSISTANT", 12, MINT, 16);
      LinearLayout shortcuts = row();
      button(shortcuts, "Ask Muse", false, this::museInput);
      button(
          shortcuts,
          "Remind me",
          false,
          () -> input("Remind me in…", "10 minutes to call home", t -> parse("remind me in " + t)));
      shortcuts = row();
      button(
          shortcuts,
          "Save idea",
          false,
          () -> input("New idea", "Type or dictate a note", this::idea));
      syncButton = button(shortcuts, "Sync", false, () -> refresh(true));
      count();
      if (Sync.count(prefs, "") > 0)
        button(row(), "Review phone drafts", false, this::reviewDrafts);
      LinearLayout options = row();
      button(options, "Outbox", false, this::outbox);
      button(options, "Settings", false, this::settings);
      label("SOUND & MEDIA", 12, MINT, 19);
      LinearLayout r = row();
      action(r, "Vol −", "quieter");
      action(r, "Mute ↔", "mute");
      action(r, "Vol +", "louder");
      r = row();
      action(r, "Previous", "previous");
      action(r, "Play / pause", "play");
      action(r, "Next", "next");
      label("WINDOWS", 12, MINT, 18);
      r = row();
      action(r, "Calculator", "calculator");
      action(r, "Notepad", "notepad");
      r = row();
      action(r, "Status", "status");
      button(r, "Lock laptop", false, () -> parse("lock laptop"));
      label("Mute and playback toggle the current state.", 13, SUB, 10);
      label("Use Settings for notifications, voice and pairing.", 13, SUB, 7);
    }
  }

  void action(LinearLayout row, String caption, String id) {
    button(row, caption, false, () -> send(id, ""));
  }

  void say(String s) {
    feedback.setText(s);
    feedback.setTextColor(MINT);
  }

  void forget() {
    getSystemService(android.app.job.JobScheduler.class).cancel(72);
    prefs.edit().remove("key").apply();
    last = "";
    token = "";
    show();
  }

  void confirm(String title, String body, Runnable yes) {
    new AlertDialog.Builder(this)
        .setTitle(title)
        .setMessage(body)
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Confirm", (d, w) -> yes.run())
        .show();
  }

  void help() {
    new AlertDialog.Builder(this)
        .setTitle("What you can say")
        .setMessage(
            "Battery status\n"
                + "Volume up or volume down\n"
                + "Toggle mute\n"
                + "Play or pause\n"
                + "Next track or previous track\n"
                + "Open calculator\n"
                + "Open notepad\n"
                + "Lock my laptop\n"
                + "Save idea followed by your idea\n\n"
                + "Ask Muse to plan my week\n"
                + "Remind me in 10 minutes to call home\n"
                + "After volume up try “again” or “the other way” within 90 seconds. After status"
                + " try “what about now”.\n\n"
                + "Android speech may process audio online. Mute and playback are toggles.")
        .setPositiveButton("Done", null)
        .show();
  }

  void listen() {
    if (tts != null) tts.stop();
    Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
    i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
    i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN");
    i.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
    i.putExtra(RecognizerIntent.EXTRA_PROMPT, "Say a laptop command");
    try {
      startActivityForResult(i, 7);
    } catch (Exception e) {
      say("Speech service unavailable. Type or use the buttons.");
    }
  }

  protected void onActivityResult(int request, int result, Intent data) {
    super.onActivityResult(request, result, data);
    if (request != 7 || result != RESULT_OK || data == null || busy) return;
    ArrayList<String> words = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
    if (words == null || words.isEmpty()) {
      say("No words received.");
      return;
    }
    if (captureOnly) {
      localDraft(words.get(0));
      return;
    }
    if (token.isEmpty()) return;
    manual.setText(words.get(0));
    parse(words.get(0));
  }

  void result(String message) {
    say(message);
    timer.postDelayed(
        () -> {
          if (!isDestroyed() && ready && prefs.getBoolean("voice", true) && hasWindowFocus())
            tts.speak(message, TextToSpeech.QUEUE_FLUSH, null, "aura");
        },
        300);
  }

  void count() {
    if (syncButton != null) syncButton.setText("Sync  ·  " + Sync.count(prefs, host));
  }

  void refresh(boolean user) {
    if (token.isEmpty()) return;
    String target = host;
    if (user) {
      busy = true;
      say("Syncing…");
    }
    new Thread(
            () -> {
              String message = Sync.refresh(getApplicationContext());
              runOnUiThread(
                  () -> {
                    if (user) busy = false;
                    if (isDestroyed() || !host.equals(target) || token.isEmpty()) return;
                    count();
                    if (user) result(message);
                  });
            })
        .start();
  }

  interface Answer {
    void take(String value);
  }

  void input(String title, String hint, Answer callback) {
    EditText t = new EditText(this);
    t.setHint(hint);
    t.setSingleLine(true);
    t.setSaveEnabled(false);
    t.setPadding(dp(22), dp(14), dp(22), dp(14));
    new AlertDialog.Builder(this)
        .setTitle(title)
        .setView(t)
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Review", (d, w) -> callback.take(t.getText().toString().trim()))
        .show();
  }

  void secure(String title, Runnable yes) {
    if (busy) return;
    busy = true;
    gate = new CancellationSignal();
    BiometricPrompt.Builder b =
        new BiometricPrompt.Builder(this)
            .setTitle(title)
            .setNegativeButton(
                "Cancel",
                getMainExecutor(),
                (d, w) -> {
                  busy = false;
                  say("Cancelled.");
                });
    try {
      if (Build.VERSION.SDK_INT >= 30)
        b.setAllowedAuthenticators(
            android.hardware.biometrics.BiometricManager.Authenticators.BIOMETRIC_STRONG);
      b.build()
          .authenticate(
              gate,
              getMainExecutor(),
              new BiometricPrompt.AuthenticationCallback() {
                public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                  busy = false;
                  if (!isDestroyed() && !isFinishing()) yes.run();
                }

                public void onAuthenticationError(int code, CharSequence message) {
                  busy = false;
                  say(message.toString());
                }
              });
    } catch (RuntimeException e) {
      busy = false;
      say("Enroll a supported biometric in Android settings first.");
    }
  }

  void settings() {
    String[] items = {
      prefs.getBoolean("voice", true) ? "Turn spoken replies off" : "Turn spoken replies on",
      "Muse Mail address",
      "Notification permissions",
      "Forget pairing"
    };
    new AlertDialog.Builder(this)
        .setTitle("Settings")
        .setItems(
            items,
            (d, n) -> {
              if (n == 0) {
                boolean on = !prefs.getBoolean("voice", true);
                prefs.edit().putBoolean("voice", on).apply();
                if (!on && tts != null) tts.stop();
                result(
                    on
                        ? (ready ? "Voice on." : "Check Android text to speech settings.")
                        : "Voice off.");
              }
              if (n == 1) addressForMuse(() -> say("Muse address saved."));
              if (n == 2)
                startActivity(
                    new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
              if (n == 3)
                confirm(
                    "Forget pairing?",
                    "Queued ideas stay encrypted for this laptop. Revoke the session in the Windows"
                        + " tray.",
                    this::forget);
            })
        .show();
  }

  void addressForMuse(Runnable after) {
    input(
        "Your personal Muse Mail address",
        "From Muse settings",
        a -> {
          if (a.length() > 72 || !a.matches("[A-Za-z0-9_+-]+([.][A-Za-z0-9_+-]+)*@muse[.]ai")) {
            say("Enter your own @muse.ai address.");
            return;
          }
          confirm(
              "Use this address?",
              a,
              () ->
                  secure(
                      "Save Muse destination",
                      () -> {
                        prefs.edit().putString("muse", a).apply();
                        after.run();
                      }));
        });
  }

  void museInput() {
    input("Ask Muse", "What would you like Muse to do?", this::muse);
  }

  void muse(String text) {
    if (text.isEmpty() || text.length() > 1000) {
      say("Use 1–1000 characters.");
      return;
    }
    String to = prefs.getString("muse", "");
    if (to.isEmpty()) {
      addressForMuse(() -> muse(text));
      return;
    }
    confirm(
        "Review Muse request",
        to + "\n\n" + text + "\n\nChoose your verified sender in the email app and tap Send.",
        () ->
            secure(
                "Prepare Muse email",
                () -> {
                  String uri =
                      "mailto:"
                          + Uri.encode(to, "@")
                          + "?subject=Aura%20request&body="
                          + Uri.encode(text);
                  Intent mail = new Intent(Intent.ACTION_SENDTO, Uri.parse(uri));
                  try {
                    startActivity(mail);
                    say("Draft handed to your mail app. Check Muse for the reply.");
                  } catch (ActivityNotFoundException ex) {
                    say("Install an email app first.");
                  }
                }));
  }

  void localDraft(String text) {
    confirm(
        "Keep on this phone?",
        text + "\n\nReview the draft after pairing to send it.",
        () -> {
          try {
            Sync.queue(this, "", text);
            result("Draft saved on this phone.");
          } catch (Exception e) {
            say("Not saved. Use a short single line and check storage.");
          }
        });
  }

  void reviewDrafts() {
    secure(
        "Review local drafts",
        () -> {
          ArrayList<String> keys = new ArrayList<>(), notes = new ArrayList<>();
          for (String k : prefs.getAll().keySet())
            if (k.startsWith("q::")) {
              try {
                String text = Vault.crypt("idea:" + k.substring(2), prefs.getString(k, ""), false);
                notes.add(text);
                keys.add(k);
              } catch (Exception e) {
                say("Unable to open a stored draft.");
              }
            }
          new AlertDialog.Builder(this)
              .setTitle("Phone only · select a draft")
              .setItems(
                  notes.toArray(new String[0]),
                  (d, i) ->
                      new AlertDialog.Builder(this)
                          .setTitle("Queue for " + host + "?")
                          .setMessage(notes.get(i))
                          .setPositiveButton(
                              "Queue",
                              (dialog, w) -> {
                                try {
                                  Sync.queue(this, host, notes.get(i));
                                  prefs.edit().remove(keys.get(i)).apply();
                                  show();
                                  refresh(false);
                                } catch (Exception e) {
                                  say("Not queued. Phone draft kept.");
                                }
                              })
                          .setNegativeButton("Keep", null)
                          .setNeutralButton(
                              "Delete",
                              (dialog, w) ->
                                  confirm(
                                      "Delete draft?",
                                      notes.get(i),
                                      () -> {
                                        prefs.edit().remove(keys.get(i)).apply();
                                        show();
                                      }))
                          .show())
              .setNegativeButton("Close", null)
              .show();
        });
  }

  void idea(String text) {
    if (text.isEmpty() || text.length() > 1000) {
      say("Use 1–1000 characters.");
      return;
    }
    confirm(
        "Save idea to " + host + "?",
        text + "\n\nIf offline, sync automatically when available.",
        () -> {
          try {
            Sync.queue(this, host, text);
            manual.setText("");
            count();
            result("Idea queued.");
            refresh(false);
          } catch (Exception e) {
            say("Could not queue. Check storage or the 100-note limit.");
          }
        });
  }

  void outbox() {
    if (Sync.count(prefs, host) == 0) {
      say("No ideas waiting for this laptop.");
      return;
    }
    secure(
        "View pending ideas",
        () -> {
          ArrayList<String> keys = new ArrayList<>(), notes = new ArrayList<>();
          for (String k : prefs.getAll().keySet())
            if (k.startsWith("q:" + host + ":")) {
              try {
                String text = Vault.crypt("idea:" + k.substring(2), prefs.getString(k, ""), false);
                notes.add(text);
                keys.add(k);
              } catch (Exception e) {
                say("Unable to open a stored idea.");
              }
            }
          new AlertDialog.Builder(this)
              .setTitle("Pending ideas · tap to remove")
              .setItems(
                  notes.toArray(new String[0]),
                  (d, i) ->
                      confirm(
                          "Remove pending copy?",
                          "An ongoing sync may have already saved it on Windows.",
                          () -> {
                            prefs.edit().remove(keys.get(i)).apply();
                            count();
                          }))
              .setNegativeButton("Close", null)
              .show();
        });
  }

  void parse(String raw) {
    if (busy) return;
    String[] cmd =
        Talk.parse(
            raw, last, SystemClock.elapsedRealtime() - lastAt, System.currentTimeMillis() / 1000L);
    last = "";
    if (cmd == null) {
      say("No match. Tap Phrases for examples.");
      return;
    }
    switch (cmd[0]) {
      case "lock":
        secure("Lock Windows now", () -> send("lock", ""));
        break;
      case "idea":
        idea(cmd[1]);
        break;
      case "muse":
        muse(cmd[1]);
        break;
      case "remind":
        String[] pieces = cmd[1].split("[|]", 2);
        String when =
            java.text.DateFormat.getDateTimeInstance()
                .format(new Date(Long.parseLong(pieces[0]) * 1000));
        confirm(
            "Reminder · " + when,
            pieces[1] + "\n\nSave to laptop and schedule a phone alert?",
            () -> send("remind", cmd[1]));
        break;
      default:
        send(cmd[0], "");
    }
  }

  void send(String action, String value) {
    if (busy) return;
    busy = true;
    say("Contacting laptop…");
    final String target = host, session = token, id = Link.id();
    new Thread(
            () -> {
              try {
                JSONObject obj = Link.call(target, session, action, value, id);
                int status = obj.getInt("http");
                String message = obj.getString("message");
                boolean pair = action.equals("pair");
                String key = pair && status == 200 ? obj.getString("token") : "";
                if (pair && status == 200 && !key.matches("[a-zA-Z0-9_-]{43}"))
                  throw new java.io.IOException();
                if (!key.isEmpty()) {
                  String sealed = Vault.crypt(target, key, true);
                  if (!prefs.edit().putString("host", target).putString("key", sealed).commit())
                    throw new java.io.IOException();
                  Sync.schedule(this);
                }
                if (status == 200 && action.equals("remind")) {
                  String[] parts = value.split("[|]", 2);
                  String k = "task:" + target + ":" + id;
                  prefs.edit().putString(k, Vault.crypt(k, parts[1], true)).commit();
                  Due.schedule(this, id, Long.parseLong(parts[0]) * 1000L);
                }
                runOnUiThread(
                    () -> {
                      if (isDestroyed()) return;
                      busy = false;
                      if (!key.isEmpty()) {
                        token = key;
                        show();
                        refresh(false);
                      } else if (status == 401) {
                        forget();
                      }
                      if (status == 200) {
                        last = action;
                        lastAt = SystemClock.elapsedRealtime();
                        if (action.equals("louder")) result("Volume up requested.");
                        else if (action.equals("quieter")) result("Volume down requested.");
                        else result(message);
                      } else say(message);
                    });
              } catch (Exception e) {
                runOnUiThread(
                    () -> {
                      busy = false;
                      say("No confirmed reply. Check the laptop before retrying.");
                    });
              }
            })
        .start();
  }
}
