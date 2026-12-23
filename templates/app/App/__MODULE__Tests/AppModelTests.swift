import Testing
import __MODULE__Kit
@testable import __MODULE__

@MainActor
struct AppModelTests {
    @Test func sampleDataNeverTouchesThePersonsItems() {
        let personal = ItemStore(sample: [Item(title: "Mine")])
        let model = AppModel(personal: personal)
        model.showSample()
        #expect(model.isShowingSample)
        #expect(!model.store.items.isEmpty)
        model.store.add(title: "Scratch")
        model.leaveSample()
        #expect(model.store.items.map(\.title) == ["Mine"])
    }
}
