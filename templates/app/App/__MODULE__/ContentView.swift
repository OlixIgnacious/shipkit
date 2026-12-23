import SwiftUI
import __MODULE__Kit

/// A starting point to replace with the approved mock. It shows the pieces every screen needs: an empty state, a way in
/// for App Review, an error the person can understand, and labels for VoiceOver.
struct ContentView: View {
    @Environment(AppModel.self) private var model
    @State private var newTitle = ""

    var body: some View {
        NavigationStack {
            content
                .navigationTitle("__APP_NAME__")
                .safeAreaInset(edge: .top) { banners }
                .safeAreaInset(edge: .bottom) { addField }
        }
    }

    @ViewBuilder private var content: some View {
        if model.store.items.isEmpty {
            ContentUnavailableView {
                Label("Nothing here yet", systemImage: "tray")
            } description: {
                Text("Add your first item below.")
            } actions: {
                Button("Explore with Sample Data") { model.showSample() }
            }
        } else {
            List {
                ForEach(model.store.items) { item in
                    Button {
                        model.store.toggle(item.id)
                    } label: {
                        Label(item.title, systemImage: item.isDone ? "checkmark.circle.fill" : "circle")
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(item.isDone ? .isSelected : [])
                }
                .onDelete { model.store.remove(atOffsets: $0) }
            }
        }
    }

    @ViewBuilder private var banners: some View {
        VStack(spacing: 8) {
            if model.isShowingSample {
                HStack {
                    Text("Sample data. Nothing here is saved.")
                    Spacer()
                    Button("Leave") { model.leaveSample() }
                }
            }
            if model.store.problem != nil {
                Label("Your items could not be read or saved. The file was left as it was.", systemImage: "exclamationmark.triangle")
            }
        }
        .font(.callout)
        .padding(.horizontal)
    }

    private var addField: some View {
        HStack {
            TextField("New item", text: $newTitle)
                .textFieldStyle(.roundedBorder)
                .onSubmit(add)
            Button("Add", action: add)
                .disabled(newTitle.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
        }
        .padding()
        .background(.bar)
    }

    private func add() {
        if model.store.add(title: newTitle) { newTitle = "" }
    }
}

#Preview("Sample data") {
    let model = AppModel(personal: ItemStore(sample: []))
    model.showSample()
    return ContentView().environment(model)
}

#Preview("Empty") {
    ContentView().environment(AppModel(personal: ItemStore(sample: [])))
}
