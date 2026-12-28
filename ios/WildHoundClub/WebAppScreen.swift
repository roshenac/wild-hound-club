import SwiftUI
import WebKit

struct WebAppScreen: View {
    @State private var failedToLoad = false

    var body: some View {
        ZStack {
            WildHoundWebView(onLoadFailure: { failedToLoad = true }, onLoadSuccess: { failedToLoad = false })
                .ignoresSafeArea(edges: .bottom)

            if failedToLoad {
                VStack(spacing: 16) {
                    Image(systemName: "wifi.exclamationmark")
                        .font(.system(size: 36, weight: .medium))
                        .foregroundStyle(Color(red: 0.11, green: 0.21, blue: 0.15))
                    Text("Wild Hound Club couldn’t load")
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(Color(red: 0.11, green: 0.21, blue: 0.15))
                    Text("Check your connection and try again.")
                        .foregroundStyle(.secondary)
                    Button("Try again") {
                        failedToLoad = false
                        NotificationCenter.default.post(name: .wildHoundReload, object: nil)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(Color(red: 0.11, green: 0.21, blue: 0.15))
                }
                .padding(28)
                .multilineTextAlignment(.center)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(red: 0.984, green: 0.973, blue: 0.933))
            }
        }
        .background(Color(red: 0.984, green: 0.973, blue: 0.933))
    }
}

private extension Notification.Name {
    static let wildHoundReload = Notification.Name("wildhound.reload")
}

private struct WildHoundWebView: UIViewRepresentable {
    let onLoadFailure: () -> Void
    let onLoadSuccess: () -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(onLoadFailure: onLoadFailure, onLoadSuccess: onLoadSuccess)
    }

    func makeUIView(context: Context) -> WKWebView {
        let controller = WKUserContentController()
        controller.addScriptMessageHandler(context.coordinator.storeBridge, contentWorld: .page, name: "wildHoundStore")

        let configuration = WKWebViewConfiguration()
        configuration.userContentController = controller
        configuration.websiteDataStore = .default()

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.uiDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        context.coordinator.webView = webView
        context.coordinator.loadClub()
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.onLoadFailure = onLoadFailure
        context.coordinator.onLoadSuccess = onLoadSuccess
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        var onLoadFailure: () -> Void
        var onLoadSuccess: () -> Void
        weak var webView: WKWebView?
        let storeBridge = WildHoundStoreBridge()

        init(onLoadFailure: @escaping () -> Void, onLoadSuccess: @escaping () -> Void) {
            self.onLoadFailure = onLoadFailure
            self.onLoadSuccess = onLoadSuccess
            super.init()
            NotificationCenter.default.addObserver(self, selector: #selector(reloadClub), name: .wildHoundReload, object: nil)
        }

        deinit {
            NotificationCenter.default.removeObserver(self)
        }

        func loadClub() {
            guard let url = URL(string: "https://wildhound.club") else { return }
            webView?.load(URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 30))
        }

        @objc func reloadClub() {
            loadClub()
        }

        nonisolated func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            Task { @MainActor [weak self] in self?.onLoadSuccess() }
        }

        nonisolated func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            Task { @MainActor [weak self] in self?.onLoadFailure() }
        }

        nonisolated func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            Task { @MainActor [weak self] in self?.onLoadFailure() }
        }

        nonisolated func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = navigationAction.request.url else {
                decisionHandler(.cancel)
                return
            }
            if url.scheme == "https" && ["wildhound.club", "www.wildhound.club", "auth.wildhound.club"].contains(url.host ?? "") {
                decisionHandler(.allow)
                return
            }
            if navigationAction.navigationType == .linkActivated {
                Task { @MainActor in UIApplication.shared.open(url) }
            }
            decisionHandler(.cancel)
        }

        nonisolated func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            guard navigationAction.targetFrame == nil, let url = navigationAction.request.url else { return nil }
            if ["wildhound.club", "www.wildhound.club", "auth.wildhound.club"].contains(url.host ?? "") {
                let request = navigationAction.request
                Task { @MainActor in webView.load(request) }
            } else {
                Task { @MainActor in UIApplication.shared.open(url) }
            }
            return nil
        }
    }
}
