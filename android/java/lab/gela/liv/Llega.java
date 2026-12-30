package lab.gela.liv;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.util.Log;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import org.json.JSONException;
import org.json.JSONObject;

/** Lo que traen los servicios de Google: la ficha que se pidio, o un aviso de LIV. */
public final class Llega extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        if ("com.google.android.c2dm.intent.REGISTRATION".equals(i.getAction())) {
            Empuje.contesta(c, i);
            return;
        }
        byte[] crudo = i.getByteArrayExtra("rawData");
        if (!"com.google.android.c2dm.intent.RECEIVE".equals(i.getAction()) || crudo == null) return;
        SharedPreferences n = Casa.notas(c);
        try {
            byte[] claro = Cifra.abre(crudo, n.getString("privada", ""), Cifra.de64(n.getString("publica", "")), Cifra.de64(n.getString("secreto", "")));
            Avisos.llega(c, new JSONObject(new String(claro, StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException | IllegalArgumentException | JSONException e) {
            Log.w("LIV", "un aviso que no se puede abrir");       // cifrado para unas llaves que ya no se usan
        }
    }
}
