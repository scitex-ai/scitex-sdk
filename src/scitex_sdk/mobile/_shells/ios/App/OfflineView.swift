import UIKit

/// Shown when a page cannot be loaded.
final class OfflineView: UIView {
    init(retry: @escaping () -> Void) {
        super.init(frame: .zero)
        let icon = UIImageView(image: UIImage(systemName: "wifi.slash"))
        icon.tintColor = .secondaryLabel
        icon.preferredSymbolConfiguration = .init(pointSize: 44)

        var style = UIButton.Configuration.filled()
        style.title = text("offline.retry")
        style.buttonSize = .large
        let accent = UIColor(named: "AccentColor") ?? .systemBlue
        style.baseForegroundColor = accent.isDark(in: traitCollection) ? .white : .black
        let button = UIButton(configuration: style, primaryAction: UIAction { _ in retry() })

        let message = label("offline.message", .body)
        let stack = UIStackView(arrangedSubviews: [icon, label("offline.title", .title2), message, button])
        stack.axis = .vertical
        stack.alignment = .center
        stack.spacing = 16
        stack.setCustomSpacing(28, after: message)
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.centerYAnchor.constraint(equalTo: centerYAnchor),
            stack.centerXAnchor.constraint(equalTo: centerXAnchor),
            stack.widthAnchor.constraint(lessThanOrEqualToConstant: 340),
            stack.leadingAnchor.constraint(greaterThanOrEqualTo: leadingAnchor, constant: 24),
        ])
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private func label(_ key: String, _ font: UIFont.TextStyle) -> UILabel {
        let label = UILabel()
        label.text = text(key)
        label.font = .preferredFont(forTextStyle: font)
        label.adjustsFontForContentSizeCategory = true
        label.numberOfLines = 0
        label.textAlignment = .center
        return label
    }
}
