import Foundation
import Observation

/// Keeps items in one JSON file. A file it cannot read is never overwritten.
@MainActor
@Observable
public final class ItemStore {
    public enum Problem: Equatable, Sendable {
        case unreadable
        case notSaved
    }

    public private(set) var items: [Item]
    public private(set) var problem: Problem?
    private let fileURL: URL?

    public nonisolated static var defaultFileURL: URL {
        URL.applicationSupportDirectory.appending(path: "items.json")
    }

    public init(fileURL: URL) {
        self.fileURL = fileURL
        items = []
        guard FileManager.default.fileExists(atPath: fileURL.path) else { return }
        do {
            items = try JSONDecoder().decode([Item].self, from: Data(contentsOf: fileURL))
        } catch {
            problem = .unreadable
        }
    }

    /// Items that live only in memory.
    public init(sample: [Item]) {
        fileURL = nil
        items = sample
    }

    @discardableResult
    public func add(title: String) -> Bool {
        let title = title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty else { return false }
        return change { $0.append(Item(title: title)) }
    }

    public func toggle(_ id: Item.ID) {
        change { items in
            guard let index = items.firstIndex(where: { $0.id == id }) else { return }
            items[index].isDone.toggle()
        }
    }

    public func remove(atOffsets offsets: IndexSet) {
        change { items in
            for index in offsets.sorted(by: >) { items.remove(at: index) }
        }
    }

    /// Applies an edit only if it can also be saved, so the screen never shows something that would be lost.
    @discardableResult
    private func change(_ edit: (inout [Item]) -> Void) -> Bool {
        guard problem != .unreadable else { return false }
        var edited = items
        edit(&edited)
        if let fileURL {
            do {
                try FileManager.default.createDirectory(at: fileURL.deletingLastPathComponent(), withIntermediateDirectories: true)
                try JSONEncoder().encode(edited).write(to: fileURL, options: .atomic)
            } catch {
                problem = .notSaved
                return false
            }
        }
        problem = nil
        items = edited
        return true
    }
}
