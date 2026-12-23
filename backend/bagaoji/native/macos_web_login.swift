import AppKit
import Foundation
import WebKit

final class LoginWindowDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate,
    WKNavigationDelegate, WKUIDelegate
{
    private let loginURL: URL
    private let cookieName: String
    private let windowTitle: String
    private var window: NSWindow?
    private var webView: WKWebView?
    private var timer: Timer?
    private var finished = false

    init(loginURL: URL, cookieName: String, windowTitle: String) {
        self.loginURL = loginURL
        self.cookieName = cookieName
        self.windowTitle = windowTitle
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.defaultWebpagePreferences.allowsContentJavaScript = true

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        self.webView = webView

        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 480, height: 760),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = windowTitle
        window.contentView = webView
        window.delegate = self
        window.center()
        window.makeKeyAndOrderFront(nil)
        self.window = window

        NSApp.activate(ignoringOtherApps: true)
        webView.load(URLRequest(url: loginURL))

        timer = Timer.scheduledTimer(
            timeInterval: 0.8,
            target: self,
            selector: #selector(checkCookies),
            userInfo: nil,
            repeats: true
        )
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func windowWillClose(_ notification: Notification) {
        if !finished {
            fail("window_closed", code: 3)
        }
    }

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if navigationAction.targetFrame == nil, let url = navigationAction.request.url {
            webView.load(URLRequest(url: url))
        }
        return nil
    }

    @objc private func checkCookies() {
        guard let webView = webView else { return }
        webView.configuration.websiteDataStore.httpCookieStore.getAllCookies {
            [weak self] cookies in
            guard let self = self, !self.finished else { return }
            let host = self.loginURL.host?.lowercased() ?? ""
            let applicable = cookies.filter { cookie in
                guard !cookie.value.isEmpty else { return false }
                let domain = cookie.domain.lowercased()
                    .trimmingCharacters(in: CharacterSet(charactersIn: "."))
                return host == domain || host.hasSuffix("." + domain)
            }
            guard applicable.contains(where: { $0.name == self.cookieName }) else {
                return
            }

            DispatchQueue.main.async {
                guard !self.finished else { return }
                self.finished = true
                self.timer?.invalidate()
                let payload: [String: Any] = [
                    "url": self.webView?.url?.absoluteString ?? "",
                    "cookies": applicable.map { cookie in
                        [
                            "name": cookie.name,
                            "value": cookie.value,
                            "domain": cookie.domain,
                            "path": cookie.path,
                            "secure": cookie.isSecure,
                        ] as [String: Any]
                    },
                ]
                do {
                    let data = try JSONSerialization.data(withJSONObject: payload)
                    FileHandle.standardOutput.write(data)
                    FileHandle.standardOutput.write(Data([0x0A]))
                    exit(0)
                } catch {
                    fail("encode_failed", code: 4)
                }
            }
        }
    }
}

func fail(_ message: String, code: Int32) -> Never {
    let data = Data((message + "\n").utf8)
    FileHandle.standardError.write(data)
    exit(code)
}

@main
struct WebLoginMain {
    static func main() {
        let arguments = CommandLine.arguments
        guard arguments.count == 4 else {
            fail("usage: macos_web_login <url> <cookie-name> <window-title>", code: 1)
        }
        guard let url = URL(string: arguments[1]),
              let scheme = url.scheme?.lowercased(),
              scheme == "https"
        else {
            fail("invalid_login_url", code: 1)
        }

        let app = NSApplication.shared
        let delegate = LoginWindowDelegate(
            loginURL: url,
            cookieName: arguments[2],
            windowTitle: arguments[3]
        )
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }
}
