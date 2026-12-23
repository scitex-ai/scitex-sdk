package ai.scitex.shell

import android.content.ContentValues
import android.content.Context
import android.provider.MediaStore
import android.webkit.CookieManager
import android.webkit.URLUtil
import java.net.URL
import javax.net.ssl.HttpsURLConnection

/**
 * Saves a file of the web app to the Downloads folder.
 *
 * The system's DownloadManager is not used because it repeats the Cookie
 * header after a redirect to another host, and so gives the user's session
 * away. Here every host gets only its own cookies. Call from a worker thread.
 */
fun saveToDownloads(context: Context, address: String, userAgent: String) {
    val connection = open(URL(address), userAgent)
    val name = URLUtil.guessFileName(
        connection.url.toString(), connection.getHeaderField("Content-Disposition"), connection.contentType,
    )
    val files = context.contentResolver
    val entry = ContentValues().apply {
        put(MediaStore.Downloads.DISPLAY_NAME, name)
        put(MediaStore.Downloads.IS_PENDING, 1)
    }
    val file = checkNotNull(files.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, entry))
    try {
        connection.inputStream.use { from ->
            checkNotNull(files.openOutputStream(file)).use { to -> from.copyTo(to) }
        }
        files.update(file, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
    } catch (error: Exception) {
        files.delete(file, null, null)
        throw error
    } finally {
        connection.disconnect()
    }
}

private fun open(start: URL, userAgent: String): HttpsURLConnection {
    var url = start
    repeat(6) {
        // The cast refuses anything but https, also after a redirect.
        val connection = url.openConnection() as HttpsURLConnection
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 30_000
        connection.readTimeout = 60_000
        connection.setRequestProperty("User-Agent", userAgent)
        CookieManager.getInstance().getCookie(url.toString())?.let { connection.setRequestProperty("Cookie", it) }
        when (val status = connection.responseCode) {
            200 -> return connection
            301, 302, 303, 307, 308 -> url = URL(url, connection.getHeaderField("Location"))
            else -> error("HTTP $status")
        }
        connection.disconnect()
    }
    error("too many redirects")
}
