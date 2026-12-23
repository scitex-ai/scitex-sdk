package ai.scitex.shell

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsetsController
import android.webkit.CookieManager
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import kotlin.concurrent.thread

/**
 * The web app in a native frame. The pages themselves are never changed.
 *
 * PUSH: register for notifications in [onCreate] and hand the device token to
 * the web app's own API. Nothing is registered today.
 * SHARE: a share button belongs in this activity, with
 * `Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, web.url)`.
 */
class MainActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var frame: View
    private lateinit var offline: View
    private lateinit var home: Uri
    private var failed = false
    private var fileAnswer: ValueCallback<Array<Uri>>? = null
    private var permissionAnswer: ((Boolean) -> Unit)? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(saved: Bundle?) {
        super.onCreate(saved)
        setContentView(R.layout.shell)
        home = Uri.parse(getString(R.string.shell_url))
        web = findViewById(R.id.web)
        frame = findViewById(R.id.frame)
        offline = findViewById(R.id.offline)
        paintFrame(getColor(R.color.empty_page))
        findViewById<Button>(R.id.retry).apply {
            setTextColor(if (isDark(getColor(R.color.accent))) Color.WHITE else Color.BLACK)
            setOnClickListener { web.reload() }
        }

        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setGeolocationEnabled("location" in allowed())
        }
        web.webViewClient = Pages()
        web.webChromeClient = Chrome()
        web.setDownloadListener { url, agent, _, _, _ -> download(url, agent) }
        // A page can change its theme without loading anything: look again after a touch.
        web.setOnTouchListener { _, event ->
            if (event.action == MotionEvent.ACTION_UP) web.postDelayed(::followPageTheme, 400)
            false
        }
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, ::goBack)
        }
        if (saved == null || web.restoreState(saved) == null) web.loadUrl(home.toString())
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        web.saveState(state)
    }

    override fun onStop() {
        super.onStop()
        CookieManager.getInstance().flush()
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    @Deprecated("Used before Android 13")
    override fun onBackPressed() = goBack()

    private fun goBack() {
        if (web.canGoBack()) web.goBack() else finish()
    }

    // Where a link opens

    /** Only the app's own https host stays inside the shell. */
    private fun isInside(url: Uri) = url.scheme.equals("https", ignoreCase = true) &&
        url.host.equals(home.host, ignoreCase = true) &&
        port(url) == port(home)

    private fun port(url: Uri) = if (url.port == -1) 443 else url.port

    private fun openOutside(url: Uri) {
        if (url.scheme?.lowercase() !in setOf("https", "http", "mailto", "tel")) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            // No app on this phone opens such a link.
        }
    }

    private inner class Pages : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (!request.isForMainFrame || isInside(request.url)) return false
            openOutside(request.url)
            return true
        }

        override fun onPageStarted(view: WebView, url: String, icon: Bitmap?) {
            failed = false
            // A form that posts to another site does not pass shouldOverrideUrlLoading.
            if (url != "about:blank" && !isInside(Uri.parse(url))) {
                view.stopLoading()
                openOutside(Uri.parse(url))
            }
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (!request.isForMainFrame) return
            failed = true
            offline.background = frame.background
            offline.visibility = View.VISIBLE
        }

        override fun onPageFinished(view: WebView, url: String) {
            if (failed) return
            offline.visibility = View.GONE
            followPageTheme()
        }

        /** The page's process ended (memory, crash): start over instead of closing the app. */
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            recreate()
            return true
        }
    }

    // Theme: the frame takes the page's background; the page is told nothing.

    private fun followPageTheme() = web.evaluateJavascript(PAGE_BACKGROUND) { answer ->
        val rgb = Regex("""rgb\((\d+), (\d+), (\d+)\)""").find(answer ?: "")?.groupValues?.drop(1)
            ?.map { it.toInt().coerceIn(0, 255) } ?: return@evaluateJavascript
        paintFrame(Color.rgb(rgb[0], rgb[1], rgb[2]))
    }

    private fun paintFrame(color: Int) {
        val text = if (isDark(color)) Color.WHITE else Color.BLACK
        frame.setBackgroundColor(color)
        window.statusBarColor = color
        window.navigationBarColor = color
        for (id in intArrayOf(R.id.offline_title, R.id.offline_message)) findViewById<TextView>(id).setTextColor(text)
        val darkIcons = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or
            WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
        window.insetsController?.setSystemBarsAppearance(if (isDark(color)) 0 else darkIcons, darkIcons)
    }

    private fun isDark(color: Int) =
        0.299 * Color.red(color) + 0.587 * Color.green(color) + 0.114 * Color.blue(color) < 128

    // Files

    private fun download(url: String, agent: String) {
        val address = Uri.parse(url)
        if (!isInside(address)) {
            // Not the app's host, or a file the page made itself (blob:, data:), which a WebView cannot hand over.
            if (address.scheme == "blob" || address.scheme == "data") say(R.string.download_failed) else openOutside(address)
            return
        }
        say(R.string.download_started)
        thread {
            val saved = runCatching { saveToDownloads(applicationContext, url, agent) }.isSuccess
            runOnUiThread { say(if (saved) R.string.download_done else R.string.download_failed) }
        }
    }

    private fun say(message: Int) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()

    @Deprecated("The platform's own way without AndroidX")
    override fun onActivityResult(request: Int, result: Int, data: Intent?) {
        super.onActivityResult(request, result, data)
        if (request != CHOOSE_FILE) return
        val clip = data?.clipData
        val files = when {
            result != RESULT_OK -> null
            clip != null -> Array(clip.itemCount) { clip.getItemAt(it).uri }
            else -> data?.data?.let { arrayOf(it) }
        }
        fileAnswer?.onReceiveValue(files)
        fileAnswer = null
    }

    // Camera, microphone, location: refused unless the app's config asks for them.

    private fun allowed() = resources.getStringArray(R.array.shell_permissions).toSet()

    private fun ask(names: Set<String>, answer: (Boolean) -> Unit) {
        if (names.isEmpty() || !allowed().containsAll(names)) return answer(false)
        val needed = names.map(SYSTEM_PERMISSION::getValue)
        if (needed.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }) return answer(true)
        permissionAnswer?.invoke(false)
        permissionAnswer = answer
        requestPermissions(needed.toTypedArray(), ASK_PERMISSION)
    }

    override fun onRequestPermissionsResult(request: Int, names: Array<String>, results: IntArray) {
        super.onRequestPermissionsResult(request, names, results)
        permissionAnswer?.invoke(results.isNotEmpty() && results.all { it == PackageManager.PERMISSION_GRANTED })
        permissionAnswer = null
    }

    private inner class Chrome : WebChromeClient() {
        override fun onProgressChanged(view: WebView, percent: Int) {
            findViewById<ProgressBar>(R.id.progress).apply {
                progress = percent
                visibility = if (percent < 100) View.VISIBLE else View.GONE
            }
        }

        override fun onShowFileChooser(view: WebView, answer: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            fileAnswer?.onReceiveValue(null)
            fileAnswer = answer
            val types = params.acceptTypes.filter { it.isNotBlank() }
            val choose = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
            // Endings like ".csv" have no reliable type on Android, so then every file is offered.
            if (types.isNotEmpty() && types.all { "/" in it }) choose.putExtra(Intent.EXTRA_MIME_TYPES, types.toTypedArray())
            return try {
                @Suppress("DEPRECATION")
                startActivityForResult(choose, CHOOSE_FILE)
                true
            } catch (_: ActivityNotFoundException) {
                fileAnswer = null
                false
            }
        }

        override fun onPermissionRequest(request: PermissionRequest) {
            val names = request.resources.map { WEB_PERMISSION[it] ?: "not supported" }.toSet()
            if (!isInside(request.origin)) return request.deny()
            ask(names) { granted -> if (granted) request.grant(request.resources) else request.deny() }
        }

        override fun onGeolocationPermissionsShowPrompt(origin: String, answer: GeolocationPermissions.Callback) {
            if (!isInside(Uri.parse(origin))) return answer.invoke(origin, false, false)
            ask(setOf("location")) { granted -> answer.invoke(origin, granted, false) }
        }
    }

    private companion object {
        const val CHOOSE_FILE = 1
        const val ASK_PERMISSION = 2
        val WEB_PERMISSION = mapOf(
            PermissionRequest.RESOURCE_VIDEO_CAPTURE to "camera",
            PermissionRequest.RESOURCE_AUDIO_CAPTURE to "microphone",
        )
        val SYSTEM_PERMISSION = mapOf(
            "camera" to Manifest.permission.CAMERA,
            "microphone" to Manifest.permission.RECORD_AUDIO,
            "location" to Manifest.permission.ACCESS_COARSE_LOCATION,
        )
        const val PAGE_BACKGROUND = """(function () {
            for (var part of [document.body, document.documentElement]) {
                var color = part ? getComputedStyle(part).backgroundColor : '';
                if (/^rgb\(/.test(color)) return color;
            }
            return 'rgb(255, 255, 255)';
        })()"""
    }
}
