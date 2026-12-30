package lab.gela.liv;

import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.interfaces.ECPrivateKey;
import java.security.interfaces.ECPublicKey;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECPoint;
import java.security.spec.ECPublicKeySpec;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.Arrays;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.KeyAgreement;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Abrir los avisos que llegan cifrados para este aparato (RFC 8188 y 8291): Google los reparte sin poder leerlos. Sin nada de Android,
 *  para poder probarlo con lo que cifra el servidor (nucleo/webpush.py). */
final class Cifra {
    private Cifra() {}

    static String b64(byte[] crudo) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(crudo);
    }

    static byte[] de64(String texto) {
        return Base64.getUrlDecoder().decode(texto);
    }

    static KeyPair llaves() throws GeneralSecurityException {
        KeyPairGenerator g = KeyPairGenerator.getInstance("EC");
        g.initialize(new ECGenParameterSpec("secp256r1"));
        return g.generateKeyPair();
    }

    /** El punto entero, como lo piden las normas: 04, X, Y. */
    static byte[] punto(ECPublicKey de) {
        byte[] sale = new byte[65];
        sale[0] = 4;
        pon(sale, 1, de.getW().getAffineX());
        pon(sale, 33, de.getW().getAffineY());
        return sale;
    }

    private static void pon(byte[] en, int desde, BigInteger n) {
        byte[] b = n.toByteArray();
        int sobra = Math.max(0, b.length - 32), largo = b.length - sobra;
        System.arraycopy(b, sobra, en, desde + 32 - largo, largo);
    }

    static byte[] abre(byte[] crudo, String privada, byte[] mia, byte[] secreto) throws GeneralSecurityException {
        if (crudo == null || crudo.length < 21 + 65 + 17 || (crudo[20] & 0xff) != 65 || crudo[21] != 4) throw new GeneralSecurityException("no es un aviso");
        byte[] sal = Arrays.copyOf(crudo, 16), suya = Arrays.copyOfRange(crudo, 21, 86);
        KeyFactory hace = KeyFactory.getInstance("EC");
        ECPrivateKey llave = (ECPrivateKey) hace.generatePrivate(new PKCS8EncodedKeySpec(de64(privada)));
        ECPoint p = new ECPoint(new BigInteger(1, Arrays.copyOfRange(suya, 1, 33)), new BigInteger(1, Arrays.copyOfRange(suya, 33, 65)));
        KeyAgreement a = KeyAgreement.getInstance("ECDH");
        a.init(llave);
        a.doPhase(hace.generatePublic(new ECPublicKeySpec(p, llave.getParams())), true);
        byte[] entrada = saca(a.generateSecret(), secreto, junta("WebPush: info\0".getBytes(StandardCharsets.US_ASCII), mia, suya), 32);
        byte[] con = saca(entrada, sal, "Content-Encoding: aes128gcm\0".getBytes(StandardCharsets.US_ASCII), 16);
        byte[] vez = saca(entrada, sal, "Content-Encoding: nonce\0".getBytes(StandardCharsets.US_ASCII), 12);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(con, "AES"), new GCMParameterSpec(128, vez));
        byte[] claro = c.doFinal(crudo, 86, crudo.length - 86);
        int fin = claro.length;
        while (fin > 0 && claro[fin - 1] == 0) fin--;
        if (fin == 0 || claro[fin - 1] != 2) throw new GeneralSecurityException("no es un aviso entero");
        return Arrays.copyOf(claro, fin - 1);
    }

    private static byte[] saca(byte[] de, byte[] sal, byte[] para, int largo) throws GeneralSecurityException {
        Mac m = Mac.getInstance("HmacSHA256");
        m.init(new SecretKeySpec(sal, "HmacSHA256"));
        byte[] medio = m.doFinal(de);
        m.init(new SecretKeySpec(medio, "HmacSHA256"));
        m.update(para);
        m.update((byte) 1);
        return Arrays.copyOf(m.doFinal(), largo);
    }

    private static byte[] junta(byte[]... son) {
        int n = 0;
        for (byte[] b : son) n += b.length;
        byte[] sale = new byte[n];
        n = 0;
        for (byte[] b : son) {
            System.arraycopy(b, 0, sale, n, b.length);
            n += b.length;
        }
        return sale;
    }
}
