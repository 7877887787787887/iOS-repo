import Darwin
import Foundation
import CryptoKit

@main struct CheckTests {
    static func reject(_ work: () throws -> Void) {
        do {
            try work()
            fatalError("Unexpectedly accepted invalid input")
        } catch is CheckFailure {
        } catch { fatalError("Unexpected error \(error)") }
    }

    static func main() throws {
        let manager = FileManager.default
        let folder = manager.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try manager.createDirectory(at: folder.appendingPathComponent("pair"), withIntermediateDirectories: true)
        defer { try? manager.removeItem(at: folder) }
        let root = Darwin.open(folder.path, O_RDONLY | O_DIRECTORY)
        precondition(root >= 0)
        defer { Darwin.close(root) }

        precondition(Tablet(device: "iPad6,12", board: "J72tAP").matches)
        precondition(!Tablet(device: "iPad6,12", board: "J72sAP").matches)
        precondition(!Tablet(device: "iPad6,11", board: "J71tAP").matches)
        precondition(!Tablet(device: "iPad6,12", board: "Unknown").matches)
        let tablet = H4Package.inventory("tablet308")
        let codec = H4Package.inventory("tablet321")
        precondition(codec.map(\.path) == tablet.map(\.path))
        let changed = zip(codec, tablet).filter { $0.0.hash != $0.1.hash }.map { $0.0.path }
        precondition(changed == ["trial/SHA256SUMS", "trial/images.sha256", "trial/initrd", "pair/vendor.img"])
        precondition(codec.first { $0.path == "trial/initrd" }?.length == 14934848)
        precondition(codec.allSatisfy { $0.hash.count == 64 && $0.length > 0 })
        precondition(H4Package.profile("tablet321") == "tablet321")
        precondition(H4Package.profile("tablet321-copy") != "tablet321")
        let original = H4Package.inventory("launch104")
        precondition(tablet.map(\.path) == original.map(\.path))
        precondition(zip(tablet, original).filter { $0.0.hash != $0.1.hash }.count == 4)
        precondition(tablet.first { $0.path == "trial/initrd" }?.length == 14934809)
        precondition(tablet.allSatisfy { $0.hash.count == 64 && $0.length > 0 })
        precondition(Set(H4Package.files.map(\.path)).count == 9)
        precondition(H4Package.files.allSatisfy { $0.hash.count == 64 && $0.length > 0 })
        reject { try BundleCheck.verify(folder) { _,_,_ in } }

        let path = "pair/system.img"
        let file = folder.appendingPathComponent(path)
        let data = Data(repeating: 0x5c, count: (17 << 20) + 51)
        try data.write(to: file)
        let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        let entry = H4File(path: path, length: Int64(data.count), hash: digest)
        var updates: [Int64] = []
        try BundleCheck.verifyFile(root, entry) { updates.append($0) }
        precondition(updates == [16 << 20])
        for bad in ["../system.img", "pair/../system.img", "/pair/system.img", "pair/system.img\u{0}", "trial/missing"] {
            reject { try BundleCheck.verifyFile(root, H4File(path: bad, length: entry.length, hash: digest)) { _ in } }
        }
        reject { try BundleCheck.verifyFile(root, H4File(path: path, length: entry.length + 1, hash: digest)) { _ in } }
        reject { try BundleCheck.verifyFile(root, H4File(path: path, length: entry.length, hash: "bad")) { _ in } }
        try manager.createSymbolicLink(atPath: folder.appendingPathComponent("trial").path,
                                       withDestinationPath: folder.appendingPathComponent("pair").path)
        reject { try BundleCheck.verifyFile(root, H4File(path: "trial/system.img", length: entry.length, hash: digest)) { _ in } }
        let other = folder.appendingPathComponent("contents")
        try manager.moveItem(at: file, to: other)
        try manager.createSymbolicLink(at: file, withDestinationURL: other)
        reject { try BundleCheck.verifyFile(root, entry) { _ in } }
        let after = try Data(contentsOf: other)
        precondition(after == data)
        print("PASS board checks, streaming hash, bad sizes, missing files, wrong hash, traversal, symlinks and no changes")
    }
}
