import CoreGraphics
import Foundation
import ImageIO
import QwenFallCore
import Vision

/// The words of a picture, with macOS's own text recognition; nothing leaves this computer.
///
/// 25 December: a job site marks all of its forms `aria-hidden`, so accessibility has none of their boxes and questions.
/// The brain asks for this only for such a page (src/qwenfall/brain/sight.py).
public enum SightReader {
    static let readyKey = "sightReadyFor"

    /// macOS gets its recognition ready once for each program, which took 25 s here, and after that starts it in 0.2 s. It is
    /// done a while after the first start, so that no form waits for it, and again after an update of macOS.
    public static func prepare(store: UserDefaults, after seconds: Double = 20) {
        let system = ProcessInfo.processInfo.operatingSystemVersionString
        guard store.string(forKey: readyKey) != system else { return }
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + seconds) {
            guard let jpeg = ClientSession.grayJPEG(width: 320, height: 200) else { return }
            _ = words(jpeg: jpeg)
            store.set(system, forKey: readyKey)
        }
    }

    /// Every word as an `AXStaticText` in the picture's pixels, `n` the number of its line. `within`: only this part, [x, y, w, h].
    public static func words(jpeg: Data, within: [Int]? = nil) -> [AXElementInfo] {
        guard let source = CGImageSourceCreateWithData(jpeg as CFData, nil), let whole = CGImageSourceCreateImageAtIndex(source, 0, nil) else { return [] }
        let all = CGRect(x: 0, y: 0, width: whole.width, height: whole.height)
        let part = within.flatMap { $0.count == 4 ? CGRect(x: $0[0], y: $0[1], width: $0[2], height: $0[3]).intersection(all) : nil } ?? all
        guard part.width >= 20, part.height >= 20, let image = part == all ? whole : whole.cropping(to: part) else { return [] }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false  // it would turn a name into a word
        request.recognitionLanguages = ["en-US"]
        guard (try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])) != nil else { return [] }
        var out: [AXElementInfo] = []
        for (n, line) in (request.results ?? []).enumerated() {
            guard let read = line.topCandidates(1).first else { continue }
            let said = read.string
            for word in said.split(separator: " ") {
                let box = (try? read.boundingBox(for: word.startIndex..<word.endIndex))??.boundingBox ?? line.boundingBox
                out.append(AXElementInfo(role: "AXStaticText", value: String(word),
                                         x: Int((part.minX + box.minX * part.width).rounded()), y: Int((part.minY + (1 - box.maxY) * part.height).rounded()),
                                         w: max(1, Int((box.width * part.width).rounded())), h: max(1, Int((box.height * part.height).rounded())), n: n + 1))
            }
        }
        return out
    }
}
