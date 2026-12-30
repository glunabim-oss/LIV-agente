package lab.gela.liv;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import java.io.IOException;
import java.util.Collections;
import org.json.JSONException;
import org.json.JSONObject;

/** «Hecha» y «En 10 minutos», sin abrir LIV. Repetirlo no hace nada de mas: con la red floja, se vuelve a probar. */
public final class Boton extends BroadcastReceiver {
    private static final int[] ESPERAS = {0, 2000, 6000};

    @Override
    public void onReceive(Context c, Intent i) {
        Voz.calla();
        String id = i.getStringExtra("id"), hace = i.getAction();
        if (id == null || "calla".equals(hace)) return;
        Avisos.quita(c, id);
        PendingResult luego = goAsync();
        new Thread(() -> {
            try {
                String mal = manda(c, id, hace);
                if (mal != null) Avisos.ensena(c, id, "No lo he podido apuntar", mal, Collections.emptyList());
            } finally {
                luego.finish();
            }
        }).start();
    }

    private static String manda(Context c, String id, String hace) {
        for (int espera : ESPERAS) {
            try {
                Thread.sleep(espera);
                Casa.pide(c, "/entra/aviso", new JSONObject().put("id", id).put("hace", hace), 6000, 65536);
                return null;
            } catch (Casa.No e) {
                if (e.estado < 500) return e.getMessage().isEmpty() ? "Tócalo para abrir LIV." : e.getMessage();
            } catch (IOException e) {
                continue;
            } catch (JSONException | InterruptedException e) {
                break;
            }
        }
        return "No llego a LIV. Tócalo para abrirla.";
    }
}
