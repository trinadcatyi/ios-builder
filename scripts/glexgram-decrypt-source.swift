import Foundation
import CryptoKit

// Expected plaintext SHA-256 is read from the manifest of the pinned,
// SHA-256-verified candidate archive, not a previous candidate's source.
func run() throws {
    guard CommandLine.arguments.count == 4,
          let keyText = ProcessInfo.processInfo.environment["GLEXGRAM_SOURCE_KEY_B64"],
          let keyBytes = Data(base64Encoded: keyText), keyBytes.count == 32 else {
        throw NSError(domain: "GlexGramSource", code: 1)
    }
    let input = URL(fileURLWithPath: CommandLine.arguments[1])
    let output = URL(fileURLWithPath: CommandLine.arguments[2])
    let manifest = URL(fileURLWithPath: CommandLine.arguments[3])
    let data = try Data(contentsOf: manifest)
    guard let metadata = try JSONSerialization.jsonObject(with: data) as? [String: Any],
          let expected = metadata["plaintext_sha256"] as? String,
          expected.utf8.count == 64,
          expected.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
        throw NSError(domain: "GlexGramSource", code: 2)
    }
    guard !FileManager.default.fileExists(atPath: output.path) else {
        throw NSError(domain: "GlexGramSource", code: 3)
    }
    let magic = Data("GLEXGRAM-SOURCE-GCM-V1\n".utf8)
    let aad = Data("GlexGram-13.5|Telegram-iOS:4334a025cfdfcbf10ed5d98d5f07914797e7c19f|private-source-patch:v1".utf8)
    let blob = try Data(contentsOf: input)
    guard blob.count >= magic.count + 12 + 16, blob.starts(with: magic) else {
        throw NSError(domain: "GlexGramSource", code: 4)
    }
    let box = try AES.GCM.SealedBox(combined: Data(blob.dropFirst(magic.count)))
    let plain = try AES.GCM.open(box, using: SymmetricKey(data: keyBytes), authenticating: aad)
    let digest = SHA256.hash(data: plain).map { String(format: "%02x", $0) }.joined()
    guard digest == expected else {
        throw NSError(domain: "GlexGramSource", code: 5)
    }
    try plain.write(to: output, options: [.atomic])
    try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: output.path)
    print("Private source authenticated against pinned manifest.")
}
do {
    try run()
} catch {
    // No source, paths or secret values in public logs.
    let code = error as NSError
    let stage = code.domain == "GlexGramSource" ? code.code : 9
    FileHandle.standardError.write(Data("Private source authentication/staging failed (stage \(stage)).\n".utf8))
    exit(1)
}
