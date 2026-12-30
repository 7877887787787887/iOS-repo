import CryptoKit
import Darwin
import Foundation

struct H4File: Sendable {
    let path: String
    let length: Int64
    let hash: String
}

enum H4Package {
    // The fixed, offline launch104 inputs. Do not trust hashes in a selected folder.
    static let files = [
        H4File(path: "trial/HOST-ONLY.txt", length: 41, hash: "1ed016da23908b74011bc47933bd642cd8c3fef7a0c92f4211bff853e883c75d"),
        H4File(path: "trial/SHA256SUMS", length: 470, hash: "7374c43ab7eaf48661f2344eedad72454d5648ac130c237776ebbd3f7da2ca58"),
        H4File(path: "trial/images.sha256", length: 154, hash: "2d02dd139db40b9e5603299594365c00584d881b2ab14dc536601168a1dcf24f"),
        H4File(path: "trial/required-args.txt", length: 137, hash: "508ba1bf8f7ca710411518d7ed0c91b3ac5d36da885c87419eff00000033919c"),
        H4File(path: "trial/s8003-j72t.dtb", length: 54509, hash: "e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358"),
        H4File(path: "trial/linux", length: 11251509, hash: "7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1"),
        H4File(path: "trial/initrd", length: 14934793, hash: "65acc02e1d3533b42a787e50c2f33a06d51082d126c306d4b316eaa97a44986c"),
        H4File(path: "pair/vendor.img", length: 134217728, hash: "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad"),
        H4File(path: "pair/system.img", length: 1409286144, hash: "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91")
    ]
    static let bytes = files.reduce(Int64(0)) { $0 + $1.length }
}

struct Tablet: Sendable {
    let device: String
    let board: String
    var matches: Bool { device == "iPad6,12" && board.lowercased() == "j72tap" }

    static func current() -> Tablet {
        func read(_ key: String) -> String {
            var size = 0
            guard sysctlbyname(key, nil, &size, nil, 0) == 0, size > 1, size <= 128 else { return "Unknown" }
            var data = [CChar](repeating: 0, count: size)
            guard sysctlbyname(key, &data, &size, nil, 0) == 0, data.last == 0 else { return "Unknown" }
            return String(cString: data)
        }
        return Tablet(device: read("hw.machine"), board: read("hw.model"))
    }
}

struct CheckFailure: LocalizedError {
    var message: String
    var errorDescription: String? { message }
}

enum BundleCheck {
    static func verify(_ folder: URL, progress: (Int, Int64, String) -> Void) throws {
        guard folder.isFileURL else { throw CheckFailure(message: "Choose a local folder.") }
        let access = folder.startAccessingSecurityScopedResource()
        defer { if access { folder.stopAccessingSecurityScopedResource() } }
        let flags = O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_DIRECTORY
        let root = Darwin.open(folder.path, flags)
        guard root >= 0 else {
            throw CheckFailure(message: "Cannot open this folder. Choose a local copy with trial and pair inside.")
        }
        defer { Darwin.close(root) }
        var done: Int64 = 0
        for (index, entry) in H4Package.files.enumerated() {
            try Task.checkCancellation()
            progress(index, done, entry.path)
            try verifyFile(root, entry) { count in
                progress(index, done + count, entry.path)
            }
            done += entry.length
        }
        progress(H4Package.files.count, done, "")
    }

    // Only named files are read. No disk devices, path traversal, symlinks or writes.
    static func verifyFile(_ root: Int32, _ entry: H4File, progress: (Int64) -> Void) throws {
        let parts = entry.path.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        guard parts.count == 2, ["pair", "trial"].contains(parts[0]),
              !["", ".", ".."].contains(parts[1]), !entry.path.utf8.contains(0) else {
            throw CheckFailure(message: "Invalid package path.")
        }
        let flags = O_RDONLY | O_NOFOLLOW | O_CLOEXEC
        let sub = openat(root, parts[0], flags | O_DIRECTORY)
        guard sub >= 0 else { throw CheckFailure(message: "Missing or unreadable folder \(parts[0]).") }
        defer { Darwin.close(sub) }
        let fd = openat(sub, parts[1], flags | O_NONBLOCK)
        guard fd >= 0 else { throw CheckFailure(message: "Cannot open \(entry.path). Check the folder contents.") }
        defer { Darwin.close(fd) }
        var original = stat()
        guard fstat(fd, &original) == 0, (original.st_mode & S_IFMT) == S_IFREG,
              original.st_size == entry.length else { throw CheckFailure(message: "Wrong type or size for \(entry.path).") }

        let buffer = UnsafeMutableRawBufferPointer.allocate(byteCount: 1 << 20, alignment: 64)
        defer { buffer.deallocate() }
        var hash = SHA256()
        var total: Int64 = 0
        var last: Int64 = 0
        while true {
            try Task.checkCancellation()
            let n = Darwin.read(fd, buffer.baseAddress, buffer.count)
            if n < 0 && errno == EINTR { continue }
            if n < 0 { throw CheckFailure(message: "Read error in \(entry.path).") }
            if n == 0 { break }
            total += Int64(n)
            guard total <= entry.length else { throw CheckFailure(message: "\(entry.path) grew during the check.") }
            hash.update(bufferPointer: UnsafeRawBufferPointer(start: buffer.baseAddress, count: n))
            if total - last >= 16 << 20 {
                progress(total)
                last = total
            }
        }
        var after = stat()
        guard total == entry.length, fstat(fd, &after) == 0, after.st_size == original.st_size,
              after.st_mtimespec.tv_sec == original.st_mtimespec.tv_sec,
              after.st_mtimespec.tv_nsec == original.st_mtimespec.tv_nsec else {
            throw CheckFailure(message: "\(entry.path) changed while it was being checked.")
        }
        let measured = hash.finalize().map { String(format: "%02x", $0) }.joined()
        guard measured == entry.hash else {
            throw CheckFailure(message: "Checksum mismatch in \(entry.path). Use a fresh export of launch104.")
        }
    }
}
