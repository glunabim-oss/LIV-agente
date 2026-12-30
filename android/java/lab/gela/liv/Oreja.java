package lab.gela.liv;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** El oido de «Oye LIV», dentro de la app. Es el mismo modelo del PC (nucleo/modelos/oye_liv.onnx), leido de su archivo y ejecutado aqui sin
 *  ninguna libreria: asi el sonido no sale del aparato. Da el mismo numero que el del PC (tests/test_oreja.py lo compara).
 *
 *  Cada paso son 80 ms: el espectro, tres convoluciones que lo reducen, cuatro bloques que recuerdan lo ultimo que han oido, y al final una
 *  cabeza que mira los ultimos 16 pasos y dice cuanto se parece a «oye LIV». Un solo hilo cada vez. */
final class Oreja {
    static final int TROZO = 1280;                           // 80 ms a 16 kHz
    private static final int VE = 512, SALTO = 160, TRAMAS = 8, RAYAS = 257, BANDAS = 40, D = 144, CABEZAS = 4, POR = 36, GUARDA = 32, NUCLEO = 15,
        SALE = 96, CTX = 16, H = 128, HPOR = 32;

    private final float[] ventana, giraC = new float[VE / 2], giraS = new float[VE / 2], bandas, sub0, sub0b, sub2, sub2b, sub3, sub3b, sub5, sub5b, sub6, sub6b, lin, linB, fuera, fueraB, norma, normaB;
    private final Bloque[] bloques = new Bloque[4];
    private final float[][] conv = new float[3][], convB = new float[3][], convN = new float[3][], convNB = new float[3][];
    private final float[] atiende, atiendeB, junta, juntaB, ultima, ultimaB, dice;
    private final float diceB;
    private final int[] vuelve = new int[VE], desdeRaya = new int[BANDAS], hastaRaya = new int[BANDAS];
    private final float[][] cos = new float[GUARDA + 1][POR / 2], sin = new float[GUARDA + 1][POR / 2];

    private Memoria va = new Memoria();
    private final Memoria fria;
    private float[] queda = new float[0];

    /** Lo que recuerda de un paso al siguiente. */
    private static final class Memoria {
        final float[] audio = new float[VE - SALTO], s0 = new float[BANDAS], s1 = new float[64 * 20], s2 = new float[64 * 10], ctx = new float[CTX * SALE],
            primera = new float[CTX * H];                    // la primera convolucion de la cabeza: solo cambian sus bordes
        final float[][] k = new float[4][CABEZAS * GUARDA * POR], v = new float[4][CABEZAS * GUARDA * POR], c = new float[4][D * NUCLEO];
        long paso;

        Memoria copia() {
            Memoria m = new Memoria();
            float[][] de = todo(), a = m.todo();
            for (int i = 0; i < de.length; i++) System.arraycopy(de[i], 0, a[i], 0, de[i].length);
            m.paso = paso;
            return m;
        }

        private float[][] todo() {
            List<float[]> l = new ArrayList<>(Arrays.asList(audio, s0, s1, s2, ctx, primera));
            l.addAll(Arrays.asList(k));
            l.addAll(Arrays.asList(v));
            l.addAll(Arrays.asList(c));
            return l.toArray(new float[0][]);
        }
    }

    private static final class Bloque {
        float[] n1, n1b, a1, a1b, b1, b1b, nA, nAb, qkv, qkvB, o, oB, nC, nCb, p1, p1b, dw, dwB, nN, nNb, p2, p2b, n2, n2b, a2, a2b, b2, b2b, nO, nOb;
    }

