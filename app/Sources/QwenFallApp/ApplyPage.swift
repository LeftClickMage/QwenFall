import AppKit
import QwenFallCore
import SwiftUI
import UniformTypeIdentifiers

/// Settings > Apply with Simplify.
struct ApplyPage: View {
    let directory: URL
    @ObservedObject var model: ApplyModel
    @ViewState private var question = ""
    @ViewState private var answer = ""
    /// Menus where "Something else" was picked: a box to type in stands under them.
    @ViewState private var typing: Set<String> = []
    /// Answers typed into a box: "No" on the way to "No reason" does not turn it into a menu.
    @ViewState private var written: Set<String> = []
    @ViewState var search = ""
    /// What the search found when it was typed: an answer that is being changed does not take its row away.
    @ViewState private var found: Set<String>?
    private let tick = Timer.publish(every: 2, on: .main, in: .common).autoconnect()

    var body: some View {
        Form {
            searchBar
            if found == nil {
              Section {
                Text("Open a job application and say \u{201C}Apply to this application with Simplify\u{201D}. Simplify fills in the form, and QwenFall corrects it with these answers. Leave a box empty and QwenFall asks you when a form needs it. Changes are saved as you type.")
                    .font(T.callout).foregroundStyle(P.ink2)
                if let trouble = model.trouble {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        WarningSign()
                        Text(trouble).fixedSize(horizontal: false, vertical: true)
                    }
                }
                sends
              }
            }
            if shows(ApplyDetails.sends.key), found != nil { Section { sends } }
            ForEach(ApplyDetails.groups) { group in
                let fields = group.fields.filter { shows($0.key) }
                if !fields.isEmpty { Section(header: FormHeader(group.title)) { ForEach(fields) { row($0) } } }
            }
            if found == nil || model.jobs.fits(search) { workHistory }
            others
            if found == nil { textFile }
        }
        .onAppear { model.open(directory); look() }
        .onChange(of: search) { _, _ in model.flush(); look() }
        .onDisappear { model.flush() }
        .onReceive(tick) { _ in model.refresh() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in model.flush() }
    }

    private func look() { found = model.details.found(search) }
    private func shows(_ question: String) -> Bool { found?.contains(question) ?? true }

    private var searchBar: some View {
        Section {
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(P.ink3).accessibilityHidden(true)
                TextField("", text: $search, prompt: Text("Search questions and answers")).labelsHidden().textFieldStyle(.plain)
                    .multilineTextAlignment(.leading).accessibilityLabel("Search questions and answers")
                    .onExitCommand { search = "" }
                if !search.isEmpty {
                    Button { search = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(P.ink3) }
                        .buttonStyle(.plain).help("Clear the search").accessibilityLabel("Clear the search")
                }
            }
            if found?.isEmpty == true, !model.jobs.fits(search) { Text("Nothing found for \u{201C}\(search)\u{201D}. You can add it as a question below.").font(T.callout).foregroundStyle(P.ink2) }
        }
    }

    private var sends: some View {
        Toggle(isOn: Binding(get: { model.value(ApplyDetails.sends).lowercased().hasPrefix("y") }, set: { model.edit(ApplyDetails.sends.key, $0 ? "Yes" : "No") })) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Send the application by itself")
                Text("Off: QwenFall fills in everything and stops before the last button, so you can read it over.").font(T.callout).foregroundStyle(P.ink2)
            }
        }
    }

    private func box(_ field: ApplyDetails.Field) -> Binding<String> {
        Binding(get: { model.value(field) }, set: { if $0 != model.value(field) { model.edit(field.key, $0) } })
    }

    @ViewBuilder private func row(_ field: ApplyDetails.Field) -> some View {
        LabeledContent(field.title) {
            switch field.kind {
            case .text: input(box(field), hint: field.hint.isEmpty ? "" : "e.g. \(field.hint)", name: field.title)
            case .file: fileBox(box(field), name: field.title)
            case .menu(let choices, let open): menu(box(field), choices, open: open, id: field.key, name: field.title)
            }
        }
    }

    private func input(_ text: Binding<String>, hint: String = "", name: String, width: CGFloat = 270) -> some View {
        TextField("", text: text, prompt: hint.isEmpty ? nil : Text(hint)).labelsHidden().textFieldStyle(.roundedBorder)
            .multilineTextAlignment(.leading).frame(width: width).accessibilityLabel(name)
    }

    private static let elsewhere = "\u{0}else"

    /// The answers to choose from. What the file says in its own words is a line of its own, and stays until another is picked.
    private func menu(_ text: Binding<String>, _ choices: [ApplyDetails.Choice], open: Bool, id: String, name: String) -> some View {
        let now = text.wrappedValue, hit = choices.first { $0.fits(now) }
        let picked = Binding(
            get: { typing.contains(id) ? Self.elsewhere : hit?.value ?? now },
            set: { new in
                if new == Self.elsewhere { typing.insert(id); return }
                typing.remove(id)
                if new != (hit?.value ?? now) { text.wrappedValue = new }
            })
        return VStack(alignment: .trailing, spacing: 6) {
            Picker("", selection: picked) {
                Text("Ask me").tag("")
                ForEach(choices, id: \.self) { Text($0.title).tag($0.value) }
                if hit == nil, !now.isEmpty, !typing.contains(id) { Text(now).tag(now) }
                if open {
                    Divider()
                    Text("Something else\u{2026}").tag(Self.elsewhere)
                }
            }
            .labelsHidden().frame(maxWidth: 290, alignment: .trailing).fixedSize(horizontal: true, vertical: false).accessibilityLabel(name)
            if typing.contains(id) { input(text, hint: "Your answer", name: name) }
        }
    }

    private func fileBox(_ text: Binding<String>, name: String) -> some View {
        HStack(spacing: 6) {
            input(text, hint: "e.g. ~/Documents/Resume.pdf", name: name, width: 194)
            Button("Choose…") {
                let panel = NSOpenPanel()
                panel.allowedContentTypes = [.pdf, .rtf, .plainText] + ["doc", "docx"].compactMap { UTType(filenameExtension: $0) }
                if panel.runModal() == .OK, let url = panel.url { text.wrappedValue = (url.path as NSString).abbreviatingWithTildeInPath }
            }
            .accessibilityLabel("Choose \(name)")
        }
    }

    private var others: some View {
        Section(header: FormHeader("Your other answers")) {
            if found == nil { Text("Questions that forms asked and you answered. Add one with the words of the form.").font(T.callout).foregroundStyle(P.ink2) }
            ForEach(model.details.others.filter { shows($0.question) }) { other in
                let text = Binding(get: { model.value(other) }, set: { if $0 != model.value(other) { model.edit(other.question, $0) } })
                VStack(alignment: .leading, spacing: 5) {
                    Text(other.question).fixedSize(horizontal: false, vertical: true)
                    HStack(spacing: 6) {
                        if other.isFile {
                            fileBox(text, name: other.question)
                        } else if other.isYesNo && !written.contains(other.question) || typing.contains(other.question) {
                            menu(text, ApplyDetails.yesNo, open: true, id: other.question, name: other.question)
                        } else { input(Binding(get: { text.wrappedValue }, set: { written.insert(other.question); text.wrappedValue = $0 }), name: other.question, width: 370) }
                        Spacer(minLength: 0)
                        Button { model.remove(other.question) } label: { Image(systemName: "minus.circle").foregroundStyle(P.ink3) }
                            .buttonStyle(.plain).help("Remove this question").accessibilityLabel("Remove \(other.question)")
                    }
                }
            }
            VStack(alignment: .leading, spacing: 5) {
                input($question, hint: "Question, for example: Can you work on weekends?", name: "New question", width: 400)
                HStack(spacing: 6) {
                    input($answer, hint: "Your answer", name: "New answer", width: 330).onSubmit(add)
                    Button("Add", action: add).disabled(blank(question) || blank(answer))
                }
            }
        }
    }

    private func blank(_ s: String) -> Bool { s.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    private func add() {
        guard !blank(question), !blank(answer) else { return }
        model.edit(question, answer)
        model.flush()
        guard model.trouble == nil else { return }
        found?.insert(ApplyDetails.oneLine(question))  // what was just added shows, also under a search
        (question, answer) = ("", "")
    }

    private var workHistory: some View {
        Section(header: FormHeader("Work history")) {
            Text("Where an application asks for your jobs and Simplify does not fill them in, QwenFall deletes the ones the site made from your resume and adds these, one by one.")
                .font(T.callout).foregroundStyle(P.ink2)
            ForEach(Array(model.jobs.jobs.enumerated()), id: \.offset) { _, job in
                VStack(alignment: .leading, spacing: 2) {
                    Text(job.title).fixedSize(horizontal: false, vertical: true)
                    Text([job.company, job.dates].filter { !$0.isEmpty }.joined(separator: ", ")).font(T.callout).foregroundStyle(P.ink2)
                }
                .accessibilityElement(children: .combine)
            }
            LabeledContent {
                HStack {
                    Button("Open") { if let file = ApplyJobs.make(model.directory) { NSWorkspace.shared.open(file) } }
                    Button("Show in Finder") { if let file = ApplyJobs.make(model.directory) { NSWorkspace.shared.activateFileViewerSelecting([file]) } }
                }
            } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text(model.jobs.jobs.isEmpty ? "Add your jobs" : "Edit your jobs")
                    Text("A text file, kept only on this Mac. What you save there shows up here.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
        }
    }

    private var textFile: some View {
        Section(header: FormHeader("Text file")) {
            LabeledContent {
                HStack {
                    Button("Open") { model.flush(); NSWorkspace.shared.open(model.file) }
                    Button("Show in Finder") { model.flush(); NSWorkspace.shared.activateFileViewerSelecting([model.file]) }
                }
                .disabled(!model.fileThere)
            } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Edit as text instead")
                    Text("The same answers, one a line. What you save there shows up here. It is kept only on this Mac: no passwords in it.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            if model.sentThere {
                LabeledContent("Applications that QwenFall has sent") { Button("Open") { NSWorkspace.shared.open(model.sentFile) } }
            }
        }
    }
}
