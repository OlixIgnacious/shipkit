import Foundation
import Testing
@testable import __MODULE__Kit

@MainActor
struct ItemStoreTests {
    private let file = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString).appending(path: "items.json")

    @Test func savesAndLoads() {
        let store = ItemStore(fileURL: file)
        #expect(store.add(title: "  One "))
        store.toggle(store.items[0].id)
        let again = ItemStore(fileURL: file)
        #expect(again.items == store.items)
        #expect(again.items.map(\.title) == ["One"])
        #expect(again.items[0].isDone)
    }

    @Test func ignoresBlankTitles() {
        let store = ItemStore(sample: [])
        #expect(!store.add(title: " \n"))
        #expect(store.items.isEmpty)
    }

    @Test func removesTheRightItems() {
        let store = ItemStore(sample: ["a", "b", "c"].map { Item(title: $0) })
        store.remove(atOffsets: [0, 2])
        #expect(store.items.map(\.title) == ["b"])
    }

    @Test func neverOverwritesAFileItCannotRead() throws {
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data("not json".utf8).write(to: file)
        let store = ItemStore(fileURL: file)
        #expect(store.problem == .unreadable)
        #expect(!store.add(title: "x"))
        #expect(try Data(contentsOf: file) == Data("not json".utf8))
    }

    @Test func aFailedSaveIsReportedAndNotShown() {
        let store = ItemStore(fileURL: URL(filePath: "/dev/null/items.json"))
        #expect(!store.add(title: "x"))
        #expect(store.items.isEmpty)
        #expect(store.problem == .notSaved)
    }
}
