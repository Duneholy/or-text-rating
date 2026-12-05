import AppKit
import WebKit

final class RatingApp: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private let web = WKWebView()
    private let status = NSTextField(labelWithString: "")
    private let refresh = NSButton(title: "Refresh", target: nil, action: nil)
    private var window: NSWindow?

    func applicationDidFinishLaunching(_ notification: Notification) {
        if let iconURL = Bundle.main.url(forResource: "ORRating", withExtension: "icns"),
           let icon = NSImage(contentsOf: iconURL) {
            NSApp.applicationIconImage = icon
        }

        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1240, height: 850),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "OR Rating"
        window.appearance = NSAppearance(named: .darkAqua)
        window.minSize = NSSize(width: 720, height: 420)
        window.center()

        let controls = NSStackView(views: [status, refresh])
        controls.orientation = .horizontal
        controls.alignment = .centerY
        controls.edgeInsets = NSEdgeInsets(top: 5, left: 12, bottom: 5, right: 12)
        refresh.target = self
        refresh.action = #selector(refreshRanking)
        refresh.keyEquivalent = "r"
        refresh.keyEquivalentModifierMask = .command
        let accessory = NSTitlebarAccessoryViewController()
        accessory.view = controls
        accessory.layoutAttribute = .right
        window.addTitlebarAccessoryViewController(accessory)
        web.navigationDelegate = self
        window.contentView = web
        self.window = window
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        web.loadHTMLString("""
            <!doctype html><html lang="en"><meta charset="utf-8">
            <meta name="color-scheme" content="dark">
            <body style="background:#0b0d10;color:#e6edf3;font:16px system-ui;padding:32px">
            Loading the OpenRouter ranking…
            </body></html>
            """, baseURL: nil)
        refreshRanking()
    }

    @objc private func refreshRanking() {
        refresh.isEnabled = false
        status.stringValue = "Updating…"
        DispatchQueue.global(qos: .userInitiated).async {
            let result = Result { try Self.generatePage() }
            DispatchQueue.main.async {
                self.refresh.isEnabled = true
                switch result {
                case .success(let url):
                    self.status.stringValue = ""
                    self.web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
                case .failure(let error):
                    self.status.stringValue = "Update failed"
                    let alert = NSAlert(error: error)
                    if let window = self.window {
                        alert.beginSheetModal(for: window)
                    }
                }
            }
        }
    }

    private static func generatePage() throws -> URL {
        let support = try FileManager.default.url(
            for: .applicationSupportDirectory, in: .userDomainMask,
            appropriateFor: nil, create: true
        ).appendingPathComponent("OR Rating", isDirectory: true)
        try FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        let page = support.appendingPathComponent("ranking.html")

        guard let script = Bundle.main.url(forResource: "rating", withExtension: "py") else {
            throw NSError(domain: "OR Rating", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "The bundled rating script is missing."
            ])
        }

        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        var environment = ProcessInfo.processInfo.environment
        environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:" + (environment["PATH"] ?? "")
        process.environment = environment
        process.arguments = ["python3", script.path, "--output", page.path]
        let log = Pipe()
        process.standardOutput = log
        process.standardError = log
        try process.run()
        let data = log.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            let details = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            throw NSError(domain: "OR Rating", code: Int(process.terminationStatus), userInfo: [
                NSLocalizedDescriptionKey: "Could not update the OpenRouter ranking.",
                NSLocalizedRecoverySuggestionErrorKey: details
            ])
        }
        return page
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.navigationType == .linkActivated, let url = action.request.url, url.scheme == "https" {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
let delegate = RatingApp()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
