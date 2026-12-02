// Renders the Closet Mall app icon (pink rounded square + shopping bag) to icon.png
import AppKit
let size = 1024.0
let img = NSImage(size: NSSize(width: size, height: size))
img.lockFocus()
let rect = NSRect(x: 40, y: 40, width: size - 80, height: size - 80)
let path = NSBezierPath(roundedRect: rect, xRadius: 200, yRadius: 200)
NSGradient(colors: [NSColor(red: 1, green: 0.78, blue: 0.87, alpha: 1), NSColor(red: 0.89, green: 0.84, blue: 1, alpha: 1)])!.draw(in: path, angle: -90)
NSColor(red: 1, green: 0.49, blue: 0.71, alpha: 1).setStroke(); path.lineWidth = 28; path.stroke()
let s = "🛍️" as NSString
let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 560)]
let sz = s.size(withAttributes: attrs)
s.draw(at: NSPoint(x: (size - sz.width) / 2, y: (size - sz.height) / 2 - 10), withAttributes: attrs)
img.unlockFocus()
let rep = NSBitmapImageRep(data: img.tiffRepresentation!)!
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "icon.png"))