    Oreja(byte[] onnx) {
        Map<String, float[]> t = pesos(onnx);
        // El espectro va en el modelo como una convolucion: es una transformada de Fourier con su ventana, y asi cuesta cien veces menos.
        ventana = Arrays.copyOf(toma(t, "enc.frontend.basis"), VE);
        for (int i = 0; i < VE; i++) vuelve[i] = Integer.reverse(i) >>> 32 - Integer.numberOfTrailingZeros(VE);
        for (int i = 0; i < VE / 2; i++) {
            giraC[i] = (float) Math.cos(2 * Math.PI * i / VE);
            giraS[i] = (float) -Math.sin(2 * Math.PI * i / VE);
        }
        bandas = vuelta(toma(t, "enc.frontend.fb"), RAYAS, BANDAS);          // [banda][raya]
        for (int f = 0; f < BANDAS; f++) {
            int a = 0, b = RAYAS;
            while (a < b && bandas[f * RAYAS + a] == 0) a++;
            while (b > a && bandas[f * RAYAS + b - 1] == 0) b--;
            desdeRaya[f] = a;
            hastaRaya[f] = b;
        }
        sub0 = toma(t, "enc.sub.0.weight");
        sub0b = toma(t, "enc.sub.0.bias");
        sub2 = toma(t, "enc.sub.2.weight");
        sub2b = toma(t, "enc.sub.2.bias");
        sub3 = vuelta(toma(t, "enc.sub.3.weight"), 64, 64);
        sub3b = toma(t, "enc.sub.3.bias");
        sub5 = toma(t, "enc.sub.5.weight");
        sub5b = toma(t, "enc.sub.5.bias");
        sub6 = vuelta(toma(t, "enc.sub.6.weight"), 64, 64);
        sub6b = toma(t, "enc.sub.6.bias");
        // Las matrices no llevan nombre: van numeradas en el orden en que se usan.
        TreeMap<Integer, float[]> suyas = new TreeMap<>();
        for (Map.Entry<String, float[]> e : t.entrySet())
            if (e.getKey().startsWith("onnx::MatMul_")) suyas.put(Integer.parseInt(e.getKey().substring(13)), e.getValue());
        if (suyas.size() != 2 + 4 * 8 + 1) throw new IllegalArgumentException("no es el modelo de «Oye LIV»");
        float[][] m = suyas.values().toArray(new float[0][]);
        int n = 0;
        lin = m[n++];
        linB = toma(t, "enc.lin.bias");
        for (int i = 0; i < 4; i++) {
            Bloque b = bloques[i] = new Bloque();
            String de = "enc.blocks." + i + ".";
            b.a1 = m[n++];
            b.b1 = m[n++];
            b.qkv = m[n++];
            b.o = m[n++];
            b.p1 = m[n++];
            b.p2 = m[n++];
            b.a2 = m[n++];
            b.b2 = m[n++];
            b.n1 = toma(t, de + "ff1.0.weight");
            b.n1b = toma(t, de + "ff1.0.bias");
            b.a1b = toma(t, de + "ff1.1.bias");
            b.b1b = toma(t, de + "ff1.4.bias");
            b.nA = toma(t, de + "ln_att.weight");
            b.nAb = toma(t, de + "ln_att.bias");
            b.qkvB = toma(t, de + "qkv.bias");
            b.oB = toma(t, de + "o.bias");
            b.nC = toma(t, de + "ln_conv.weight");
            b.nCb = toma(t, de + "ln_conv.bias");
            b.p1b = toma(t, de + "pw1.bias");
            b.dw = toma(t, de + "dw.weight");
            b.dwB = toma(t, de + "dw.bias");
            b.nN = toma(t, de + "conv_norm.weight");
            b.nNb = toma(t, de + "conv_norm.bias");
            b.p2b = toma(t, de + "pw2.bias");
            b.n2 = toma(t, de + "ff2.0.weight");
            b.n2b = toma(t, de + "ff2.0.bias");
            b.a2b = toma(t, de + "ff2.1.bias");
            b.b2b = toma(t, de + "ff2.4.bias");
            b.nO = toma(t, de + "ln_out.weight");
            b.nOb = toma(t, de + "ln_out.bias");
        }
        fuera = m[n++];
        fueraB = toma(t, "enc.out.bias");
        norma = toma(t, "norm.weight");
        normaB = toma(t, "norm.bias");
        for (int i = 0; i < 3; i++) {
            float[] w = toma(t, "head.conv." + 3 * i + ".weight");
            conv[i] = vuelta(w, H, w.length / H);            // [entra][tres][sale]: se suma por filas
            convB[i] = toma(t, "head.conv." + 3 * i + ".bias");
            convN[i] = toma(t, "head.conv." + (3 * i + 1) + ".weight");
            convNB[i] = toma(t, "head.conv." + (3 * i + 1) + ".bias");
        }
        atiende = m[n];
        atiendeB = toma(t, "head.attention.in_proj_bias");
        junta = vuelta(toma(t, "head.attention.out_proj.weight"), H, H);
        juntaB = toma(t, "head.attention.out_proj.bias");
        ultima = toma(t, "head.attn_norm.weight");
        ultimaB = toma(t, "head.attn_norm.bias");
        dice = toma(t, "head.out.weight");
        diceB = toma(t, "head.out.bias")[0];
        for (int p = 0; p <= GUARDA; p++)
            for (int i = 0; i < POR / 2; i++) {
                double a = p * (double) (float) Math.pow(10000, -2.0 * i / POR);
                cos[p][i] = (float) Math.cos(a);
                sin[p][i] = (float) Math.sin(a);
            }
        repasa(va, 0, CTX);
        for (int i = 0; i < 25; i++) paso(new float[TROZO], 0);       // dos segundos de silencio: asi empezo siempre al aprender
        fria = va.copia();
    }

