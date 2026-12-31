import SwiftUI
import UniformTypeIdentifiers

@main
struct J72Check: App {
    var body: some Scene {
        WindowGroup { PackageView() }
    }
}

@MainActor
final class Inspector: ObservableObject {
    @Published var profile = "launch104"
    var files: [H4File] { H4Package.inventory(profile) }
    var total: Int64 { files.reduce(Int64(0)) { $0 + $1.length } }
    @Published var selected = false
    @Published var count = 0
    @Published var bytes: Int64 = 0
    @Published var reading = ""
    @Published var result = ""
    @Published var running = false
    @Published var matched = false
    private var worker: Task<Void, Never>?
    private var generation = 0

    func choose() {
        guard !running else { return }
        result = ""
        matched = false
        count = 0
        bytes = 0
        reading = ""
        selected = true
    }

    func open(_ picked: Result<URL, Error>) {
        guard !running else { return }
        guard case .success(let folder) = picked else {
            result = "No folder opened."
            return
        }
        generation += 1
        profile = folder.lastPathComponent == "tablet308" ? "tablet308" : "launch104"
        let id = generation
        running = true
        worker = Task.detached(priority: .userInitiated) { [weak self] in
            guard let model = self else { return }
            do {
                try BundleCheck.verify(folder) { n, size, path in
                    DispatchQueue.main.async {
                        guard model.generation == id, model.running else { return }
                        model.count = n
                        model.bytes = size
                        model.reading = path
                    }
                }
                try Task.checkCancellation()
                await model.finish(id, nil)
            } catch {
                await model.finish(id, error.localizedDescription)
            }
        }
    }

    private func finish(_ id: Int, _ error: String?) {
        guard generation == id else { return }
        running = false
        worker = nil
        reading = ""
        matched = error == nil
        if matched {
            count = files.count
            bytes = total
        }
        result = error ?? "All nine files match the offline Android 16 package (\(profile))."
    }

    func stop() {
        guard running else { return }
        generation += 1
        worker?.cancel()
        worker = nil
        running = false
        reading = ""
        result = "Check canceled. No files were changed."
    }
}

struct PackageView: View {
    @StateObject private var model = Inspector()
    private let tablet = Tablet.current()
    private let teal = Color(red: 0.05, green: 0.66, blue: 0.61)
    private let ink = Color(red: 0.05, green: 0.11, blue: 0.20)
    @Environment(\.scenePhase) private var phase

    var body: some View {
        ZStack {
            Color(uiColor: .systemGroupedBackground).ignoresSafeArea()
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    HStack {
                        Image(systemName: "ipad.gen1").foregroundColor(teal)
                        Text("J72t").font(.headline)
                        Spacer()
                        Text("ANDROID 16   /   H4").font(.caption.monospaced().weight(.bold))
                            .foregroundColor(.secondary)
                    }
                    Text("Image check").font(.largeTitle.bold())
                    VStack(alignment: .leading, spacing: 18) {
                        HStack(alignment: .firstTextBaseline) {
                            Text(model.matched ? "Files verified" : model.running ? "Checking files" : "Offline package")
                                .font(.title2.bold())
                            Spacer()
                            Text("\(model.count) / \(model.files.count)").font(.title3.monospacedDigit())
                        }
                        ProgressView(value: Double(model.bytes), total: Double(model.total))
                            .tint(.mint).accessibilityLabel("Verified package data")
                        if model.running {
                            Text(model.reading).font(.body.monospaced()).lineLimit(2)
                            Text(ByteCountFormatter.string(fromByteCount: model.bytes, countStyle: .file) + " read")
                        } else if !model.result.isEmpty {
                            Text(model.result).accessibilityLabel("Result. " + model.result)
                        } else {
                            Text("Choose the tablet308 or launch104 folder containing trial and pair. Keep its original name. The check reads each file in place and compares it with the expected SHA-256 checksum.")
                        }
                        Button {
                            if model.running { model.stop() } else { model.choose() }
                        } label: {
                            Label(model.running ? "Stop check" : "Choose folder",
                                  systemImage: model.running ? "stop.fill" : "folder")
                                .font(.headline).frame(maxWidth: .infinity, minHeight: 46)
                        }.buttonStyle(.borderedProminent).tint(.mint).foregroundColor(ink)
                    }
                    .foregroundColor(.white).padding(24)
                    .background(RoundedRectangle(cornerRadius: 22).fill(ink))
                    VStack(alignment: .leading, spacing: 14) {
                        Label("Device", systemImage: "cpu").font(.headline)
                        Text("\(tablet.device)  ·  \(tablet.board)").font(.body.monospaced())
                        Text(tablet.matches ? "Cellular iPad 5 board matches the package." :
                             "Board unconfirmed. The target is iPad6,12 with the J72tAP board.")
                            .foregroundColor(.secondary)
                        Divider()
                        Label("Boot unavailable", systemImage: "info.circle").font(.headline)
                        Text("This package is for offline testing. The iPadOS handoff is unavailable and recovery on this iPad is unverified. This app cannot start another OS.")
                            .foregroundColor(.secondary)
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(22)
                        .background(RoundedRectangle(cornerRadius: 20).fill(Color(uiColor: .secondarySystemGroupedBackground)))
                    DisclosureGroup("Expected files") {
                        ForEach(model.files, id: \.path) { item in
                            HStack {
                                Text(item.path).font(.footnote.monospaced())
                                Spacer()
                                Text(ByteCountFormatter.string(fromByteCount: item.length, countStyle: .file))
                                    .font(.caption).foregroundColor(.secondary)
                            }.padding(.vertical, 5)
                        }
                    }.padding(.horizontal, 4)
                    Text("Checks stay on this iPad. No network or account is required.")
                        .font(.footnote).foregroundColor(.secondary)
                }.frame(maxWidth: 640).padding(24).frame(maxWidth: .infinity)
            }
        }
        .fileImporter(isPresented: $model.selected, allowedContentTypes: [.folder]) { selection in
            model.open(selection)
        }
        .onChange(of: phase) { value in if value == .background { model.stop() } }
    }
}
