package lab.gela.liv;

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
}