    /** Venia de un silencio: lo de antes ya no cuenta. */
    void olvida() {
        va = fria.copia();
        queda = new float[0];
    }

    /** Lo mas que se ha parecido a «oye LIV» lo que hay en este trozo, de 0 a 1. PCM de 16 bits a 16 kHz. */
    float oye(byte[] pcm) {
        int trae = pcm.length / 2;
        float[] x = Arrays.copyOf(queda, queda.length + trae);
        ByteBuffer de = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < trae; i++) x[queda.length + i] = de.getShort(2 * i) / 32768f;
        float mejor = 0;
        int p = 0;
        for (; x.length - p >= TROZO; p += TROZO) mejor = Math.max(mejor, paso(x, p));
        queda = Arrays.copyOfRange(x, p, x.length);
        return mejor;
    }

    // ───── Un paso ─────

    private float paso(float[] entra, int desde) {
        Memoria m = va;
        // El espectro, en 40 bandas y 8 tramas.
        float[] x = new float[VE - SALTO + TROZO];
        System.arraycopy(m.audio, 0, x, 0, m.audio.length);
        System.arraycopy(entra, desde, x, m.audio.length, TROZO);
        System.arraycopy(x, TROZO, m.audio, 0, m.audio.length);
        float[] c0 = new float[BANDAS * (TRAMAS + 1)], re = new float[VE], im = new float[VE];
        for (int f = 0; f < BANDAS; f++) c0[f * (TRAMAS + 1)] = m.s0[f];
        for (int t = 0; t < TRAMAS; t++) {
            for (int i = 0; i < VE; i++) re[vuelve[i]] = x[t * SALTO + i] * ventana[i];
            Arrays.fill(im, 0);
            fourier(re, im);
            for (int f = 0; f < BANDAS; f++) {
                float s = 0;
                for (int r = desdeRaya[f]; r < hastaRaya[f]; r++) s += (re[r] * re[r] + im[r] * im[r]) * bandas[f * RAYAS + r];
                c0[f * (TRAMAS + 1) + t + 1] = ((float) Math.log(s + 1e-9f) + 9f) / 6f;
            }
        }
        for (int f = 0; f < BANDAS; f++) m.s0[f] = c0[f * (TRAMAS + 1) + TRAMAS];
        // Se reduce a la mitad tres veces, en bandas y en tiempo.
        float[] c1 = reduce(c0, 1, BANDAS, 9, sub0, sub0b, 5), c2;
        positivo(c1);
        recuerda(c1, m.s1, 20, 5);
        c2 = mezcla(reduce(c1, 64, 20, 5, sub2, sub2b, 3), sub3, sub3b, 10, 3);
        recuerda(c2, m.s2, 10, 3);
        float[] c3 = mezcla(reduce(c2, 64, 10, 3, sub5, sub5b, 2), sub6, sub6b, 5, 2);
        float[] plano = new float[320];
        for (int i = 0; i < 320; i++) plano[i] = c3[2 * i + 1];
        float[] y = por(plano, lin, linB, D);
        for (int i = 0; i < 4; i++) y = bloque(bloques[i], y, m, i);
        m.paso++;
        // La cabeza, con los ultimos 16 pasos.
        float[] e = por(y, fuera, fueraB, SALE);
        normal(e, 0, SALE, norma, normaB);
        System.arraycopy(m.ctx, SALE, m.ctx, 0, (CTX - 1) * SALE);
        System.arraycopy(e, 0, m.ctx, (CTX - 1) * SALE, SALE);
        // Lo del medio es lo de antes, un sitio mas atras. El primero pierde a su vecino y los dos ultimos ganan uno.
        System.arraycopy(m.primera, H, m.primera, 0, (CTX - 1) * H);
        repasa(m, 0, 1);
        repasa(m, CTX - 2, CTX);
        return cabeza(m.primera);
    }

    private void repasa(Memoria m, int de, int a) {
        for (int t = de; t < a; t++) convoluciona(m.ctx, SALE, conv[0], convB[0], m.primera, t);
    }

    /** Un paso de una convolucion de tres, con todos sus canales. */
    private static void convoluciona(float[] x, int entra, float[] w, float[] b, float[] y, int t) {
        System.arraycopy(b, 0, y, t * H, H);
        for (int i = 0; i < 3; i++) {
            int de = t + i - 1;
            if (de < 0 || de >= CTX) continue;
            for (int c = 0; c < entra; c++) if (x[de * entra + c] != 0) suma(y, t * H, w, (c * 3 + i) * H, x[de * entra + c], H);
        }
    }

    /** La transformada de 512 puntos, sobre lo ya desordenado. */
    private void fourier(float[] re, float[] im) {
        for (int n = 1; n < VE; n *= 2)
            for (int k = 0; k < n; k++) {
                float c = giraC[k * (VE / 2 / n)], s = giraS[k * (VE / 2 / n)];
                for (int i = k; i < VE; i += 2 * n) {
                    float a = re[i + n] * c - im[i + n] * s, b = re[i + n] * s + im[i + n] * c;
                    re[i + n] = re[i] - a;
                    im[i + n] = im[i] - b;
                    re[i] += a;
                    im[i] += b;
                }
            }
    }

    /** Convolucion de 3 × 3 de dos en dos, con la primera columna ya puesta: [canal][banda][1 + tiempo]. Deja sitio delante para lo recordado.
     *  Con un canal de entrada van todos los filtros a el; con 64, cada filtro al suyo. */
    private static float[] reduce(float[] x, int canales, int alto, int ancho, float[] w, float[] b, int sale) {
        int a = alto / 2, l = (ancho - 1) / 2;
        float[] y = new float[64 * a * sale];
        for (int c = 0; c < 64; c++)
            for (int f = 0; f < a; f++)
                for (int t = 0; t < l; t++) {
                    float s = b[c];
                    for (int i = 0; i < 3; i++) {
                        int r = 2 * f + i - 1;
                        if (r < 0 || r >= alto) continue;
                        int de = ((canales == 1 ? 0 : c) * alto + r) * ancho + 2 * t, q = c * 9 + 3 * i;
                        s += x[de] * w[q] + x[de + 1] * w[q + 1] + x[de + 2] * w[q + 2];
                    }
                    y[(c * a + f) * sale + t + 1] = s;
                }
        return y;
    }

    /** Mezcla los 64 canales de cada punto. */
    private static float[] mezcla(float[] x, float[] w, float[] b, int alto, int ancho) {
        float[] y = new float[x.length], s = new float[64];
        for (int f = 0; f < alto; f++)
            for (int t = 1; t < ancho; t++) {
                System.arraycopy(b, 0, s, 0, 64);
                for (int c = 0; c < 64; c++) suma(s, 0, w, c * 64, x[(c * alto + f) * ancho + t], 64);
                for (int c = 0; c < 64; c++) y[(c * alto + f) * ancho + t] = Math.max(0, s[c]);
            }
        return y;
    }

    /** Pone delante la ultima columna del paso anterior, y se guarda la de este. */
    private static void recuerda(float[] x, float[] antes, int alto, int ancho) {
        for (int i = 0; i < 64 * alto; i++) {
            x[i * ancho] = antes[i];
            antes[i] = x[i * ancho + ancho - 1];
        }
    }

    private float[] bloque(Bloque b, float[] x, Memoria m, int cual) {
        medio(x, b.n1, b.n1b, b.a1, b.a1b, b.b1, b.b1b);
        // Atencion a los 32 pasos de antes y a este.
        float[] z = x.clone();
        normal(z, 0, D, b.nA, b.nAb);
        float[] q = por(z, b.qkv, b.qkvB, 3 * D), k = m.k[cual], v = m.v[cual], sale = new float[D], nota = new float[GUARDA + 1], gq = new float[POR];
        int hay = (int) Math.min(GUARDA, m.paso);
        for (int h = 0; h < CABEZAS; h++) {
            for (int i = 0; i < POR / 2; i++) {
                float p = q[h * POR + 2 * i], s = q[h * POR + 2 * i + 1];
                gq[2 * i] = p * cos[GUARDA][i] - s * sin[GUARDA][i];
                gq[2 * i + 1] = p * sin[GUARDA][i] + s * cos[GUARDA][i];
            }
            float mayor = Float.NEGATIVE_INFINITY;
            for (int t = GUARDA - hay; t <= GUARDA; t++) {
                float[] de = t < GUARDA ? k : q;
                int d = t < GUARDA ? (h * GUARDA + t) * POR : D + h * POR;
                float s = 0;
                for (int i = 0; i < POR / 2; i++) {
                    float p = de[d + 2 * i], r = de[d + 2 * i + 1];
                    s += gq[2 * i] * (p * cos[t][i] - r * sin[t][i]) + gq[2 * i + 1] * (p * sin[t][i] + r * cos[t][i]);
                }
                nota[t] = s / 6f;
                mayor = Math.max(mayor, nota[t]);
            }
            reparte(nota, GUARDA - hay, GUARDA + 1, mayor);
            for (int t = GUARDA - hay; t < GUARDA; t++) suma(sale, h * POR, v, (h * GUARDA + t) * POR, nota[t], POR);
            suma(sale, h * POR, q, 2 * D + h * POR, nota[GUARDA], POR);
            for (float[][] par : new float[][][] {{k, {D}}, {v, {2 * D}}}) {
                System.arraycopy(par[0], (h * GUARDA + 1) * POR, par[0], h * GUARDA * POR, (GUARDA - 1) * POR);
                System.arraycopy(q, (int) par[1][0] + h * POR, par[0], (h * GUARDA + GUARDA - 1) * POR, POR);
            }
        }
        mas(x, por(sale, b.o, b.oB, D), 1);
        // Convolucion con los 14 pasos de antes.
        z = x.clone();
        normal(z, 0, D, b.nC, b.nCb);
        float[] g = por(z, b.p1, b.p1b, 2 * D), c = m.c[cual];
        for (int i = 0; i < D; i++) {
            int de = i * NUCLEO;
            System.arraycopy(c, de + 1, c, de, NUCLEO - 1);
            c[de + NUCLEO - 1] = g[i] * ese(g[D + i]);
            float s = b.dwB[i];
            for (int t = 0; t < NUCLEO; t++) s += c[de + t] * b.dw[de + t];
            z[i] = s;
        }
        normal(z, 0, D, b.nN, b.nNb);
        for (int i = 0; i < D; i++) z[i] *= ese(z[i]);
        mas(x, por(z, b.p2, b.p2b, D), 1);
        medio(x, b.n2, b.n2b, b.a2, b.a2b, b.b2, b.b2b);
        normal(x, 0, D, b.nO, b.nOb);
        return x;
    }

    private static void medio(float[] x, float[] n, float[] nb, float[] a, float[] ab, float[] b, float[] bb) {
        float[] z = x.clone();
        normal(z, 0, D, n, nb);
        z = por(z, a, ab, 2 * D);
        for (int i = 0; i < z.length; i++) z[i] *= ese(z[i]);
        mas(x, por(z, b, bb, D), .5f);
    }

    private float cabeza(float[] primera) {
        float[] x = null;                                    // [paso][canal]
        for (int n = 0; n < 3; n++) {
            float[] y = n == 0 ? primera.clone() : new float[CTX * H];
            if (n > 0) for (int t = 0; t < CTX; t++) convoluciona(x, H, conv[n], convB[n], y, t);
            // Se normaliza todo junto, y los pesos van por canal y paso.
            double[] como = como(y, 0, y.length);
            for (int t = 0; t < CTX; t++)
                for (int c = 0; c < H; c++) {
                    int j = t * H + c, w1 = c * CTX + t;
                    y[j] = Math.max(0, (float) ((y[j] - como[0]) * como[1]) * convN[n][w1] + convNB[n][w1]);
                }
            x = y;
        }
        float[][] q = new float[CTX][];
        for (int t = 0; t < CTX; t++) q[t] = por(Arrays.copyOfRange(x, t * H, (t + 1) * H), atiende, atiendeB, 3 * H);
        float[] media = new float[H], nota = new float[CTX];
        float raiz = (float) Math.sqrt(HPOR);
        for (int t = 0; t < CTX; t++) {
            float[] sale = new float[H];
            for (int h = 0; h < CABEZAS; h++) {
                float mayor = Float.NEGATIVE_INFINITY;
                for (int u = 0; u < CTX; u++) {
                    float s = 0;
                    for (int i = 0; i < HPOR; i++) s += q[t][h * HPOR + i] * q[u][H + h * HPOR + i];
                    nota[u] = s / raiz;
                    mayor = Math.max(mayor, nota[u]);
                }
                reparte(nota, 0, CTX, mayor);
                for (int u = 0; u < CTX; u++) suma(sale, h * HPOR, q[u], 2 * H + h * HPOR, nota[u], HPOR);
            }
            float[] z = por(sale, junta, juntaB, H);
            for (int i = 0; i < H; i++) z[i] += x[t * H + i];
            normal(z, 0, H, ultima, ultimaB);
            for (int i = 0; i < H; i++) media[i] += z[i] / CTX;
        }
        float s = diceB;
        for (int i = 0; i < H; i++) s += media[i] * dice[i];
        return ese(s);
    }

    // ───── Cuentas ─────

    private static void suma(float[] y, int en, float[] w, int de, float por, int n) {
        for (int i = 0; i < n; i++) y[en + i] += w[de + i] * por;
    }

    private static float[] por(float[] x, float[] w, float[] b, int sale) {
        float[] y = b.clone();
        for (int i = 0; i < x.length; i++) suma(y, 0, w, i * sale, x[i], sale);
        return y;
    }

    private static void mas(float[] x, float[] y, float por) {
        for (int i = 0; i < x.length; i++) x[i] += y[i] * por;
    }

    private static float ese(float x) {
        return (float) (1 / (1 + Math.exp(-x)));
    }

    private static void positivo(float[] x) {
        for (int i = 0; i < x.length; i++) x[i] = Math.max(0, x[i]);
    }

    private static void reparte(float[] x, int de, int a, float mayor) {
        float s = 0;
        for (int i = de; i < a; i++) s += x[i] = (float) Math.exp(x[i] - mayor);
        for (int i = de; i < a; i++) x[i] /= s;
    }

    private static double[] como(float[] x, int de, int n) {
        double media = 0, v = 0;
        for (int i = 0; i < n; i++) media += x[de + i];
        media /= n;
        for (int i = 0; i < n; i++) v += (x[de + i] - media) * (x[de + i] - media);
        return new double[] {media, 1 / Math.sqrt(v / n + 1e-5)};
    }

    private static void normal(float[] x, int de, int n, float[] w, float[] b) {
        double[] c = como(x, de, n);
        for (int i = 0; i < n; i++) x[de + i] = (float) ((x[de + i] - c[0]) * c[1]) * w[i] + b[i];
    }

    private static float[] vuelta(float[] x, int filas, int columnas) {
        float[] y = new float[x.length];
        for (int f = 0; f < filas; f++) for (int c = 0; c < columnas; c++) y[c * filas + f] = x[f * columnas + c];
        return y;
    }

    // ───── El archivo del modelo ─────

    private static float[] toma(Map<String, float[]> t, String cual) {
        float[] x = t.get(cual);
        if (x == null) throw new IllegalArgumentException("al modelo de «Oye LIV» le falta " + cual);
        return x;
    }

    /** Los pesos de un archivo ONNX: es un protobuf, y de el solo se miran los tensores del grafo (campo 7, y dentro el 5). */
    private static Map<String, float[]> pesos(byte[] onnx) {
        Map<String, float[]> t = new HashMap<>();
        Lee m = new Lee(onnx, 0, onnx.length);
        while (m.sigue()) if (m.campo == 7 && m.de >= 0) {
            Lee g = new Lee(onnx, m.de, m.a);
            while (g.sigue()) if (g.campo == 5 && g.de >= 0) {
                Lee x = new Lee(onnx, g.de, g.a);
                String nombre = "";
                long tipo = 0;
                int de = -1, a = -1;
                while (x.sigue()) {
                    if (x.campo == 2) tipo = x.vale;
                    else if (x.campo == 8) nombre = new String(onnx, x.de, x.a - x.de, StandardCharsets.UTF_8);
                    else if (x.campo == 9 || x.campo == 4 && x.de >= 0) {
                        de = x.de;
                        a = x.a;
                    }
                }
                if (tipo != 1 || de < 0) continue;           // solo los de numeros con decimales
                float[] y = new float[(a - de) / 4];
                ByteBuffer.wrap(onnx, de, a - de).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(y);
                t.put(nombre, y);
            }
        }
        return t;
    }

    private static final class Lee {
        private final byte[] x;
        private int p;
        private final int fin;
        int campo, de, a;
        long vale;

        Lee(byte[] x, int p, int fin) {
            this.x = x;
            this.p = p;
            this.fin = fin;
        }

        boolean sigue() {
            if (p >= fin) return false;
            long k = numero();
            campo = (int) (k >>> 3);
            de = a = -1;
            switch ((int) (k & 7)) {
                case 0: vale = numero(); break;
                case 1: p += 8; break;
                case 2:
                    int n = (int) numero();
                    de = p;
                    a = p += n;
                    break;
                case 5: p += 4; break;
                default: throw new IllegalArgumentException("no es un modelo");
            }
            if (p > fin) throw new IllegalArgumentException("el modelo esta cortado");
            return true;
        }

        private long numero() {
            long v = 0;
            for (int s = 0; ; s += 7) {
                byte b = x[p++];
                v |= (long) (b & 127) << s;
                if (b >= 0) return v;
            }
        }
    }
}
