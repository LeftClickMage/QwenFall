import Foundation

/// The answers to choose from in Settings > Apply with Simplify, so that none is
/// typed wrong. What is saved is what the brain takes for that answer on every
/// form (tests/test_apply_settings_fields.py tries each on the lists of real ones).
extension ApplyDetails {
    public struct Choice: Equatable, Hashable, Sendable {
        public let title: String
        /// What goes into the file: "PhD | Doctor of Philosophy" is one answer in two wordings.
        public let value: String
        /// Other ways it may stand in the file already; they are left as they are.
        let also: [String]
        init(_ title: String, _ value: String? = nil, also: [String] = []) { (self.title, self.value, self.also) = (title, value ?? title, also) }
        public func fits(_ answer: String) -> Bool {
            let first = ApplyDetails.bare(answer.components(separatedBy: " | ")[0])
            return !first.isEmpty && ([title, value.components(separatedBy: " | ")[0]] + also).contains { ApplyDetails.bare($0) == first }
        }
    }

    /// "He/Him/His" is "he/him/his", "don\u{2019}t" is "don't".
    static func bare(_ s: String) -> String { plain(s.replacingOccurrences(of: "\u{2019}", with: "'")) }

    static let decline = Choice("I do not wish to answer", also: ["Decline to answer", "Decline to self identify", "Decline to self-identify", "Prefer not to say", "Decline"])

