import UIKit

/// What `scitex-sdk mobile create` wrote into Info.plist.
enum Shell {
    static let home = URL(string: Bundle.main.object(forInfoDictionaryKey: "ShellURL") as! String)!
    /// "camera", "microphone", "location": what pages may ask the user for.
    static let permissions = Set(Bundle.main.object(forInfoDictionaryKey: "ShellPermissions") as? [String] ?? [])

    /// Only the app's own https host stays inside the shell.
    static func isInside(_ url: URL) -> Bool {
        url.scheme?.lowercased() == "https"
            && url.host?.lowercased() == home.host?.lowercased()
            && (url.port ?? 443) == (home.port ?? 443)
    }

    static func openOutside(_ url: URL) {
        guard ["https", "http", "mailto", "tel"].contains(url.scheme?.lowercased() ?? "") else { return }
        UIApplication.shared.open(url)
    }
}

func text(_ key: String) -> String { NSLocalizedString(key, comment: "") }

extension UIColor {
    func isDark(in traits: UITraitCollection) -> Bool {
        var red: CGFloat = 1, green: CGFloat = 1, blue: CGFloat = 1
        resolvedColor(with: traits).getRed(&red, green: &green, blue: &blue, alpha: nil)
        return 0.299 * red + 0.587 * green + 0.114 * blue < 0.5
    }
}
