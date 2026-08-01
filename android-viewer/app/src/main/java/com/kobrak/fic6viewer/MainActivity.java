package com.kobrak.fic6viewer;

import android.app.Activity;
import android.annotation.SuppressLint;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Build;
import android.provider.OpenableColumns;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.channels.FileChannel;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

@SuppressLint("SetJavaScriptEnabled")
public final class MainActivity extends Activity {
    private static final int OPEN_FILES = 6201;
    private static final long MAX_FILE_BYTES = 96L * 1024L * 1024L;
    private static final long MAX_IMPORT_BYTES = 192L * 1024L * 1024L;
    private static final int MAX_ZIP_ENTRIES = 80;
    private static final int MAX_CHUNK_BYTES = 512 * 1024;

    private final LinkedHashMap<String, ImportFile> files = new LinkedHashMap<>();
    private WebView webView;
    private long importedBytes;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.rgb(7, 16, 25));
        getWindow().setNavigationBarColor(Color.rgb(7, 16, 25));

        webView = new WebView(this);
        setContentView(webView);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(false);
        settings.setDatabaseEnabled(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccess(true);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setTextZoom(100);
        webView.addJavascriptInterface(new ViewerBridge(), "Fic6Native");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri target = request.getUrl();
                return !("file".equals(target.getScheme())
                        && target.toString().startsWith("file:///android_asset/"));
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                notifyWebView();
            }
        });
        webView.loadUrl("file:///android_asset/index.html");
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
        acceptLaunchIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        acceptLaunchIntent(intent);
    }

    @Override
    @SuppressLint("GestureBackNavigation")
    public void onBackPressed() {
        handleBack();
    }

    private void handleBack() {
        webView.evaluateJavascript(
                "window.FIC6Viewer && window.FIC6Viewer.back()", value -> {
                    if (!"true".equals(value)) {
                        finish();
                    }
                });
    }

    private void openPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                "text/plain", "text/csv", "text/tab-separated-values",
                "application/json", "application/zip", "application/x-zip-compressed"
        });
        startActivityForResult(intent, OPEN_FILES);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != OPEN_FILES || resultCode != RESULT_OK || data == null) return;
        ArrayList<Uri> uris = new ArrayList<>();
        ClipData clips = data.getClipData();
        if (clips != null) {
            for (int i = 0; i < clips.getItemCount(); i++) uris.add(clips.getItemAt(i).getUri());
        } else if (data.getData() != null) {
            uris.add(data.getData());
        }
        importUris(uris);
    }

    private void acceptLaunchIntent(Intent intent) {
        if (intent == null || intent.getData() == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action)) {
            ArrayList<Uri> uris = new ArrayList<>();
            uris.add(intent.getData());
            importUris(uris);
        }
    }

    private void importUris(ArrayList<Uri> uris) {
        int accepted = 0;
        ArrayList<String> warnings = new ArrayList<>();
        for (Uri uri : uris) {
            try {
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (Exception ignored) { }
            try {
                accepted += importUri(uri, warnings);
            } catch (Exception error) {
                warnings.add(displayName(uri) + ": " + safeMessage(error));
            }
        }
        notifyWebView();
        String message = accepted + (accepted == 1 ? " file ready" : " files ready");
        if (!warnings.isEmpty()) message += "; " + warnings.get(0);
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private int importUri(Uri uri, ArrayList<String> warnings) throws IOException {
        String name = displayName(uri);
        long size = contentSize(uri);
        String lower = name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".zip")) return importZip(uri, warnings);
        if (!isSupportedName(lower)) throw new IOException("unsupported file type");
        if (size > MAX_FILE_BYTES) throw new IOException("file exceeds 96 MB mobile limit");
        if (size < 0) {
            String itemId = id();
            File cached = new File(getCacheDir(), "fic6_" + itemId + ".dat");
            try (InputStream source = getContentResolver().openInputStream(uri)) {
                if (source == null) throw new IOException("document is no longer available");
                size = copyLimited(source, cached, MAX_FILE_BYTES);
            }
            if (importedBytes + size > MAX_IMPORT_BYTES) {
                cached.delete();
                throw new IOException("selection exceeds 192 MB mobile limit");
            }
            ImportFile item = ImportFile.forCache(itemId, name, size, cached);
            files.put(item.id, item);
            importedBytes += size;
            return 1;
        }
        if (size >= 0 && importedBytes + size > MAX_IMPORT_BYTES) {
            throw new IOException("selection exceeds 192 MB mobile limit");
        }
        ImportFile item = ImportFile.forUri(id(), name, size, uri);
        files.put(item.id, item);
        importedBytes += Math.max(0, size);
        return 1;
    }

    private int importZip(Uri uri, ArrayList<String> warnings) throws IOException {
        int accepted = 0;
        int visited = 0;
        ContentResolver resolver = getContentResolver();
        try (InputStream source = resolver.openInputStream(uri);
             ZipInputStream zip = new ZipInputStream(source)) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if (++visited > MAX_ZIP_ENTRIES) throw new IOException("ZIP contains too many entries");
                if (entry.isDirectory()) continue;
                String name = leafName(entry.getName());
                if (!isSupportedName(name.toLowerCase(Locale.ROOT))) continue;
                if (entry.getSize() > MAX_FILE_BYTES) {
                    warnings.add(name + " skipped: exceeds 96 MB");
                    continue;
                }
                String itemId = id();
                File cached = new File(getCacheDir(), "fic6_" + itemId + ".dat");
                long written = copyLimited(zip, cached, MAX_FILE_BYTES);
                if (importedBytes + written > MAX_IMPORT_BYTES) {
                    cached.delete();
                    throw new IOException("ZIP exceeds 192 MB mobile limit");
                }
                ImportFile item = ImportFile.forCache(itemId, name, written, cached);
                files.put(item.id, item);
                importedBytes += written;
                accepted++;
                zip.closeEntry();
            }
        }
        if (accepted == 0) throw new IOException("ZIP has no supported logs or reports");
        return accepted;
    }

    private long copyLimited(InputStream source, File target, long limit) throws IOException {
        byte[] buffer = new byte[64 * 1024];
        long total = 0;
        try (FileOutputStream output = new FileOutputStream(target)) {
            int read;
            while ((read = source.read(buffer)) != -1) {
                total += read;
                if (total > limit) throw new IOException("expanded ZIP entry exceeds 96 MB");
                output.write(buffer, 0, read);
            }
        } catch (IOException error) {
            target.delete();
            throw error;
        }
        return total;
    }

    private String manifestJson() {
        JSONArray list = new JSONArray();
        for (ImportFile item : files.values()) {
            JSONObject json = new JSONObject();
            try {
                json.put("id", item.id);
                json.put("name", item.name);
                json.put("size", item.size);
                json.put("kind", classifyName(item.name));
            } catch (JSONException ignored) { }
            list.put(json);
        }
        return list.toString();
    }

    private void notifyWebView() {
        if (webView == null) return;
        String encoded = JSONObject.quote(manifestJson());
        webView.post(() -> webView.evaluateJavascript(
                "window.FIC6Viewer && window.FIC6Viewer.onNativeFilesChanged(" + encoded + ")", null));
    }

    private byte[] readChunk(ImportFile item, long offset, int requested) throws IOException {
        int length = Math.min(Math.max(requested, 1), MAX_CHUNK_BYTES);
        if (offset < 0 || (item.size >= 0 && offset >= item.size)) return new byte[0];
        InputStream stream;
        if (item.cached != null) {
            stream = new FileInputStream(item.cached);
        } else {
            stream = getContentResolver().openInputStream(item.uri);
        }
        if (stream == null) throw new IOException("document is no longer available");
        try (InputStream input = stream) {
            seek(input, offset);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream(length);
            byte[] buffer = new byte[Math.min(length, 64 * 1024)];
            int remaining = length;
            while (remaining > 0) {
                int count = input.read(buffer, 0, Math.min(buffer.length, remaining));
                if (count < 0) break;
                bytes.write(buffer, 0, count);
                remaining -= count;
            }
            return bytes.toByteArray();
        }
    }

    private void seek(InputStream input, long offset) throws IOException {
        if (offset == 0) return;
        if (input instanceof FileInputStream) {
            FileChannel channel = ((FileInputStream) input).getChannel();
            try {
                channel.position(offset);
                return;
            } catch (IOException ignored) { }
        }
        long remaining = offset;
        while (remaining > 0) {
            long skipped = input.skip(remaining);
            if (skipped > 0) remaining -= skipped;
            else if (input.read() == -1) break;
            else remaining--;
        }
    }

    private String displayName(Uri uri) {
        try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (column >= 0) return cursor.getString(column);
            }
        } catch (Exception ignored) { }
        String segment = uri.getLastPathSegment();
        return segment == null ? "selected_file" : leafName(segment);
    }

    private long contentSize(Uri uri) {
        try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int column = cursor.getColumnIndex(OpenableColumns.SIZE);
                if (column >= 0 && !cursor.isNull(column)) return cursor.getLong(column);
            }
        } catch (Exception ignored) { }
        return -1;
    }

    private static boolean isSupportedName(String name) {
        return name.endsWith(".csv") || name.endsWith(".txt") || name.endsWith(".tsv")
                || name.endsWith(".md") || name.endsWith(".json");
    }

    private static String classifyName(String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        if (lower.equals("fused_native_rate.csv")) return "fused";
        if (lower.startsWith("tracklog-") && lower.endsWith(".csv")) return "torque";
        if (lower.startsWith("log ") && lower.endsWith(".txt")) return "fic6";
        if (lower.endsWith(".md") || lower.endsWith(".json")) return "report";
        if (lower.contains("cells") || lower.contains("events") || lower.contains("context")) return "analysis";
        return "data";
    }

    private static String leafName(String name) {
        String normalized = name.replace('\\', '/');
        int slash = normalized.lastIndexOf('/');
        return slash >= 0 ? normalized.substring(slash + 1) : normalized;
    }

    private static String safeMessage(Exception error) {
        String message = error.getMessage();
        return message == null || message.isBlank() ? error.getClass().getSimpleName() : message;
    }

    private static String id() {
        return UUID.randomUUID().toString().replace("-", "").substring(0, 12);
    }

    public final class ViewerBridge {
        @JavascriptInterface
        public void openFiles() {
            runOnUiThread(MainActivity.this::openPicker);
        }

        @JavascriptInterface
        public String getManifest() {
            return manifestJson();
        }

        @JavascriptInterface
        public String readChunkBase64(String id, long offset, int length) {
            ImportFile item = files.get(id);
            if (item == null) return "!ERROR!Unknown file";
            try {
                return Base64.encodeToString(readChunk(item, offset, length), Base64.NO_WRAP);
            } catch (Exception error) {
                return "!ERROR!" + safeMessage(error);
            }
        }

        @JavascriptInterface
        public void clearFiles() {
            for (ImportFile item : files.values()) {
                if (item.cached != null) item.cached.delete();
            }
            files.clear();
            importedBytes = 0;
            notifyWebView();
        }
    }

    private static final class ImportFile {
        final String id;
        final String name;
        final long size;
        final Uri uri;
        final File cached;

        private ImportFile(String id, String name, long size, Uri uri, File cached) {
            this.id = id;
            this.name = name;
            this.size = size;
            this.uri = uri;
            this.cached = cached;
        }

        static ImportFile forUri(String id, String name, long size, Uri uri) {
            return new ImportFile(id, name, size, uri, null);
        }

        static ImportFile forCache(String id, String name, long size, File file) {
            return new ImportFile(id, name, size, null, file);
        }
    }
}
