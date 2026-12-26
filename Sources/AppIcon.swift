import AppKit

// Vector master, rendered separately at every macOS icon size.
let dir = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = size * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        let context = NSGraphicsContext(bitmapImageRep: bitmap)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = context
        let ratio = CGFloat(pixels) / 1024.0
        context.cgContext.scaleBy(x: ratio, y: ratio)
        let plate = NSBezierPath(roundedRect: NSRect(x: 100,y: 100,width: 824,height: 824),
                                 xRadius: 188, yRadius: 188)
        NSGradient(starting: NSColor(srgbRed: 0.19, green: 0.24, blue: 0.33, alpha: 1),
                   ending: NSColor(srgbRed: 0.04, green: 0.06, blue: 0.12, alpha: 1))!.draw(in: plate, angle: -65)
        for i in 0..<6 {
            let sector = NSBezierPath()
            let start = CGFloat(i * 60 - 30)
            sector.appendArc(withCenter: NSPoint(x:512,y:512), radius: 238,
                             startAngle: start + 4, endAngle: start + 56)
            sector.lineWidth = 136
            (i == 0 ? NSColor(srgbRed:0.1,green:0.52,blue:1,alpha:1) :
                NSColor(calibratedWhite:1,alpha:1 - CGFloat(i - 1) * 0.14)).setStroke()
            sector.stroke()
        }
        NSColor.white.setFill()
        for rect in [NSRect(x:486,y:411,width:52,height:202),NSRect(x:411,y:486,width:202,height:52)] {
            NSBezierPath(roundedRect: rect, xRadius: 10,yRadius: 10).fill()
        }
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale == 2 ? "@2x" : ""
        try bitmap.representation(using: .png, properties: [:])!.write(to:
            dir.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
