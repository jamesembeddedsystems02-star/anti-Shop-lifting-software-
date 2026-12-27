package com.shopguard.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Menu;
import android.view.MenuItem;
import android.webkit.HttpAuthHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * ShopGuard for Android: the owner's window onto the ShopGuard computer in the shop.
 *
 * It asks once for that computer's address on the shop Wi-Fi and then shows its page:
 * live view, alerts with clips, zone setup and recording upload. All detection runs on
 * the ShopGuard computer. This app stores only the address and talks to nothing else.
 */
public class MainActivity extends Activity {
    private static final int PICK_FILE = 7;
    private SharedPreferences prefs;
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private String base = "";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("shopguard", MODE_PRIVATE);
        base = prefs.getString("base", "");
        if (base.isEmpty()) {
            showSetup(null);
        } else {
            showWeb();
        }
    }

    /** "192.168.1.20" becomes "http://192.168.1.20:8080". Returns "" when it cannot be read. */
    static String normalize(String text) {
        String s = text == null ? "" : text.trim();
        if (s.isEmpty()) {
            return "";
        }
        boolean hadScheme = s.matches("(?i)^https?://.*");
        if (!hadScheme) {
            s = "http://" + s;
        }
        Uri u = Uri.parse(s);
        if (u.getHost() == null || u.getHost().isEmpty()) {
            return "";
        }
        if (u.getPort() == -1 && "http".equalsIgnoreCase(u.getScheme())) {
            return "http://" + u.getHost() + ":8080";
        }
        return u.getScheme().toLowerCase() + "://" + u.getAuthority();
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private void showSetup(String problem) {
        if (web != null) {
            web.destroy();
            web = null;
        }
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(32), dp(24), dp(24));

        TextView title = new TextView(this);
        title.setText("Connect to ShopGuard");
        title.setTextSize(24);
        box.addView(title);

        TextView help = new TextView(this);
        help.setText("Type the address of the ShopGuard computer in your shop. "
                + "Your phone must be on the same Wi-Fi. Example: 192.168.1.20");
        help.setTextSize(16);
        help.setPadding(0, dp(12), 0, dp(12));
        box.addView(help);

        final EditText input = new EditText(this);
        input.setHint("192.168.1.20");
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(base.replace("http://", "").replace(":8080", ""));
        box.addView(input);

        final TextView error = new TextView(this);
        error.setTextSize(15);
        error.setTextColor(0xFFFF9A62);
        error.setPadding(0, dp(8), 0, dp(8));
        if (problem != null) {
            error.setText(problem);
        }

        Button go = new Button(this);
        go.setText("Connect");
        go.setOnClickListener(v -> {
            String addr = normalize(input.getText().toString());
            if (addr.isEmpty()) {
                error.setText("That does not look like an address. Example: 192.168.1.20");
                return;
            }
            base = addr;
            prefs.edit().putString("base", base).apply();
            showWeb();
        });
        box.addView(go);
        box.addView(error);
        setContentView(box);
    }

    private void showWeb() {
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if (u.toString().startsWith(base)) {
                    return false;                       // stay inside ShopGuard
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                    // no app can open it
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError err) {
                if (request.isForMainFrame()) {
                    showSetup("Could not reach ShopGuard at " + base
                            + ". Check that the computer is on, ShopGuard is running, and this phone is on the shop Wi-Fi.");
                }
            }

            @Override
            public void onReceivedHttpAuthRequest(WebView view, final HttpAuthHandler handler, String host, String realm) {
                final EditText pw = new EditText(MainActivity.this);
                pw.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                pw.setHint("Password");
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("ShopGuard password")
                        .setView(pw)
                        .setCancelable(false)
                        .setPositiveButton("OK", (d, w) -> handler.proceed("owner", pw.getText().toString()))
                        .setNegativeButton("Cancel", (d, w) -> handler.cancel())
                        .show();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) {
                    fileCallback.onReceiveValue(null);
                }
                fileCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("*/*");
                try {
                    startActivityForResult(pick, PICK_FILE);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });
        web.setDownloadListener((url, agent, disposition, mime, length) -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception ignored) {
                // no app can open it
            }
        });
        setContentView(web);
        web.loadUrl(base + "/");
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILE && fileCallback != null) {
            Uri[] picked = (result == RESULT_OK && data != null && data.getData() != null)
                    ? new Uri[]{data.getData()} : null;
            fileCallback.onReceiveValue(picked);
            fileCallback = null;
        }
    }

    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(0, 1, 0, "Reload");
        menu.add(0, 2, 1, "Change address");
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem item) {
        if (item.getItemId() == 1 && web != null) {
            web.reload();
            return true;
        }
        if (item.getItemId() == 2) {
            showSetup(null);
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
