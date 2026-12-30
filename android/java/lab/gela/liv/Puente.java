package lab.gela.liv;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.media.AudioManager;
import android.provider.Settings;
import android.util.Log;
import android.webkit.JavascriptInterface;

/** Lo que la ventana de LIV puede pedirle a la tablet: `LivApp` en ui/avisa.js. Solo existe en las paginas de su servidor. */
final class Puente {
    private final Ventana ventana;

    Puente(Ventana ventana) {
        this.ventana = ventana;
    }

    @JavascriptInterface
    public int version() {
        return Ventana.VERSION;
    }

    @JavascriptInterface
    public boolean puede() {
        return Empuje.puede(ventana);
    }

    /** Pide permiso si hace falta. Contesta con el suceso «liv-app»: lo que daria un navegador, o {error}. */
    @JavascriptInterface
    public void suscribe(String firma, boolean pregunta) {
        ventana.runOnUiThread(() -> ventana.suscribe(firma, pregunta));
    }

    @JavascriptInterface
    public void olvida() {
        ventana.runOnUiThread(() -> Empuje.olvida(ventana));
    }

    @JavascriptInterface
    public void barre() {
        ventana.runOnUiThread(() -> Avisos.barre(ventana));
    }

    /** Que la pantalla no se apague: mientras la persona habla con LIV. */
    @JavascriptInterface
    public void despierta(boolean si) {
        ventana.runOnUiThread(() -> ventana.despierta(si));
    }

    /** «Oye LIV» en este aparato: si esta puesto y como de atenta. */
    @JavascriptInterface
    public String oreja() {
        return Atenta.estado(ventana).toString();
    }

    @JavascriptInterface
    public void ponOreja(String dato) throws org.json.JSONException {
        Atenta.pon(ventana, dato);
        ventana.runOnUiThread(ventana::luz);
    }

    /** Un trozo de lo que suena (PCM de 16 bits a 16 kHz, en base64). Contesta con el suceso «liv-oreja»: {llama} o {error}. */
    @JavascriptInterface
    public void oye(String trozo, boolean empieza) {
        Atenta.oye(ventana, trozo, empieza, d -> ventana.runOnUiThread(() -> ventana.dice("liv-oreja", d)));
    }

    @JavascriptInterface
    public boolean habla() {
        return Casa.notas(ventana).getBoolean("habla", true);
    }

    @JavascriptInterface
    public void ponHabla(boolean si) {
        Casa.notas(ventana).edit().putBoolean("habla", si).apply();
    }

    /** Si ahora mismo no hablaria: en silencio, en vibrar o en «No molestar». */
    @JavascriptInterface
    public boolean callado() {
        return Voz.callado(ventana);
    }

    /** Que hace que un aviso no suene ahora mismo: «apagados», «canal», «silencio», «vibrar», «molestar», «volumen» o nada. */
    @JavascriptInterface
    public String mudo() {
        NotificationManager m = Avisos.mano(ventana);
        if (!m.areNotificationsEnabled()) return "apagados";
        Avisos.canales(ventana);
        NotificationChannel c = m.getNotificationChannel(Avisos.CANAL);
        if (c.getImportance() < NotificationManager.IMPORTANCE_DEFAULT || c.getSound() == null) return "canal";
        int timbre = ventana.getSystemService(AudioManager.class).getRingerMode();
        if (timbre != AudioManager.RINGER_MODE_NORMAL) return timbre == AudioManager.RINGER_MODE_SILENT ? "silencio" : "vibrar";
        return Voz.callado(ventana) ? "molestar" : Avisos.aCero(ventana) ? "volumen" : "";
    }

    /** Arreglarlo: el volumen lo sube ella; lo demas se abre en los ajustes de Android, y lo cambia la persona. */
    @JavascriptInterface
    public void suena(String que) {
        if (que.equals("volumen")) {
            AudioManager a = ventana.getSystemService(AudioManager.class);
            try {
                a.setStreamVolume(AudioManager.STREAM_NOTIFICATION, Math.max(1, a.getStreamMaxVolume(AudioManager.STREAM_NOTIFICATION) * 7 / 10), AudioManager.FLAG_SHOW_UI);
                return;
            } catch (SecurityException e) {                // con «No molestar» no deja
                Log.w("LIV", "no ha dejado subir el volumen", e);
            }
        }
        Intent i = que.equals("canal") ? new Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_CHANNEL_ID, Avisos.CANAL)
            : new Intent(que.equals("apagados") ? Settings.ACTION_APP_NOTIFICATION_SETTINGS : Settings.ACTION_SOUND_SETTINGS);
        try {
            ventana.startActivity(i.putExtra(Settings.EXTRA_APP_PACKAGE, ventana.getPackageName()));
        } catch (ActivityNotFoundException e) {
            Log.w("LIV", "sin esa pantalla", e);
        }
    }
}
