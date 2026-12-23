import UIKit
import WebKit

/// The web app in a native frame.
///
/// SHARE: a share button belongs in this controller, with
/// `UIActivityViewController(activityItems: [web.url as Any], ...)`.
final class WebViewController: UIViewController {
    let web: WKWebView
    private let progress = UIProgressView(progressViewStyle: .bar)
    private lazy var offline = OfflineView { [weak self] in self?.retry() }
    private var failedURL: URL?
    private var pageShown = false
    private var watches: [NSKeyValueObservation] = []
    private var downloads: [ObjectIdentifier: URL] = [:]

    init(configuration: WKWebViewConfiguration = WKWebViewConfiguration()) {
        configuration.allowsInlineMediaPlayback = true
        if !Shell.permissions.contains("location") {
            configuration.userContentController.addUserScript(
                WKUserScript(source: Self.refuseLocation, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        }
        web = WKWebView(frame: .zero, configuration: configuration)
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// Without a location text in Info.plist, iOS never answers a page that asks. This says no at once.
    private static let refuseLocation = """
        navigator.geolocation.getCurrentPosition = navigator.geolocation.watchPosition = function (_, refused) {
            if (refused) setTimeout(refused, 0, {code: 1, message: "Location is not available", PERMISSION_DENIED: 1});
            return 0;
        };
        """

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        #if DEBUG
        web.isInspectable = true
        #endif
        offline.isHidden = true
        let safe = view.safeAreaLayoutGuide
        for part in [web, offline, progress] {
            part.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(part)
            NSLayoutConstraint.activate([
                part.topAnchor.constraint(equalTo: safe.topAnchor),
                part.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
                part.trailingAnchor.constraint(equalTo: safe.trailingAnchor),
            ])
            // To the very bottom: WebKit itself keeps the page clear of the home indicator.
            if part !== progress { part.bottomAnchor.constraint(equalTo: view.bottomAnchor).isActive = true }
        }
        watches = [
            web.observe(\.estimatedProgress) { [weak self] web, _ in
                self?.progress.progress = Float(web.estimatedProgress)
                self?.progress.isHidden = web.estimatedProgress >= 1
            },
            web.observe(\.underPageBackgroundColor) { [weak self] _, _ in self?.followPageTheme() },
        ]
        web.load(URLRequest(url: Shell.home))
    }

    // MARK: Theme. The frame takes the page's background; the page is told nothing.

    private func followPageTheme() {
        guard pageShown else { return }
        view.backgroundColor = web.underPageBackgroundColor
        setNeedsStatusBarAppearanceUpdate()
    }

    private var isDark: Bool { (view.backgroundColor ?? .systemBackground).isDark(in: traitCollection) }

    override var preferredStatusBarStyle: UIStatusBarStyle { isDark ? .lightContent : .darkContent }

    // MARK: Offline

    private func showOffline(_ error: Error) {
        let error = error as NSError
        // Not failures: a load replaced by another, and a load that became a download.
        if error.domain == NSURLErrorDomain && error.code == NSURLErrorCancelled { return }
        if error.domain == "WebKitErrorDomain" && error.code == 102 { return }
        failedURL = error.userInfo[NSURLErrorFailingURLErrorKey] as? URL
        offline.overrideUserInterfaceStyle = isDark ? .dark : .light
        offline.backgroundColor = view.backgroundColor
        offline.isHidden = false
    }

    private func retry() {
        web.load(URLRequest(url: failedURL ?? web.url ?? Shell.home))
    }

    private func say(
        _ message: String, cancel: (() -> Void)? = nil, input: String? = nil,
        done: @escaping (String?) -> Void = { _ in }
    ) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        if let input { alert.addTextField { $0.text = input } }
        if let cancel { alert.addAction(UIAlertAction(title: text("cancel"), style: .cancel) { _ in cancel() }) }
        alert.addAction(UIAlertAction(title: text("ok"), style: .default) { [weak alert] _ in
            done(alert?.textFields?.first?.text)
        })
        (presentedViewController ?? self).present(alert, animated: true)
    }
}

extension WebViewController: WKNavigationDelegate {
    func webView(
        _ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        let inFrame = action.targetFrame?.isMainFrame == false
        let scheme = url.scheme?.lowercased()
        // A file the page made itself, or a link marked as a download.
        let ownFile = scheme == "blob" && !inFrame
            || action.shouldPerformDownload && (scheme == "blob" || scheme == "data" || Shell.isInside(url))
        if ownFile { return decisionHandler(.download) }
        if inFrame || Shell.isInside(url) || url.absoluteString == "about:blank" { return decisionHandler(.allow) }
        Shell.openOutside(url)
        decisionHandler(.cancel)
    }

    func webView(
        _ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
        decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
    ) {
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        let attachment = disposition.lowercased().hasPrefix("attachment")
        decisionHandler(response.canShowMIMEType && !attachment ? .allow : .download)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        pageShown = true
        offline.isHidden = true
        followPageTheme()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        showOffline(error)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }
}

extension WebViewController: WKUIDelegate {
    /// `target="_blank"` and `window.open` stay in the one view there is.
    func webView(
        _ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
        for action: WKNavigationAction, windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = action.request.url, Shell.isInside(url) { webView.load(action.request) }
        return nil
    }

    func webView(
        _ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
        initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
        decisionHandler: @escaping (WKPermissionDecision) -> Void
    ) {
        let needed: Set<String> = switch type {
        case .camera: ["camera"]
        case .microphone: ["microphone"]
        default: ["camera", "microphone"]
        }
        let own = origin.protocol == "https" && origin.host.lowercased() == Shell.home.host?.lowercased()
        decisionHandler(own && needed.isSubset(of: Shell.permissions) ? .prompt : .deny)
    }

    func webView(
        _ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void
    ) {
        say(message, done: { _ in completionHandler() })
    }

    func webView(
        _ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void
    ) {
        say(message, cancel: { completionHandler(false) }) { _ in completionHandler(true) }
    }

    func webView(
        _ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void
    ) {
        say(prompt, cancel: { completionHandler(nil) }, input: defaultText ?? "") { completionHandler($0) }
    }
}

extension WebViewController: WKDownloadDelegate {
    func download(
        _ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
        completionHandler: @escaping (URL?) -> Void
    ) {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = folder.appendingPathComponent((suggestedFilename as NSString).lastPathComponent)
        downloads[ObjectIdentifier(download)] = file
        completionHandler(file)
    }

    /// The user chooses where the file goes.
    func downloadDidFinish(_ download: WKDownload) {
        guard let file = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
        present(UIDocumentPickerViewController(forExporting: [file], asCopy: true), animated: true)
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloads.removeValue(forKey: ObjectIdentifier(download))
        say(text("download.failed"))
    }
}
