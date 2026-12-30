package lab.gela.liv;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.RemoteException;

/** Una linea abierta con los servicios de Google para pedirles la ficha de este aparato: es como la piden las apps que llevan su libreria.
 *  Contestan por ella misma, asi que no depende de que Android deje pasar un mensaje suelto. En el hilo de la ventana. */
final class Linea implements ServiceConnection {
    interface Dice {
        /** Una de las dos cosas: la ficha, o por que no. */
        void con(String ficha, String motivo);
    }

    private static final int PIDE = 1;                       // una peticion que espera respuesta
    private final Context app;
    private final Bundle que;
    private Dice dice;

    private Linea(Context app, Bundle que, Dice dice) {
        this.app = app;
        this.que = que;
        this.dice = dice;
    }

    static Linea abre(Context app, String google, Bundle que, Dice dice) {
        Linea l = new Linea(app, que, dice);
        boolean va;
        try {
            va = app.bindService(new Intent("com.google.android.c2dm.intent.REGISTER").setPackage(google), l, Context.BIND_AUTO_CREATE);
        } catch (SecurityException e) {
            va = false;
        }
        if (!va) l.acaba(null, "SIN_LINEA");
        return l;
    }

    @Override
    public void onServiceConnected(ComponentName quien, IBinder con) {
        if (dice == null) return;
        Message m = Message.obtain(null, PIDE, 1, 0);
        m.replyTo = new Messenger(new Handler(Looper.getMainLooper(), r -> {
            Bundle trae = r.getData(), dato = trae.getBundle("data");
            if (trae.getBoolean("unsupported", false)) acaba(null, "SIN_LINEA");
            else if (dato != null) {
                String ficha = dato.getString("registration_id"), mal = dato.getString("error");
                acaba(ficha, ficha != null ? null : mal != null ? mal : "SIN_FICHA");
            }
            return true;
        }));
        Bundle b = new Bundle();
        b.putBoolean("oneWay", false);
        b.putString("pkg", app.getPackageName());
        b.putBundle("data", que);
        m.setData(b);
        try {
            new Messenger(con).send(m);
        } catch (RemoteException e) {
            acaba(null, "LINEA_CORTADA");
        }
    }

    @Override
    public void onServiceDisconnected(ComponentName quien) {
        acaba(null, "LINEA_CORTADA");
    }

    @Override
    public void onBindingDied(ComponentName quien) {
        acaba(null, "LINEA_CORTADA");
    }

    @Override
    public void onNullBinding(ComponentName quien) {
        acaba(null, "SIN_LINEA");
    }

    /** Se acabo de esperar: lo que diga despues ya no cuenta. */
    void cuelga() {
        dice = null;
        try {
            app.unbindService(this);
        } catch (IllegalArgumentException e) {
            // ya estaba colgada
        }
    }

    private void acaba(String ficha, String motivo) {
        Dice d = dice;
        cuelga();
        if (d != null) d.con(ficha, motivo);
    }
}
