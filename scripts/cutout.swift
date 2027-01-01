// Lifts the subject off its background with macOS's own subject lifting, and
// writes the mask as a grey PNG named after the picture. Nothing leaves the Mac.
//
//   swiftc -O scripts/cutout.swift -o /tmp/cutout
//   /tmp/cutout <out folder> <picture> [...]

import CoreImage
import Foundation
import ImageIO
import Vision

let args = CommandLine.arguments
guard args.count > 2 else {
    print("cutout <out folder> <picture> [...]")
    exit(1)
}

let context = CIContext()
var failed = false

for path in args.dropFirst(2) {
    autoreleasepool {
        let picture = URL(fileURLWithPath: path)
        let handler = VNImageRequestHandler(url: picture)
        let request = VNGenerateForegroundInstanceMaskRequest()
        do {
            try handler.perform([request])
            guard let found = request.results?.first else {
                print("nothing to lift in \(picture.lastPathComponent)")
                failed = true
                return
            }
            let mask = CIImage(cvPixelBuffer: try found.generateScaledMaskForImage(forInstances: found.allInstances, from: handler))
            let name = picture.deletingPathExtension().lastPathComponent + ".png"
            let file = URL(fileURLWithPath: args[1]).appendingPathComponent(name)
            guard let grey = context.createCGImage(mask, from: mask.extent, format: .L8, colorSpace: CGColorSpaceCreateDeviceGray()),
                  let out = CGImageDestinationCreateWithURL(file as CFURL, "public.png" as CFString, 1, nil) else {
                print("could not write \(file.path)")
                failed = true
                return
            }
            CGImageDestinationAddImage(out, grey, nil)
            if !CGImageDestinationFinalize(out) {
                print("could not write \(file.path)")
                failed = true
            }
        } catch {
            print("\(picture.lastPathComponent): \(error.localizedDescription)")
            failed = true
        }
    }
}

exit(failed ? 1 : 0)
