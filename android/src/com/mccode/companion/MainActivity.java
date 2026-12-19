package com.mccode.companion;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.DisplayMetrics;
import android.view.DisplayCutout;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.speech.RecognizerIntent;
import java.util.ArrayList;
import org.json.JSONObject;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.PopupWindow;
import android.widget.TextView;
import android.widget.Toast;
import java.net.URI;

/** Thin native shell: all McCode UI and model work remain on the configured desktop server. */
public final class MainActivity extends Activity {
    private static final String PREFS = "mccode_companion";
    private static final String SERVER_URL = "server_url";
    private static final int PICK_FILE = 41;
    private static final int MIC_PERMISSION = 42;
    private static final int DICTATION = 43;

    private static final class CompanionAction {
        final String controlId;
        final String title;
        final String description;

        CompanionAction(String controlId, String title, String description) {
            this.controlId = controlId;
            this.title = title;
            this.description = description;
        }
    }

    private static final CompanionAction[] COMPANION_ACTIONS = {
            new CompanionAction("#mcWorkbench", "Tools", "Find tools for your project or conversation."),
            new CompanionAction("#profileSwitch", "Models", "Choose the AI model McCode uses."),
            new CompanionAction("#persistLoop", "Persistent mode", "Keep long tasks running between steps."),
            new CompanionAction("#h2Toggle", "Harness²", "Turn the advanced helper harness on or off."),
            new CompanionAction("#goalLoop", "Goal", "Set or review what McCode should achieve."),
            new CompanionAction("#stop", "Stop", "Stop the current run."),
            new CompanionAction(null, "Reconnect", "Reload the paired server connection.")
    };

