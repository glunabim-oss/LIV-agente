package lab.gela.liv;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.IBinder;
import android.os.PowerManager;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/** Decir un recordatorio en voz alta con LIV cerrada. Con la voz de LIV, que da el servidor; si no puede, con la de Android.
 *  Con el aparato en silencio o en «No molestar» no habla. */
public final class Voz extends Service {
    private static final int SUYO = 2, LARGO = 40;
    private static final AudioAttributes COMO = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    private static volatile CountDownLatch acaba;          // lo que esta diciendo ahora
    private final ExecutorService cola = Executors.newSingleThreadExecutor();

    static void di(Context c, String id, String texto) {
        if (callado(c)) return;
        try {
            c.startForegroundService(new Intent(c, Voz.class).putExtra("id", id).putExtra("texto", texto));
        } catch (IllegalStateException e) {                // Android no la deja despertarse ahora: queda el aviso
            Log.w("LIV", "no ha dejado hablar", e);
        }
    }

    static boolean callado(Context c) {
        return c.getSystemService(AudioManager.class).getRingerMode() != AudioManager.RINGER_MODE_NORMAL
            || c.getSystemService(NotificationManager.class).getCurrentInterruptionFilter() > NotificationManager.INTERRUPTION_FILTER_ALL;
    }

    static void calla() {
        CountDownLatch a = acaba;
        if (a != null) a.countDown();
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }

    @Override
    public int onStartCommand(Intent i, int marcas, int vez) {
        Avisos.canales(this);
        startForeground(SUYO, new Notification.Builder(this, Avisos.CANAL_VOZ).setSmallIcon(R.drawable.aviso).setColor(getColor(R.color.marino))
            .setContentTitle("LIV te lo está diciendo").build());
        cola.execute(() -> {
            PowerManager.WakeLock despierta = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "liv:voz");
            despierta.acquire((LARGO * 2 + 20) * 1000L);
            try {
                acaba = new CountDownLatch(1);
                acaba.await(1200, TimeUnit.MILLISECONDS);  // que acabe antes el sonido del aviso
                if (acaba.getCount() > 0 && i != null && !deLiv(i.getStringExtra("id"))) deAndroid(i.getStringExtra("texto"));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } finally {
                acaba = null;
                if (despierta.isHeld()) despierta.release();
                stopSelf(vez);
            }
        });
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        calla();
        cola.shutdownNow();
        super.onDestroy();
    }

    private boolean deLiv(String id) throws InterruptedException {
        File suena = new File(getCacheDir(), "dice.mp3");
        MediaPlayer m = new MediaPlayer();
        try {
            byte[] audio = Casa.pide(this, "/entra/voz", new JSONObject().put("id", id), 12000, 4 * 1024 * 1024);
            try (FileOutputStream a = new FileOutputStream(suena)) {
                a.write(audio);
            }
            CountDownLatch fin = acaba;
            boolean[] roto = {false};
            m.setAudioAttributes(COMO);
            m.setDataSource(suena.getPath());
            m.setOnCompletionListener(x -> fin.countDown());
            m.setOnErrorListener((x, que, mas) -> {
                roto[0] = true;
                fin.countDown();
                return true;
            });
            m.prepare();
            m.start();
            Log.i("LIV", "habla LIV");
            fin.await(LARGO, TimeUnit.SECONDS);
            return !roto[0];
        } catch (IOException | JSONException | IllegalStateException e) {
            return false;
        } finally {
            m.release();
            suena.delete();
        }
    }

    private void deAndroid(String texto) throws InterruptedException {
        CountDownLatch lista = new CountDownLatch(1), fin = acaba;
        int[] como = {TextToSpeech.ERROR};
        TextToSpeech t = new TextToSpeech(this, x -> {
            como[0] = x;
            lista.countDown();
        });
        try {
            if (!lista.await(8, TimeUnit.SECONDS) || como[0] != TextToSpeech.SUCCESS) return;
            if (t.setLanguage(Locale.forLanguageTag("es-US")) < 0 && t.setLanguage(Locale.forLanguageTag("es")) < 0) return;
            t.setAudioAttributes(COMO);
            t.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override
                public void onStart(String s) {}

                @Override
                public void onDone(String s) {
                    fin.countDown();
                }

                @Override
                public void onError(String s) {
                    fin.countDown();
                }
            });
            if (t.speak(texto, TextToSpeech.QUEUE_FLUSH, new Bundle(), "liv") != TextToSpeech.SUCCESS) return;
            Log.i("LIV", "habla Android");
            fin.await(LARGO, TimeUnit.SECONDS);
        } finally {
            t.stop();
            t.shutdown();
        }
    }
}
