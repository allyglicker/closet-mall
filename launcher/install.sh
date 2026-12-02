#!/bin/sh
# Rebuilds "Closet Mall.app" on your Desktop (double-click it to open the mall).
cd "$(dirname "$0")"
rm -rf ~/Desktop/"Closet Mall.app"
osacompile -o ~/Desktop/"Closet Mall.app" ClosetMall.applescript
cp icon.icns ~/Desktop/"Closet Mall.app"/Contents/Resources/applet.icns
touch ~/Desktop/"Closet Mall.app"
echo "Closet Mall.app is on your Desktop"