    private SharedPreferences preferences;
    private WebView webView;
    private ValueCallback<Uri[]> pendingFilePicker;
    private PermissionRequest pendingMicRequest;
    private PopupWindow companionMenu;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        preferences = getSharedPreferences(PREFS, MODE_PRIVATE);
        String savedServer = normalizeServer(preferences.getString(SERVER_URL, null));
        if (savedServer == null) {
            showPairScreen();
        } else {
            preferences.edit().putString(SERVER_URL, savedServer).apply();
            openWebUi(savedServer);
        }
    }

    /** Keep native chrome and WebView content clear of Android 15's edge-to-edge system bars. */
    private void applySystemBarInsets(View root) {
        final int baseLeft = root.getPaddingLeft(), baseTop = root.getPaddingTop();
        final int baseRight = root.getPaddingRight(), baseBottom = root.getPaddingBottom();
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int left, top, right, bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                left = safe.left;
                top = safe.top;
                right = safe.right;
                bottom = safe.bottom;
            } else {
                left = insets.getSystemWindowInsetLeft();
                top = insets.getSystemWindowInsetTop();
                right = insets.getSystemWindowInsetRight();
                bottom = insets.getSystemWindowInsetBottom();
                if (Build.VERSION.SDK_INT >= 28) {
                    DisplayCutout cutout = insets.getDisplayCutout();
                    if (cutout != null) {
                        left = Math.max(left, cutout.getSafeInsetLeft());
                        top = Math.max(top, cutout.getSafeInsetTop());
                        right = Math.max(right, cutout.getSafeInsetRight());
                        bottom = Math.max(bottom, cutout.getSafeInsetBottom());
                    }
                }
            }
            view.setPadding(baseLeft + left, baseTop + top, baseRight + right, baseBottom + bottom);
            return insets;
        });
        root.requestApplyInsets();
    }

    private LinearLayout connectionPage() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        page.setPadding(42, 42, 42, 42);
        page.setBackgroundColor(Color.rgb(23, 15, 28));
        applySystemBarInsets(page);
        TextView title = new TextView(this);
        title.setText("McCode² Companion"); title.setTextColor(Color.rgb(237, 183, 232)); title.setTextSize(28);
        page.addView(title);
        return page;
    }

    private void showPairScreen() {
        dismissCompanionMenu();
        LinearLayout page = connectionPage();
        TextView hint = new TextView(this);
        hint.setText("Enter your desktop gateway URL. Pairing opens securely in the companion and returns to the full McCode UI.");
        hint.setTextColor(Color.WHITE); hint.setTextSize(16); hint.setPadding(0, 18, 0, 24);
        EditText server = new EditText(this);
        server.setSingleLine(true); server.setHint("https://desktop.example.com/McCode or http://192.168.1.10:5124");
        server.setText(preferences.getString(SERVER_URL, "")); server.setTextColor(Color.WHITE); server.setHintTextColor(Color.LTGRAY);
        Button connect = new Button(this); connect.setText("Pair and open McCode");
        connect.setOnClickListener(v -> {
            String value = normalizeServer(server.getText().toString());
            if (value == null) { Toast.makeText(this, "Use an http:// or https:// server URL", Toast.LENGTH_LONG).show(); return; }
            preferences.edit().putString(SERVER_URL, value).apply();
            openWebUi(value);
        });
        page.addView(hint); page.addView(server, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-1, -2); bp.topMargin = 22; page.addView(connect, bp);
        setContentView(page);
    }

    private String normalizeServer(String input) {
        String value = input.trim().replaceAll("/+$", "");
        try { URI uri = new URI(value); if (("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) && uri.getHost() != null) return value; } catch (Exception ignored) { }
        return null;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private View createCompanionBar() {
        LinearLayout wrapper = new LinearLayout(this);
        wrapper.setOrientation(LinearLayout.VERTICAL);
        wrapper.setBackgroundColor(Color.rgb(30, 20, 37));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setMinimumHeight(dp(52));
        bar.setPadding(dp(14), dp(6), dp(10), dp(6));

        TextView title = new TextView(this);
        title.setText("McCode² Companion");
        title.setTextColor(Color.rgb(237, 183, 232));
        title.setTextSize(16);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setMaxLines(1);
        title.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(0, -2, 1);
        titleParams.rightMargin = dp(10);
        bar.addView(title, titleParams);

        Button actions = new Button(this);
        actions.setText("Quick actions");
        actions.setContentDescription("Open McCode quick actions");
        actions.setAllCaps(false);
        actions.setTextColor(Color.WHITE);
        actions.setTextSize(13);
        actions.setMaxLines(1);
        actions.setEllipsize(TextUtils.TruncateAt.END);
        actions.setMinWidth(0);
        actions.setMinimumWidth(0);
        actions.setMinHeight(dp(38));
        actions.setPadding(dp(12), 0, dp(12), 0);
        actions.setBackgroundTintList(ColorStateList.valueOf(Color.rgb(82, 49, 96)));
        actions.setOnClickListener(v -> showCompanionMenu(v));
        bar.addView(actions, new LinearLayout.LayoutParams(-2, -2));

        View divider = new View(this);
        divider.setBackgroundColor(Color.rgb(78, 52, 91));
        wrapper.addView(bar, new LinearLayout.LayoutParams(-1, -2));
        wrapper.addView(divider, new LinearLayout.LayoutParams(-1, Math.max(1, dp(1))));
        return wrapper;
    }

    private View createActionRow(CompanionAction action) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(16), dp(9), dp(16), dp(9));
        row.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.argb(42, 237, 183, 232)), null, new ColorDrawable(Color.WHITE)));

        TextView title = new TextView(this);
        title.setText(action.title);
        title.setTextSize(15);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor("#stop".equals(action.controlId) ? Color.rgb(255, 166, 174) : Color.WHITE);
        title.setMaxLines(1);
        title.setEllipsize(TextUtils.TruncateAt.END);
        row.addView(title, new LinearLayout.LayoutParams(-1, -2));

        TextView description = new TextView(this);
        description.setText(action.description);
        description.setTextSize(12.5f);
        description.setTextColor(Color.rgb(190, 174, 198));
        description.setMaxLines(2);
        description.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams descriptionParams = new LinearLayout.LayoutParams(-1, -2);
        descriptionParams.topMargin = dp(2);
        row.addView(description, descriptionParams);
        return row;
    }

    private ArrayAdapter<CompanionAction> companionActionAdapter() {
        return new ArrayAdapter<CompanionAction>(this, android.R.layout.simple_list_item_1, COMPANION_ACTIONS) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                return createActionRow(getItem(position));
            }
        };
    }

    private void showCompanionMenu(View anchor) {
        if (companionMenu != null && companionMenu.isShowing()) {
            companionMenu.dismiss();
            return;
        }

        ListView list = new ListView(this);
        list.setAdapter(companionActionAdapter());
        list.setDivider(null);
        list.setSelector(new ColorDrawable(Color.TRANSPARENT));
        list.setCacheColorHint(Color.TRANSPARENT);
        list.setVerticalScrollBarEnabled(false);
        list.setClipToPadding(false);
        list.setOverScrollMode(View.OVER_SCROLL_NEVER);
        list.setPadding(0, dp(6), 0, dp(6));
        list.setOnItemClickListener((parent, itemView, position, id) -> {
            CompanionAction action = COMPANION_ACTIONS[position];
            dismissCompanionMenu();
            if (action.controlId == null) reconnectPairedServer();
            else invokeWebControl(action);
        });

        FrameLayout container = new FrameLayout(this);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.rgb(42, 29, 51));
        shape.setCornerRadius(dp(18));
        shape.setStroke(Math.max(1, dp(1)), Color.rgb(101, 69, 116));
        container.setBackground(shape);
        container.setClipToOutline(true);
        container.addView(list, new FrameLayout.LayoutParams(-1, -1));

        DisplayMetrics metrics = getResources().getDisplayMetrics();
        int windowWidth = anchor.getRootView().getWidth() > 0 ? anchor.getRootView().getWidth() : metrics.widthPixels;
        int windowHeight = anchor.getRootView().getHeight() > 0 ? anchor.getRootView().getHeight() : metrics.heightPixels;
        int width = Math.min(dp(340), windowWidth - dp(24));
        width = Math.max(Math.min(dp(220), windowWidth), width);
        int availableHeight = Math.max(dp(140), windowHeight - dp(96));
        int height = Math.min(dp(438), availableHeight);

        final PopupWindow popup = new PopupWindow(container, width, height, true);
        popup.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(dp(10));
        popup.setOnDismissListener(() -> { if (companionMenu == popup) companionMenu = null; });
        companionMenu = popup;
        popup.showAsDropDown(anchor, 0, dp(6), Gravity.END);
    }

    private void invokeWebControl(final CompanionAction action) {
        final WebView view = webView;
        if (view == null) return;
        if (!isTrustedOrigin(view.getUrl())) {
            Toast.makeText(this, "Reconnect to the paired McCode server before using shortcuts.", Toast.LENGTH_LONG).show();
            return;
        }
        String script = "(function(){var control=document.querySelector(" + JSONObject.quote(action.controlId) + ");if(!control)return 'missing';if(control.disabled)return 'disabled';control.click();return 'clicked';})()";
        view.evaluateJavascript(script, result -> {
            if (result == null || !result.contains("clicked")) {
                Toast.makeText(this, action.title + " is not available on this McCode screen yet.", Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void reconnectPairedServer() {
        String server = normalizeServer(preferences.getString(SERVER_URL, ""));
        if (server == null) {
            showPairScreen();
            return;
        }
        final WebView view = webView;
        if (view == null) {
            openWebUi(server);
            return;
        }
        if (!isTrustedOrigin(view.getUrl())) {
            Toast.makeText(this, "Returning to the paired McCode server...", Toast.LENGTH_SHORT).show();
            loadPairedServer(server);
            return;
        }
        Toast.makeText(this, "Reconnecting to McCode...", Toast.LENGTH_SHORT).show();
        view.evaluateJavascript("typeof saveDraft==='function' && saveDraft()", result -> {
            if (webView == view && isTrustedOrigin(view.getUrl())) view.reload();
        });
    }

    private void dismissCompanionMenu() {
        if (companionMenu != null) {
            companionMenu.dismiss();
            companionMenu = null;
        }
    }

    private void showConnectionError(WebView failedView, String server, String detail) {
        failedView.post(() -> {
            if (webView != failedView || isFinishing() || isDestroyed()) return;
            dismissCompanionMenu();
            webView = null;
            failedView.stopLoading();
            LinearLayout page = connectionPage();
            TextView hint = new TextView(this);
            hint.setText(detail + "\n\nCheck that McCode is running on your computer.");
            hint.setTextColor(Color.WHITE);
            hint.setTextSize(16);
            hint.setPadding(0, 18, 0, 24);
            page.addView(hint);

            Button retry = new Button(this);
            retry.setText("Retry connection");
            retry.setOnClickListener(v -> openWebUi(server));
            page.addView(retry, new LinearLayout.LayoutParams(-1, -2));
            Button choose = new Button(this);
            choose.setText("Change server");
            choose.setOnClickListener(v -> showPairScreen());
            page.addView(choose, new LinearLayout.LayoutParams(-1, -2));
            setContentView(page);
            failedView.destroy();
        });
    }

    private void loadPairedServer(String server) {
        webView.loadUrl(server + "/");
    }

    private void openWebUi(String server) {
        dismissCompanionMenu();
        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true); settings.setDomStorageEnabled(true); settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false); settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        CookieManager.getInstance().setAcceptCookie(true);
        webView.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showConnectionError(view, server, "Could not reach the McCode server.");
                }
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
                if (request.isForMainFrame() && response.getStatusCode() >= 500) {
                    showConnectionError(view, server, "The McCode gateway returned HTTP " + response.getStatusCode() + ".");
                }
            }
            @Override public void onPageFinished(WebView view, String url) {
                if(isTrustedOrigin(url)) {
                    view.evaluateJavascript("window.mcEnableNativeDictation && window.mcEnableNativeDictation()", null);
                    try {
                        java.io.InputStream input=getResources().openRawResource(getResources().getIdentifier("companion_header", "raw", getPackageName()));
                        java.io.ByteArrayOutputStream output=new java.io.ByteArrayOutputStream();
                        byte[] bytes=new byte[4096]; int count;
                        while((count=input.read(bytes))!=-1)output.write(bytes,0,count);
                        input.close(); view.evaluateJavascript(new String(output.toByteArray(), "UTF-8"),null);
                    } catch(Exception ignored) { }
                }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri=request.getUrl();
                if("mccode".equals(uri.getScheme())) {
                    if(request.isForMainFrame() && isTrustedOrigin(view.getUrl())) {
                        if("dictate".equals(uri.getHost()))startDictation();
                        else if("refresh".equals(uri.getHost()))view.evaluateJavascript("typeof saveDraft==='function' && saveDraft()", result -> view.reload());
                        else if("server".equals(uri.getHost())) { view.destroy(); webView=null; showPairScreen(); }
                    }
                    return true;
                }
                return false;
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (pendingFilePicker != null) pendingFilePicker.onReceiveValue(null);
                pendingFilePicker = callback;
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT); pick.addCategory(Intent.CATEGORY_OPENABLE); pick.setType("*/*"); pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try { startActivityForResult(pick, PICK_FILE); } catch (ActivityNotFoundException e) { pendingFilePicker = null; callback.onReceiveValue(null); }
                return true;
            }
            @Override public void onPermissionRequest(PermissionRequest request) {
                if (!isTrustedOrigin(request.getOrigin().toString()) || !hasAudioCapture(request)) { request.deny(); return; }
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) { request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE}); return; }
                pendingMicRequest = request; requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC_PERMISSION);
            }
        });
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        applySystemBarInsets(shell);
        shell.setBackgroundColor(Color.rgb(23,15,28));
        shell.addView(createCompanionBar(), new LinearLayout.LayoutParams(-1, -2));
        shell.addView(webView, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(shell);
        loadPairedServer(server);
    }

    private boolean isTrustedOrigin(String origin) {
        try {
            URI current = new URI(preferences.getString(SERVER_URL, ""));
            URI requested = new URI(origin);
            return current.getScheme() != null && current.getScheme().equalsIgnoreCase(requested.getScheme())
                    && current.getHost() != null && current.getHost().equalsIgnoreCase(requested.getHost())
                    && effectivePort(current) == effectivePort(requested);
        } catch (Exception e) { return false; }
    }

    private int effectivePort(URI uri) {
        if (uri.getPort() >= 0) return uri.getPort();
        if ("http".equalsIgnoreCase(uri.getScheme())) return 80;
        if ("https".equalsIgnoreCase(uri.getScheme())) return 443;
        return -1;
    }
    private void startDictation() {
        Intent intent=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE,java.util.Locale.getDefault().toLanguageTag());
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS,1);
        intent.putExtra(RecognizerIntent.EXTRA_PROMPT,"Dictate a message for McCode");
        try { startActivityForResult(intent,DICTATION); }
        catch(ActivityNotFoundException error) {
            finishDictation("");Toast.makeText(this,"Enable a speech recognition service in Android settings, or use your keyboard microphone.",Toast.LENGTH_LONG).show();
        }
    }
    private void finishDictation(String text) {
        if(webView!=null && isTrustedOrigin(webView.getUrl()))webView.evaluateJavascript("window.mcReceiveDictation && window.mcReceiveDictation("+JSONObject.quote(text)+")",null);
    }
    private boolean hasAudioCapture(PermissionRequest request) { for (String resource : request.getResources()) if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) return true; return false; }
    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) { super.onRequestPermissionsResult(code, permissions, results); if (code == MIC_PERMISSION && pendingMicRequest != null) { if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED && isTrustedOrigin(pendingMicRequest.getOrigin().toString())) pendingMicRequest.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE}); else pendingMicRequest.deny(); pendingMicRequest = null; } }
    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) { super.onActivityResult(requestCode, resultCode, data); if(requestCode==DICTATION) { ArrayList<String> words=data==null?null:data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS); finishDictation(resultCode==RESULT_OK && words!=null && !words.isEmpty()?words.get(0):""); return; } if (requestCode != PICK_FILE || pendingFilePicker == null) return; Uri[] result = null; if (resultCode == RESULT_OK && data != null) { if (data.getClipData() != null) { int n = data.getClipData().getItemCount(); result = new Uri[n]; for(int i=0;i<n;i++) result[i]=data.getClipData().getItemAt(i).getUri(); } else if (data.getData() != null) result = new Uri[]{data.getData()}; } pendingFilePicker.onReceiveValue(result); pendingFilePicker = null; }
    @Override protected void onResume() { super.onResume(); if(webView != null) { webView.onResume(); if(isTrustedOrigin(webView.getUrl())) webView.evaluateJavascript("window.mcCrossDeviceSync && window.mcCrossDeviceSync.poll()", null); } }
    @Override protected void onPause() { dismissCompanionMenu(); if(webView != null) webView.onPause(); super.onPause(); }
    @Override protected void onDestroy() { dismissCompanionMenu(); super.onDestroy(); }
    @Override public void onBackPressed() { if (companionMenu != null && companionMenu.isShowing()) dismissCompanionMenu(); else if (webView != null && webView.canGoBack()) webView.goBack(); else super.onBackPressed(); }
}
