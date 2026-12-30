package lab.gela.liv;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;

/** La ventana de LIV: la misma que en el navegador, servida por su servidor, a pantalla completa y sin navegador alrededor. */
public final class Ventana extends Activity {
    static final int VERSION = 4;                          // el mismo numero que APP en nucleo/app_android.py
    private static final int MICRO = 1, AVISOS = 2, ARCHIVO = 3;
    private static Ventana delante;

    private FrameLayout marco;
    private WebView web;
    private View sinRed;
    private String esta = "", pedida = "", firma = "";
    private final Runnable otraVez = this::prueba;
    private boolean fallo, hablan, enchufada;
    private final BroadcastReceiver corriente = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            enchufada = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
            luz();
        }
    };
    private PermissionRequest micro;
    private ValueCallback<Uri[]> archivos;

    /** Si la persona tiene LIV delante, ya entrada: lo que llegue lo ve dentro. */
    static boolean seVe() {
        return delante != null && delante.esta.startsWith(Casa.direccion(delante) + "/liv");
    }

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        Avisos.canales(this);
        marco = new FrameLayout(this);
        setContentView(marco);
        WindowManager.LayoutParams como = getWindow().getAttributes();
        if (Build.VERSION.SDK_INT >= 28) como.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        getWindow().setAttributes(como);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            marco.setOnApplyWindowInsetsListener((v, i) -> {   // a pantalla completa Android no encoge la ventana al salir el teclado
                v.setPadding(0, 0, 0, i.getInsets(WindowInsets.Type.ime()).bottom);
                return i;
            });
        }
        // Si Android la rehace, sigue por donde iba: lo que trajo la orden que la abrio ya se uso.
        if (guardado != null) pedida = guardado.getString("pedida", "");
        abre(guardado == null ? getIntent() : new Intent());
    }

    @Override
    protected void onSaveInstanceState(Bundle guarda) {
        super.onSaveInstanceState(guarda);
        guarda.putString("pedida", pedida);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        abre(i);
    }

    private void abre(Intent i) {
        String casa = Casa.direccion(this), aviso = i.getStringExtra("aviso"), codigo = i.getStringExtra("codigo");
        if (casa.isEmpty()) {
            avisaRed("Esta app no sabe cuál es tu servidor. Bájala otra vez desde LIV.");
            return;
        }
        boolean nueva = web == null;
        if (nueva) pinta();
        if (aviso != null) Voz.calla();
        if (codigo != null && codigo.matches("[A-Za-z0-9-]{8,20}")) pide(casa + "/?alta#" + codigo);
        else if (nueva || aviso != null && sinRed != null) pide(aviso != null ? casa + "/?aviso=" + Uri.encode(aviso) : pedida.isEmpty() ? casa + "/" : pedida);
        else if (aviso != null) dice("liv-aviso", JSONObject.quote(aviso));
        i.removeExtra("aviso");
        i.removeExtra("codigo");
    }

    private void pide(String url) {
        pedida = url;
        web.loadUrl(url);
    }

    /** Sin conexion se vuelve a probar sola mientras la persona la tenga delante: la red de una tablet tarda en volver al despertarla. */
    private void prueba() {
        marco.removeCallbacks(otraVez);
        if (sinRed != null && web != null && delante == this) web.loadUrl(pedida);
    }

    private void pinta() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.fondo));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);      // LIV habla sin que haya que tocar antes
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setTextZoom(100);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.addJavascriptInterface(new Puente(this), "LivApp");
        web.setWebViewClient(new Pagina());
        web.setWebChromeClient(new Cromo());
        // La app nueva la baja el navegador, que es quien sabe instalarla.
        web.setDownloadListener((url, agente, como, tipo, largo) -> fuera(Uri.parse(url)));
        marco.addView(web, 0, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    void dice(String suceso, String detalle) {
        if (web != null && seaSuya()) web.evaluateJavascript("dispatchEvent(new CustomEvent('" + suceso + "',{detail:" + detalle + "}))", null);
    }

    private boolean seaSuya() {
        return Casa.esSuya(this, web.getUrl());
    }

    private void fuera(Uri va) {
        if (!"https".equals(va.getScheme()) && !"http".equals(va.getScheme()) && !"mailto".equals(va.getScheme()) && !"tel".equals(va.getScheme())) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, va).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (ActivityNotFoundException e) {
            android.widget.Toast.makeText(this, "No hay con qué abrirlo en este aparato.", android.widget.Toast.LENGTH_LONG).show();
        }
    }

    // ───── Pantalla completa, siempre ─────

    @Override
    public void onWindowFocusChanged(boolean si) {
        super.onWindowFocusChanged(si);
        if (si) entera();
    }

    @SuppressWarnings("deprecation")
    private void entera() {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController m = getWindow().getInsetsController();
            if (m == null) return;
            m.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            m.hide(WindowInsets.Type.systemBars());
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        delante = this;
        if (web != null) web.onResume();
        registerReceiver(corriente, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        entera();
        prueba();
    }

    @Override
    protected void onPause() {
        if (delante == this) delante = null;
        unregisterReceiver(corriente);
        CookieManager.getInstance().flush();               // que este aparato siga dado de alta aunque Android cierre la app
        super.onPause();
    }

    @Override
    protected void onStop() {
        if (web != null) web.onPause();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        marco.removeCallbacks(otraVez);
        if (web != null) web.destroy();
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        // Primero, un paso atras dentro de LIV. Si no queda ninguno, se queda como estaba, para volver a ella.
        if (web == null || sinRed != null || !seVe()) moveTaskToBack(true);
        else web.evaluateJavascript("typeof LivCelular==='object'&&LivCelular.atras()", v -> { if (!"true".equals(v)) moveTaskToBack(true); });
    }

    // ───── La pantalla ─────

    void despierta(boolean si) {
        hablan = si;
        luz();
    }

    /** No se apaga mientras se habla con ella. Tampoco enchufada y esperando «Oye LIV»: con la pantalla apagada no oye. */
    void luz() {
        if (hablan || enchufada && Atenta.puesta(this) && seVe()) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    // ───── Permisos ─────

    void suscribe(String con, boolean pregunta) {
        firma = con;
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            if (pregunta) requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, AVISOS);
            else dice("liv-app", Empuje.mal("permiso").toString());
            return;
        }
        if (!Avisos.mano(this).areNotificationsEnabled()) {
            sinPermiso(pregunta);
            return;
        }
        Empuje.suscribe(this, firma, que -> dice("liv-app", que.toString()));
    }

    private void sinPermiso(boolean pregunta) {
        dice("liv-app", Empuje.mal("Android tiene los avisos de LIV apagados. Enciéndelos en la pantalla que se abre y vuelve a pulsar.").toString());
        if (pregunta) startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
    }

    @Override
    public void onRequestPermissionsResult(int cual, String[] son, int[] dados) {
        boolean si = dados.length > 0 && dados[0] == PackageManager.PERMISSION_GRANTED;
        if (cual == AVISOS) {
            if (si) suscribe(firma, true);
            else sinPermiso(!shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS));
        } else if (cual == MICRO && micro != null) {
            PermissionRequest m = micro;
            micro = null;
            if (si) m.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            else m.deny();
        }
    }

    @Override
    protected void onActivityResult(int cual, int como, Intent trae) {
        if (cual != ARCHIVO || archivos == null) return;
        Uri[] son = null;
        if (como == RESULT_OK && trae != null) {
            if (trae.getClipData() != null) {
                son = new Uri[trae.getClipData().getItemCount()];
                for (int k = 0; k < son.length; k++) son[k] = trae.getClipData().getItemAt(k).getUri();
            } else if (trae.getData() != null) son = new Uri[] {trae.getData()};
        }
        archivos.onReceiveValue(son);
        archivos = null;
    }

    // ───── Sin conexion ─────

    private void avisaRed(String texto) {
        if (sinRed != null) return;
        LinearLayout caja = new LinearLayout(this);
        caja.setOrientation(LinearLayout.VERTICAL);
        caja.setGravity(Gravity.CENTER);
        caja.setBackgroundColor(getColor(R.color.fondo));
        TextView dice = new TextView(this);
        dice.setText(texto);
        dice.setTextSize(18);
        dice.setTextColor(getColor(R.color.marino));
        dice.setGravity(Gravity.CENTER);
        int hueco = Math.round(24 * getResources().getDisplayMetrics().density);
        dice.setPadding(hueco, hueco, hueco, hueco);
        caja.addView(dice);
        if (web != null) {
            Button b = new Button(this);
            b.setText("Volver a probar");
            b.setAllCaps(false);
            b.setOnClickListener(v -> prueba());
            caja.addView(b, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }
        sinRed = caja;
        marco.addView(caja, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private final class Pagina extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest que) {
            if (Casa.esSuya(Ventana.this, que.getUrl().toString()) && !"/LIV.apk".equals(que.getUrl().getPath())) return false;
            fuera(que.getUrl());
            return true;
        }

        @Override
        public void onPageStarted(WebView v, String url, Bitmap icono) {
            fallo = false;
            esta = url;
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            luz();
            if (fallo) return;
            String casa = Casa.direccion(Ventana.this);
            // El codigo hace falta hasta entrar; la pagina lo quita de la direccion en cuanto lo pone en su sitio.
            if (!pedida.startsWith(casa + "/?alta") || url.startsWith(casa + "/liv")) pedida = casa + "/";
            if (sinRed == null) return;
            marco.removeView(sinRed);
            sinRed = null;
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest que, WebResourceError mal) {
            if (!que.isForMainFrame()) return;
            fallo = true;
            android.util.Log.w("LIV", "no llego: " + mal.getErrorCode() + " " + mal.getDescription());
            marco.removeCallbacks(otraVez);
            marco.postDelayed(otraVez, 4000);
            avisaRed("No llego a tu LIV.\nComprueba que hay internet.");
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail que) {
            marco.removeView(web);                         // Android le quito la memoria: se vuelve a abrir, en vez de cerrarse la app
            web.destroy();
            esta = "";
            pinta();
            pide(pedida);
            return true;
        }
    }

    private final class Cromo extends WebChromeClient {
        @Override
        public void onPermissionRequest(PermissionRequest pide) {
            boolean oir = java.util.Arrays.asList(pide.getResources()).contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE);
            if (!oir || !Casa.esSuya(Ventana.this, pide.getOrigin().toString())) {
                pide.deny();
            } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                pide.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                if (micro != null) micro.deny();
                micro = pide;
                requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, MICRO);
            }
        }

        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> da, FileChooserParams como) {
            if (archivos != null) archivos.onReceiveValue(null);
            archivos = da;
            Intent i = como.createIntent();
            if (como.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            try {
                startActivityForResult(i, ARCHIVO);
            } catch (ActivityNotFoundException e) {
                archivos = null;
                return false;
            }
            return true;
        }
    }
}
