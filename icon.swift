import AppKit

func color(_ hex: UInt32) -> CGColor {
    CGColor(
        red: CGFloat((hex >> 16) & 255) / 255,
        green: CGFloat((hex >> 8) & 255) / 255,
        blue: CGFloat(hex & 255) / 255,
        alpha: 1
    )
}

func rounded(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ radius: CGFloat) -> CGPath {
    CGPath(roundedRect: CGRect(x: x, y: y, width: w, height: h),
           cornerWidth: radius, cornerHeight: radius, transform: nil)
}

func drawIcon(size: Int) throws -> Data {
    let rgb = CGColorSpaceCreateDeviceRGB()
    let canvas = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8,
                           bytesPerRow: size * 4, space: rgb,
                           bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    canvas.scaleBy(x: CGFloat(size) / 1024, y: CGFloat(size) / 1024)
    let tile = rounded(80, 80, 864, 864, 195)
    canvas.saveGState()
    canvas.addPath(tile)
    canvas.clip()
    let gradient = CGGradient(colorsSpace: rgb, colors: [color(0x243445), color(0x0B0D10)] as CFArray,
                              locations: [0, 1])!
    canvas.drawLinearGradient(gradient, start: CGPoint(x: 150, y: 920), end: CGPoint(x: 870, y: 100),
                              options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
    canvas.setStrokeColor(color(0x354659))
    canvas.setLineWidth(4)
    for position in stride(from: 232, through: 792, by: 112) {
        let line = CGFloat(position)
        canvas.move(to: CGPoint(x: 145, y: line))
        canvas.addLine(to: CGPoint(x: 879, y: line))
        canvas.move(to: CGPoint(x: line, y: 145))
        canvas.addLine(to: CGPoint(x: line, y: 879))
    }
    canvas.strokePath()
    canvas.restoreGState()
    canvas.addPath(tile)
    canvas.setStrokeColor(color(0x354659))
    canvas.setLineWidth(12)
    canvas.strokePath()

    let bars: [(CGFloat, CGFloat, UInt32)] = [
        (260, 205, 0x4288A8), (448, 320, 0x7EC8E3), (636, 460, 0xA8DCEF),
    ]
    for (x, height, fill) in bars {
        canvas.addPath(rounded(x, 260, 128, height, 30))
        canvas.setFillColor(color(fill))
        canvas.fillPath()
    }
    return NSBitmapImageRep(cgImage: canvas.makeImage()!).representation(using: .png, properties: [:])!
}

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
for base in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let suffix = scale == 2 ? "@2x" : ""
        let path = directory.appendingPathComponent("icon_\(base)x\(base)\(suffix).png")
        try drawIcon(size: base * scale).write(to: path)
    }
}
