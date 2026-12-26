import AppKit
import Testing
@testable import QwenFallClient

/// The words of a picture, where they stand, and which of them are in one line.
@Suite struct SightReaderTests {
    static func picture(_ lines: [(String, CGFloat, CGFloat)], width: Int = 600, height: Int = 300) -> Data? {
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.setFillColor(CGColor(gray: 1, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: ctx, flipped: false)
        for (said, x, y) in lines {
            (said as NSString).draw(at: NSPoint(x: x, y: CGFloat(height) - y - 20), withAttributes: [.font: NSFont.systemFont(ofSize: 16), .foregroundColor: NSColor.black])
        }
        NSGraphicsContext.restoreGraphicsState()
        return ctx.makeImage().flatMap { NSBitmapImageRep(cgImage: $0).representation(using: .jpeg, properties: [.compressionFactor: 0.9]) }
    }

    @Test func wordsHaveTheirPlacesAndLines() throws {
        let jpeg = try #require(Self.picture([("Verification Code", 40, 60), ("Submit", 400, 200)]))
        let words = SightReader.words(jpeg: jpeg)
        #expect(words.map(\.value) == ["Verification", "Code", "Submit"])
        #expect(words.allSatisfy { $0.role == "AXStaticText" })
        #expect(words[0].n == words[1].n && words[1].n != words[2].n)
        #expect(abs(words[0].x - 40) < 12 && abs(words[0].y - 60) < 14 && words[1].x > words[0].x + 60)
        #expect(abs(words[2].x - 400) < 12 && abs(words[2].y - 200) < 14)
    }

    @Test func onlyThePartOfThePageIsRead() throws {
        let jpeg = try #require(Self.picture([("Elsewhere", 40, 60), ("Submit", 400, 200)]))
        let words = SightReader.words(jpeg: jpeg, within: [300, 150, 300, 150])
        #expect(words.map(\.value) == ["Submit"] && abs((words.first?.x ?? 0) - 400) < 12 && abs((words.first?.y ?? 0) - 200) < 14)
        #expect(SightReader.words(jpeg: jpeg, within: [900, 900, 50, 50]).isEmpty)
        #expect(SightReader.words(jpeg: Data([1, 2, 3])).isEmpty)
    }
}
