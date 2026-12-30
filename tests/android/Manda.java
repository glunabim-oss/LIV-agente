import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Looper;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Entregarle a la app un aviso cifrado como se lo entregan los servicios de Google. Para el emulador, con permisos de administrador:
 *  CLASSPATH=manda.dex app_process / Manda <archivo> */
public final class Manda {
    public static void main(String[] a) throws Exception {
        Looper.prepareMainLooper();
        Class<?> hilo = Class.forName("android.app.ActivityThread");
        Context c = (Context) hilo.getMethod("getSystemContext").invoke(hilo.getMethod("systemMain").invoke(null));
        // La misma licencia que da Google a un aviso urgente: despertar a la app y dejarle poner un servicio a la vista.
        Class<?> opciones = Class.forName("android.app.BroadcastOptions");
        Object o = opciones.getMethod("makeBasic").invoke(null);
        for (Method m : opciones.getMethods())
            if (m.getName().equals("setTemporaryAppAllowlist") && m.getParameterCount() == 4) m.invoke(o, 10000L, 0, 101, "ensayo");
        Intent i = new Intent("com.google.android.c2dm.intent.RECEIVE").setComponent(new ComponentName("lab.gela.liv", "lab.gela.liv.Llega"))
            .addFlags(Intent.FLAG_RECEIVER_FOREGROUND).putExtra("rawData", Files.readAllBytes(Paths.get(a[0])));
        Object quien = Class.forName("android.os.Process").getMethod("myUserHandle").invoke(null);
        c.getClass().getMethod("sendBroadcastAsUser", Intent.class, Class.forName("android.os.UserHandle"), String.class, Bundle.class)
            .invoke(c, i, quien, null, opciones.getMethod("toBundle").invoke(o));
        System.out.println("mandado");
        System.exit(0);
    }
}
