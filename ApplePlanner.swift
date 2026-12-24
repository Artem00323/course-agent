import Foundation
import FoundationModels

// One JSON string per request. No session state shared across customers.
let model = SystemLanguageModel.default
while let line = readLine() {
    do {
        let prompt = try JSONDecoder().decode(String.self, from: Data(line.utf8))
        let session = LanguageModelSession(model: model)
        let answer = try await session.respond(to: prompt,
            options: GenerationOptions(sampling: .greedy, maximumResponseTokens: 48))
        let entries = Array(session.transcript)
        let input = try await model.tokenCount(for: entries.dropLast())
        let output = try await model.tokenCount(for: entries.suffix(1))
        let result: [String: Any] = ["text": answer.content, "tokens": [input, output]]
        print(String(decoding: try JSONSerialization.data(withJSONObject: result), as: UTF8.self))
    } catch {
        FileHandle.standardError.write(Data(String(describing: error).utf8))
        print("{\"error\":\"generation failed\"}")
    }
    fflush(stdout)
}
