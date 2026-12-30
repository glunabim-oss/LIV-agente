package lab.gela.liv;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Ensenar un aviso, con sus botones. */
final class Avisos {
    static final String CANAL = "avisos", CANAL_VOZ = "voz";
    private static final int UNO = 1;

    private Avisos() {}

    static NotificationManager mano(Context c) {
        return c.getSystemService(NotificationManager.class);
    }

    static void canales(Context c) {
        NotificationChannel a = new NotificationChannel(CANAL, "Recordatorios y avisos", NotificationManager.IMPORTANCE_HIGH);
        a.setDescription("Tus recordatorios y citas, y cuando LIV acaba algo o necesita tu clic.");
        a.enableVibration(true);
        NotificationChannel v = new NotificationChannel(CANAL_VOZ, "Mientras LIV habla", NotificationManager.IMPORTANCE_LOW);
        v.setDescription("Android obliga a enseñarlo mientras te dice algo en voz alta.");
        v.setShowBadge(false);
        mano(c).createNotificationChannel(a);
        mano(c).createNotificationChannel(v);
    }

    static void llega(Context c, JSONObject d) {
        String id = d.optString("id", "liv");
        boolean prueba = id.startsWith("prueba_");
        if (!prueba && Ventana.seVe()) return;             // ya lo esta viendo dentro
        List<String> botones = new ArrayList<>();
        JSONArray dados = d.optJSONArray("botones");
        for (int k = 0; dados != null && k < dados.length(); k++) botones.add(dados.optString(k));
        ensena(c, id, d.optString("titulo", "LIV"), d.optString("texto", "Tienes un aviso. Abre LIV para verlo."), botones);
        if (d.optBoolean("voz") && Casa.notas(c).getBoolean("habla", true)) Voz.di(c, id, d.optString("titulo") + ". " + d.optString("texto"));
    }

    static void ensena(Context c, String id, String titulo, String texto, List<String> botones) {
        canales(c);
        Intent abre = new Intent(c, Ventana.class).setData(suyo("abre", id));
        if (!id.startsWith("prueba_") && !id.equals("liv")) abre.putExtra("aviso", id);       // los demas no llevan a ningun sitio
        Notification.Builder n = new Notification.Builder(c, CANAL).setSmallIcon(R.drawable.aviso).setColor(c.getColor(R.color.marino))
            .setContentTitle(titulo).setContentText(texto).setStyle(new Notification.BigTextStyle().bigText(texto))
            .setCategory(Notification.CATEGORY_REMINDER).setShowWhen(true).setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(c, 0, abre, COMO))
            .setDeleteIntent(boton(c, id, "calla"));
        if (botones.contains("hecha")) n.addAction(new Notification.Action.Builder(null, "Hecha", boton(c, id, "hecha")).build());
        if (botones.contains("luego")) n.addAction(new Notification.Action.Builder(null, "En 10 minutos", boton(c, id, "luego")).build());
        mano(c).notify(id, UNO, n.build());
    }

    private static final int COMO = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;

    private static Uri suyo(String que, String id) {       // cada uno el suyo: si no, Android los toma por el mismo
        return new Uri.Builder().scheme("liv").authority("aviso").appendPath(que).appendPath(id).build();
    }

    private static PendingIntent boton(Context c, String id, String que) {
        return PendingIntent.getBroadcast(c, 0, new Intent(c, Boton.class).setAction(que).setData(suyo(que, id)).putExtra("id", id), COMO);
    }

    static void quita(Context c, String id) {
        mano(c).cancel(id, UNO);
    }

    static void barre(Context c) {
        for (android.service.notification.StatusBarNotification n : mano(c).getActiveNotifications())
            if (n.getTag() != null) mano(c).cancel(n.getTag(), n.getId());
    }
}
