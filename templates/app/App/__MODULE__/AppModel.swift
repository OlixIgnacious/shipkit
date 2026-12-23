import Foundation
import Observation
import __MODULE__Kit

/// Holds the store on screen: the person's own, or invented sample data.
///
/// Sample data lets App Review, screenshots and curious people see every screen without real data. It is switched on
/// inside the app, not by a launch argument, because a sandboxed Mac app opened normally does not receive those.
@MainActor
@Observable
final class AppModel {
    private(set) var store: ItemStore
    private(set) var isShowingSample = false
    private let personal: ItemStore

    init(personal: ItemStore = ItemStore(fileURL: ItemStore.defaultFileURL)) {
        self.personal = personal
        store = personal
    }

    func showSample() {
        store = ItemStore(sample: SampleData.items)
        isShowingSample = true
    }

    func leaveSample() {
        store = personal
        isShowingSample = false
    }
}
