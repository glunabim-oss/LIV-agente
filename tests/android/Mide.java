package lab.gela.liv;

import java.nio.file.Files;
import java.nio.file.Paths;

/** Cuanto tarda el oido de la app en este Android, sin el freno de una app que se deja mirar por dentro: `app_process / lab.gela.liv.Mide`. */
public final class Mide {
    public static void main(String[] a) throws Exception {
        byte[] m = Files.readAllBytes(Paths.get(a[0])), un = new byte[2 * Oreja.TROZO];
        long t = System.nanoTime();
        Oreja o = new Oreja(m);
        long lista = System.nanoTime() - t;
        for (int i = 0; i < un.length; i++) un[i] = (byte) (i * 31 % 7);
        for (int i = 0; i < 300; i++) o.oye(un);
        t = System.nanoTime();
        for (int i = 0; i < 100; i++) o.oye(un);
        System.out.println("{\"lista\":" + lista / 1000000 + ",\"paso\":" + (System.nanoTime() - t) / 10000 / 1e4 + "}");
    }
}