    // One list after another, each closed by a line with "]": the Python test reads them.
    public static let yesNo: [Choice] = [
        Choice("Yes"),
        Choice("No"),
    ]
    static let hispanic: [Choice] = [
        Choice("Yes"),
        Choice("No"),
        decline,
    ]
    static let phoneTypes: [Choice] = [
        Choice("Mobile", also: ["Cell", "Cell phone", "Mobile phone"]),
        Choice("Home"),
        Choice("Work"),
    ]
    static let pronouns: [Choice] = [
        Choice("She/her/hers", also: ["She/her"]),
        Choice("He/him/his", also: ["He/him"]),
        Choice("They/them/theirs", also: ["They/them"]),
        decline,
    ]
    static let degrees: [Choice] = [
        Choice("High school", "High School", also: ["High school diploma"]),
        Choice("Associate's degree", "Associate's Degree", also: ["Associate's", "Associates"]),
        Choice("Bachelor's degree", "Bachelor's Degree", also: ["Bachelor's", "Bachelors", "BS", "BA"]),
        Choice("Master's degree", "Master's Degree", also: ["Master's", "Masters", "MS", "MA"]),
        Choice("MBA", "MBA | Master of Business Administration"),
        Choice("Doctorate (PhD)", "PhD | Doctor of Philosophy | Doctorate", also: ["Ph.D", "Doctorate"]),
    ]
    static let howHeard: [Choice] = [
        Choice("LinkedIn", "LinkedIn | Other"),
        Choice("Indeed", "Indeed | Other"),
        Choice("Handshake", "Handshake | Other"),
        Choice("Glassdoor", "Glassdoor | Other"),
        Choice("Company website", "Company website | Other"),
        Choice("Other"),
    ]
    static let genders: [Choice] = [
        Choice("Male", also: ["Man"]),
        Choice("Female", also: ["Woman"]),
        Choice("Non-binary", also: ["Nonbinary"]),
        decline,
    ]
    static let races: [Choice] = [
        Choice("American Indian or Alaska Native", "American Indian or Alaska Native | American Indian or Alaskan Native | Native American or Alaska Native"),
        Choice("Asian"),
        Choice("Black or African American", also: ["Black", "African American"]),
        Choice("Hispanic or Latino", also: ["Hispanic", "Latino", "Latina"]),
        Choice("Native Hawaiian or Other Pacific Islander", "Native Hawaiian or Other Pacific Islander | Native Hawaiian or Pacific Islander", also: ["Native Hawaiian or Pacific Islander"]),
        Choice("White"),
        Choice("Two or more races", "Two or More Races"),
        decline,
    ]
    static let veteran: [Choice] = [
        Choice("No, I am not a protected veteran", "No", also: ["I am not a protected veteran", "I'm not a protected veteran", "I am not a veteran", "Not a veteran"]),
        Choice("Yes, I am a protected veteran", "Yes | I am a protected veteran | I identify as one or more of the classifications of a protected veteran", also: ["I am a protected veteran"]),
        decline,
    ]
    static let disability: [Choice] = [
        Choice("No, I don't have a disability", "No", also: ["No, I do not have a disability", "I do not have a disability", "I don't have a disability", "No, I do not have a disability and have not had one in the past"]),
        Choice("Yes, I have a disability", "Yes", also: ["I have a disability", "Yes, I have a disability, or have had one in the past"]),
        decline,
    ]
    static let states: [Choice] = [
        Choice("Alabama", also: ["AL"]), Choice("Alaska", also: ["AK"]), Choice("Arizona", also: ["AZ"]), Choice("Arkansas", also: ["AR"]),
        Choice("California", also: ["CA"]), Choice("Colorado", also: ["CO"]), Choice("Connecticut", also: ["CT"]), Choice("Delaware", also: ["DE"]),
        Choice("Florida", also: ["FL"]), Choice("Georgia", also: ["GA"]), Choice("Hawaii", also: ["HI"]), Choice("Idaho", also: ["ID"]),
        Choice("Illinois", also: ["IL"]), Choice("Indiana", also: ["IN"]), Choice("Iowa", also: ["IA"]), Choice("Kansas", also: ["KS"]),
        Choice("Kentucky", also: ["KY"]), Choice("Louisiana", also: ["LA"]), Choice("Maine", also: ["ME"]), Choice("Maryland", also: ["MD"]),
        Choice("Massachusetts", also: ["MA"]), Choice("Michigan", also: ["MI"]), Choice("Minnesota", also: ["MN"]), Choice("Mississippi", also: ["MS"]),
        Choice("Missouri", also: ["MO"]), Choice("Montana", also: ["MT"]), Choice("Nebraska", also: ["NE"]), Choice("Nevada", also: ["NV"]),
        Choice("New Hampshire", also: ["NH"]), Choice("New Jersey", also: ["NJ"]), Choice("New Mexico", also: ["NM"]), Choice("New York", also: ["NY"]),
        Choice("North Carolina", also: ["NC"]), Choice("North Dakota", also: ["ND"]), Choice("Ohio", also: ["OH"]), Choice("Oklahoma", also: ["OK"]),
        Choice("Oregon", also: ["OR"]), Choice("Pennsylvania", also: ["PA"]), Choice("Rhode Island", also: ["RI"]), Choice("South Carolina", also: ["SC"]),
        Choice("South Dakota", also: ["SD"]), Choice("Tennessee", also: ["TN"]), Choice("Texas", also: ["TX"]), Choice("Utah", also: ["UT"]),
        Choice("Vermont", also: ["VT"]), Choice("Virginia", also: ["VA"]), Choice("Washington", also: ["WA"]), Choice("West Virginia", also: ["WV"]),
        Choice("Wisconsin", also: ["WI"]), Choice("Wyoming", also: ["WY"]), Choice("District of Columbia", also: ["DC"]),
    ]
    /// The one of most forms first, then every country that macOS knows.
    static let countries: [Choice] = {
        let us = Choice("United States of America", also: ["United States", "USA", "US", "U.S.", "U.S.A"])
        let english = Locale(identifier: "en_US")
        let rest = Locale.Region.isoRegions.filter { $0.identifier.count == 2 && $0.identifier.allSatisfy(\.isLetter) && $0.identifier != "US" && $0.subRegions.isEmpty }
            .compactMap { english.localizedString(forRegionCode: $0.identifier) }
        return [us] + Set(rest).sorted().map { Choice($0) }
    }()
}
