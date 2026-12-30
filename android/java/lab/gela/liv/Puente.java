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
        ventana.runOnUiThread(() -> {
            if (si) ventana.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else ventana.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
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
