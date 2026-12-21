# Nodes Movement
See how every node travels between your masters. Nodes Movement is a Reporter plugin for [Glyphs 3 and Glyphs 4](https://glyphsapp.com) that draws arrows from each node through your eye-on masters to the master you are editing.

![Nodes Movement](images/nodes-movement.png)

## Why Use It
- Debug and visualize how variable fonts work by comparing structural changes between masters
- Catch nodes moving the wrong way before they turn into kinks or wobbles
- Keep proportions consistent by checking that each node keeps its place in every master
- Compare the spacing between nodes to see whether it grows or shrinks evenly from master to master

## Features
- **Arrows:** show how every on-curve node moves from master to master
- **Glyphs' eye icons:** turn on a master's eye to compare it
- **A color for every master:** each master's dots and arrows have their own color, and the first master gets a soft fill
- **Node focus:** select one or more nodes to highlight their arrows; other nodes and arrows are dimmed
- **Font Axes sliders (Glyphs 4):** move the sliders in the Font Axes panel and the arrows follow the shape live
- **Light and dark mode:** colors adapt to a light or dark canvas

![Nodes Movement in action: arrows, master colors, node focus and Font Axes sliders](images/nodes-movement-demo.webp)

## What's New in 0.5
- The first master is now shown with a soft colored fill instead of colored outlines. The outlines needed a change to your Glyphs settings, and the fill doesn't, so your settings are never touched.
- Fixes an issue where the eye-on outline color could stay hidden after a crash or quit

## Installation
1. Download this repository.
2. Double-click `Nodes Movement.glyphsReporter`, or copy it to `~/Library/Application Support/Glyphs 3/Plugins` (Glyphs 4: `Glyphs 4/Plugins`).
3. Restart Glyphs.

## How to Use
1. Turn it on with `View > Show Nodes Movement`.
2. In the Layers panel, turn on the eye icon of the masters you want to compare. Nothing is drawn while no other eye is on.
3. Arrows start at the first eye-on master and run through every eye-on master in master order, then on to the shape on screen: the master you are editing, or the shape at the Font Axes slider position (Glyphs 4).
4. Select nodes to focus on them. Click the empty canvas to see all arrows again.

Good to know:
- Eye-on layers that are not masters or brace/bracket layers (such as backups) get no arrows.
- Arrows are hidden while the Text or Hand tool is active; the fill stays.
- Masters that are not compatible get no arrows.

## Credits
Arrow visualisation of point movement inspired by Laurence Penney's [Samsa](https://github.com/Lorp/samsa). No Samsa code is used.

## License
Copyright 2026 Yazeed Omar (@yazeedomar).
Licensed under the Apache License, Version 2.0. You may not use this plugin except in compliance with the License. You may obtain a copy at
http://www.apache.org/licenses/LICENSE-2.0
See the LICENSE file in this repository for details.
