import Foundation

/// Model sets by Mac (Settings > Models > Model set): which local models
/// work together, by how much memory the Mac has. The one for this Mac is
/// recommended and chosen first; every set can be chosen.
///
/// From the model bench of 21 December (31 multiple-choice questions, one run
/// each): gpt-oss-20b solving from the 4B's
/// reading of the screen was right 30 times in about 10 s a question; Qwen 3.8
/// 27B and Gemma 4 26B reading the picture with thinking, 30 times in about 30 s.
/// The 4B, the eyes and one of these stayed loaded together on a 36 GB Mac.
/// No 27B set (the owner, 21 December): Gemma 4 was as right, faster (14 s
/// against 27 with thinking off) and smaller (16 GB against 18).
public enum ModelSets {
    public struct ModelSet: Equatable, Sendable, Identifiable {
        public let id: String
        public let title: String
        /// The planner: looks at the screen and does the work.
        public let main: String
        /// Solve problems, first downloaded first (`--solver`); the 4B itself
        /// in the smallest set, with thinking on.
        public let solvers: [String]
        /// Finds what the main model wants to click (src/qwenfall/brain/eyes.py).
        public let eyes: String
        /// Gigabytes of memory it needs.
        public let memory: Int
        /// Gigabytes to download: main, first solver and eyes.
        public let download: Double
        public let note: String

        public init(id: String, title: String, main: String, solvers: [String], eyes: String = BrainLaunch.pointingModel,
                    memory: Int, download: Double, note: String) {
            (self.id, self.title, self.main, self.solvers, self.eyes) = (id, title, main, solvers, eyes)
            (self.memory, self.download, self.note) = (memory, download, note)
        }

        /// Every model it uses, each once.
        public var models: [String] {
            var out: [String] = []
            let all: [String?] = [main, solvers.first, eyes]
            for m in all.compactMap({ $0 }) where !out.contains(m) { out.append(m) }
            return out
        }
    }

    /// Smallest Mac first.
    public static let all: [ModelSet] = [
        ModelSet(id: "4b", title: "Qwen 3.5 4B alone", main: "qwen3.5:4b", solvers: ["qwen3.5:4b"],
                 memory: 8, download: 5.0,
                 note: "For 8 GB. The 4B does everything; for maths and code it thinks first."),
        ModelSet(id: "9b", title: "4B with Qwen 3.5 9B for problems", main: "qwen3.5:4b", solvers: ["qwen3.5:9b"],
                 memory: 16, download: 11.6,
                 note: "For 16 GB. Problems go to the 9B, which reads the picture and thinks (about 45 s)."),
        ModelSet(id: "gpt-oss", title: "4B with gpt-oss 20B for problems", main: "qwen3.5:4b", solvers: ["gpt-oss:20b", "qwen3.5:9b"],
                 memory: 24, download: 18.0,
                 note: "For 24 GB and more. The 4B reads the screen and gpt-oss solves: 30 of 31 test questions right, about 10 s each. On a graph to read off the grid the 4B thinks, about 20 s more."),
        ModelSet(id: "gemma4", title: "4B with Gemma 4 26B for problems", main: "qwen3.5:4b", solvers: ["gemma4:26b", "qwen3.5:9b"],
                 memory: 32, download: 21.0,
                 note: "For 32 GB and more. Gemma 4 reads the picture itself and thinks: 30 of 31 right, about 30 s each."),
    ]

    public static let defaultID = "gpt-oss"

    public static func named(_ id: String?) -> ModelSet? { all.first { $0.id == id } }

    /// The set for a Mac with `memoryGB` of memory: the best one it holds.
    /// gpt-oss is preferred to Gemma 4 from 24 GB on: as right, three times as fast.
    public static func recommended(memoryGB: Int) -> ModelSet {
        let id = memoryGB >= 24 ? "gpt-oss" : memoryGB >= 16 ? "9b" : "4b"
        return named(id)!
    }

    /// The set chosen before, or this Mac's.
    public static func chosen(stored: String?, memoryGB: Int) -> ModelSet {
        named(stored) ?? recommended(memoryGB: memoryGB)
    }
}

/// This Mac's chip and memory, for the model sets.
public struct MacInfo: Equatable, Sendable {
    /// "Apple M3 Pro", or "" when it cannot be read.
    public let chip: String
    /// Gigabytes of memory, rounded: 36 on a 36 GB Mac.
    public let memoryGB: Int

    public init(chip: String, memoryGB: Int) {
        (self.chip, self.memoryGB) = (chip, memoryGB)
    }

    public static func gigabytes(_ bytes: UInt64) -> Int {
        Int((Double(bytes) / 1_073_741_824).rounded())
    }

    public static var current: MacInfo {
        var size = 0
        var chip = ""
        if sysctlbyname("machdep.cpu.brand_string", nil, &size, nil, 0) == 0, size > 0 {
            var bytes = [CChar](repeating: 0, count: size)
            if sysctlbyname("machdep.cpu.brand_string", &bytes, &size, nil, 0) == 0 {
                chip = String(decoding: bytes.prefix { $0 != 0 }.map { UInt8(bitPattern: $0) }, as: UTF8.self)
            }
        }
        return MacInfo(chip: chip, memoryGB: gigabytes(ProcessInfo.processInfo.physicalMemory))
    }

    /// "Apple M3 Pro, 36 GB".
    public var summary: String {
        chip.isEmpty ? "\(memoryGB) GB" : "\(chip), \(memoryGB) GB"
    }
}
