// SwiftUI template — minimal iOS screen (F1 / mobile-scaffold).
// Copy and replace the values marked `# SLOT:`. No timestamp.
// Structural check: .venv/bin/python tools/mobile_scaffold_check.py
// Build NOT verified: requires Xcode/iOS SDK (not available here).

// SLOT: titolo della schermata
private let screenTitle = "Hello iOS"
// SLOT: testo del pulsante
private let buttonTitle = "Continue"

import SwiftUI

struct ContentView: View {
    // SLOT: contatore iniziale
    @State private var tapCount = 0

    var body: some View {
        VStack(spacing: 12) {
            Text(screenTitle)
            Text("Tap: \(tapCount)")
            Button(buttonTitle) {
                tapCount += 1
            }
        }
        .padding()
    }
}
