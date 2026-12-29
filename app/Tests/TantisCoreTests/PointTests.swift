import Foundation
import Testing
@testable import TantisCore

/// Where the ring and the label of a mark go (PointGeometry).
@Suite struct PointTests {
    let screen = CGRect(x: 0, y: 0, width: 1000, height: 600)

    @Test func theRingIsAroundTheControlAndCanBeSeen() {
        #expect(PointGeometry.ring(CGRect(x: 100, y: 100, width: 80, height: 40)) == CGRect(x: 94, y: 94, width: 92, height: 52))
        #expect(PointGeometry.ring(CGRect(x: 100, y: 100, width: 10, height: 10)) == CGRect(x: 88, y: 88, width: 34, height: 34))
    }

    @Test func theLabelStaysOnTheDisplay() {
        let size = CGSize(width: 200, height: 24)
        let below = PointGeometry.label(size, for: CGRect(x: 400, y: 100, width: 50, height: 40), on: screen)
        #expect(below == CGRect(x: 325, y: 146, width: 200, height: 24))
        #expect(PointGeometry.label(size, for: CGRect(x: 400, y: 560, width: 50, height: 40), on: screen).maxY <= 560)
        #expect(PointGeometry.label(size, for: CGRect(x: 0, y: 100, width: 40, height: 40), on: screen).minX == 4)
        #expect(PointGeometry.label(size, for: CGRect(x: 970, y: 100, width: 30, height: 30), on: screen).maxX == 996)
    }

    @Test func aDisplayToTheLeftHasPlacesBelowZero() {
        let left = CGRect(x: -1440, y: 0, width: 1440, height: 900)
        let label = PointGeometry.label(CGSize(width: 100, height: 20), for: CGRect(x: -1440, y: 10, width: 40, height: 40), on: left)
        #expect(left.contains(label))
    }
}
