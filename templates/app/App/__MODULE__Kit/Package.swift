// swift-tools-version: 6.0
import PackageDescription

// Everything that can be tested without the app: rules, storage, parsing. `swift test` runs it in seconds.
let package = Package(
    name: "__MODULE__Kit",
    platforms: [.iOS(.v18), .macOS(.v15)],
    products: [.library(name: "__MODULE__Kit", targets: ["__MODULE__Kit"])],
    targets: [
        .target(name: "__MODULE__Kit"),
        .testTarget(name: "__MODULE__KitTests", dependencies: ["__MODULE__Kit"]),
    ]
)
