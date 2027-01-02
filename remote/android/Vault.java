package in.divith.auraremote;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class Vault {
  static final String ALIAS = "aura-session";

  static synchronized SecretKey key() throws Exception {
    KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
    ks.load(null);
    if (ks.containsAlias(ALIAS)) return (SecretKey) ks.getKey(ALIAS, null);
    KeyGenerator generator = KeyGenerator.getInstance("AES", "AndroidKeyStore");
    generator.init(
        new KeyGenParameterSpec.Builder(
                ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes("GCM")
            .setEncryptionPaddings("NoPadding")
            .setKeySize(256)
            .build());
    return generator.generateKey();
  }

  static String crypt(String host, String value, boolean seal) throws Exception {
    Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
    if (seal) {
      c.init(Cipher.ENCRYPT_MODE, key());
      c.updateAAD(host.getBytes(StandardCharsets.UTF_8));
      return Base64.encodeToString(c.getIV(), 2)
          + "."
          + Base64.encodeToString(c.doFinal(value.getBytes(StandardCharsets.UTF_8)), 2);
    }
    int dot = value.indexOf('.');
    c.init(
        Cipher.DECRYPT_MODE,
        key(),
        new GCMParameterSpec(128, Base64.decode(value.substring(0, dot), 2)));
    c.updateAAD(host.getBytes(StandardCharsets.UTF_8));
    return new String(
        c.doFinal(Base64.decode(value.substring(dot + 1), 2)), StandardCharsets.UTF_8);
  }
}
