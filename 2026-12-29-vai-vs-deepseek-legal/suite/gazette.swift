// Match the original macOS PDFKit line layout. No files are written.
import Foundation
import PDFKit

let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let document = PDFDocument(url: url) else { exit(1) }
print("")  // The original extractor reserved line 1 for diagnostics.
for i in 0..<document.pageCount {
    let text = document.page(at: i)?.string ?? ""
    print("Page", i + 1, text)
}
