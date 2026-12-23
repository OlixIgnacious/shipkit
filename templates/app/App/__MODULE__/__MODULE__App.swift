import SwiftUI
import __MODULE__Kit

@main
struct __MODULE__App: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(model)
        }
        #if os(macOS)
        .defaultSize(width: 480, height: 600)
        #endif
    }
}
