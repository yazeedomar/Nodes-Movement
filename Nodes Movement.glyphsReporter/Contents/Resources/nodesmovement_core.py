"""
Drawing logic for the Nodes Movement reporter.

Kept separate from plugin.py so it can be rendered and tested without
registering the ReporterPlugin class a second time.

Only layers whose eye icon is on in the Layers panel take part. The first
of them (in master order), where the arrows start, gets a soft fill in its
color in the background, centered on the edited layer's width just as Glyphs
places it; Glyphs draws its own eye outlines on top. At a Font Axes slider
position (Glyphs 4) Glyphs draws no eye outlines, so the plugin draws them in
Glyphs' own eye outline color. Eye-on layers that are not masters or
brace/bracket layers (backups etc.) get no arrows. The edited layer is never
drawn by the plugin.

Arrows start at the first eye-on master (in master order) and are chained head
to tail through the other eye-on masters and brace/bracket layers, ending at
the shape on screen: the edited master or, at a Font Axes slider position,
the interpolated preview.

Each piece has the color of the layer it leaves from, the same color as that
layer's dots.

Nothing is drawn when no other layer has its eye on.
"""

import math
from GlyphsApp import Glyphs, GSOFFCURVE
from AppKit import (NSColor, NSBezierPath, NSAffineTransform,
	NSGraphicsContext, NSCompositingOperationMultiply, NSCompositingOperationScreen)

MIN_DELTA = 0.5  # ignore movements smaller than this (font units)
OUTLINE_WIDTH = 0.5  # eye-on outlines at a Font Axes position, in screen points, like Glyphs' own
ARROW_WIDTH = 1.5  # arrow shaft, in screen points
HEAD_LENGTH = 8.0  # arrow tip, in screen points
HEAD_HALF_WIDTH = 6.0
DOT_RADIUS = 2.0

try:  # the temporary font of a Font Axes slider position (Glyphs 4)
	from GlyphsApp import GSInterpolationFontProxy as _PREVIEW_FONT
except ImportError:
	_PREVIEW_FONT = None


# ── Layer selection ─────────────────────────────────────────────

def sourceGlyph(layer):
	"""(glyph in the real font that `layer` shows, is it a slider preview).

	At a Font Axes slider position Glyphs shows a layer of a temporary
	interpolated font (GSInterpolationFontProxy); its parentFont() is the
	real font, where the masters and their eye icons are.
	"""
	glyph = layer.parent
	font = glyph.parent if glyph is not None else None
	if font is None:
		return None, False
	if _PREVIEW_FONT is not None and isinstance(font, _PREVIEW_FONT):
		real = font.parentFont()
		return (real.glyphs[glyph.name] if real is not None else None), True
	return glyph, False


def relations(layer):
	"""What to draw for `layer`: (eyeLayers, chain, preview).

	eyeLayers: [(eye-on layer, color index, has the edited layer's structure)],
	           empty when no other eye is on.
	chain:     [(eye-on master or brace/bracket layer, color index)] in master
	           order, only those with the edited layer's structure. Arrows run
	           from the first through the others to `layer`.
	preview:   `layer` is a Font Axes slider position (see sourceGlyph).
	"""
	glyph, preview = sourceGlyph(layer)
	if glyph is None:
		return [], [], preview
	# Masters and brace/bracket layers get arrows; other layers don't
	others, extras = [], []
	editedId = layer.layerId
	for l in glyph.layers:
		if (preview or l.layerId != editedId) and l.visible:
			(others if l.isMasterLayer or l.isSpecialLayer else extras).append(l)

	masterIndex = {m.id: i for i, m in enumerate(glyph.parent.masters)}
	# Master order first; a brace/bracket layer sits right after its master
	order = lambda l: (
		masterIndex.get(l.associatedMasterId, len(masterIndex)),
		0 if l.isMasterLayer else 1,
	)
	others.sort(key=order)
	shape = structure(layer)
	eyeLayers = [(l, i, structure(l) == shape) for i, l in enumerate(others + extras)]
	chain = [(l, i) for l, i, matches in eyeLayers[:len(others)] if matches]
	return eyeLayers, chain, preview


def structure(layer):
	"""Node types per path; layers with equal structures interpolate node by node."""
	return [[node.type for node in path.nodes] for path in layer.paths]


# ── Colors ──────────────────────────────────────────────────────

# Apple's system colors (Human Interface Guidelines > Color > System colors),
# used as they are. Each adapts to light and dark mode on its own. After the
# last one the list starts again from the first.
_PALETTE = (
	NSColor.systemTealColor,
	NSColor.systemOrangeColor,
	NSColor.systemPurpleColor,
	NSColor.systemBlueColor,
	NSColor.systemPinkColor,
)
FILL_ALPHA = 0.1  # fill of the first eye-on layer
DIM = 0.5  # with some nodes selected, everything not linked to them is dimmed to this


def eyeLineColor(dark):
	"""The color Glyphs draws eye-on outlines in (Settings). Only read, never changed."""
	key = "GSColorOtherLayersStrokeDark" if dark else "GSColorOtherLayersStroke"
	try:
		return Glyphs.colorDefaults[key]
	except (KeyError, AttributeError):
		return NSColor.grayColor()


def colorForIndex(index):
	"""Palette color for an index; the palette repeats after its last color."""
	return _PALETTE[index % len(_PALETTE)]()


# ── Drawing ─────────────────────────────────────────────────────

def _onCurve(layer):
	"""((path index, node index), node) for each on-curve node; the keys that
	selectedNodes() returns and onCurveNodes() uses must match."""
	for pathIndex, path in enumerate(layer.paths):
		for nodeIndex, node in enumerate(path.nodes):
			if node.type != GSOFFCURVE:
				yield (pathIndex, nodeIndex), node


def selectedNodes(layer):
	"""(path index, node index) of the selected on-curve nodes of the edited layer.

	None when nothing or every node is selected: then nothing is dimmed.
	At a Font Axes slider position the interpolated layer has no selection of
	its own; Glyphs keeps it on a master layer of the real glyph, so read it there.
	"""
	candidates = [layer]
	glyph, preview = sourceGlyph(layer)
	if preview and glyph is not None:
		shape = structure(layer)
		candidates += [l for l in glyph.layers if l.isMasterLayer and structure(l) == shape]
	for source in candidates:
		nodes = list(_onCurve(source))
		selected = {key for key, node in nodes if node.selected}
		if selected:
			return selected if len(selected) < len(nodes) else None
	return None


def xShift(editedLayer, other):
	"""Glyphs centers eye-on layers on the edited layer's width; match it."""
	return (editedLayer.width - other.width) / 2.0


def onCurveNodes(layer, other):
	"""[((path index, node index), x, y)] of the on-curve nodes of `other`,
	as placed in the edited layer's view."""
	shift = xShift(layer, other)
	nodes = []
	for key, node in _onCurve(other):
		p = node.position
		nodes.append((key, p.x + shift, p.y))
	return nodes


def _placedOutlines(layer, eyeLayers):
	"""[(outline, color index)] of the eye-on layers, moved to where Glyphs shows them."""
	placed = []
	for other, colorIndex, _ in eyeLayers:
		outline = other.completeBezierPath
		if outline:
			outline = outline.copy()  # moved below; leave Glyphs' path alone
			move = NSAffineTransform.transform()
			move.translateXBy_yBy_(xShift(layer, other), 0)
			outline.transformUsingAffineTransform_(move)
			placed.append((outline, colorIndex))
	return placed


def drawFill(layer, eyeLayers, focus):
	"""Soft fill of the first eye-on layer from relations(layer), in its color.

	Drawn in the background, under Glyphs' own eye outlines. With focus
	(selectedNodes(layer)) it is dimmed.
	"""
	placed = _placedOutlines(layer, eyeLayers[:1])
	if not placed:
		return
	outline, colorIndex = placed[0]
	colorForIndex(colorIndex).colorWithAlphaComponent_(FILL_ALPHA * (DIM if focus else 1.0)).set()
	outline.fill()


def drawEyeLines(layer, eyeLayers, scale, dark):
	"""Outlines of the eye-on layers in Glyphs' own eye outline color.

	Only needed at a Font Axes slider position, where Glyphs draws none.
	"""
	eyeLineColor(dark).set()
	for outline, _ in _placedOutlines(layer, eyeLayers):
		outline.setLineWidth_(OUTLINE_WIDTH / scale)
		outline.stroke()


def drawRelations(layer, eyeLayers, chain, scale, dark, focus):
	"""Dots and arrows for what relations(layer) returned.

	focus: selectedNodes(layer). Arrows and dots of those nodes stay as they
	are; all other arrows and dots are dimmed.

	Drawn in the foreground with Multiply (Screen on a dark canvas): colors show
	on the empty canvas, but the edited master's outline stays black (white) on top.
	"""
	context = NSGraphicsContext.currentContext()
	context.saveGraphicsState()
	try:
		context.setCompositingOperation_(
			NSCompositingOperationScreen if dark else NSCompositingOperationMultiply)
		r = DOT_RADIUS / scale
		dim = DIM if focus else 1.0
		nodesOf = {}  # each eye-on layer is read once, for its dots and its arrows

		for other, colorIndex, matches in eyeLayers:
			color = colorForIndex(colorIndex)
			nodesOf[other] = nodes = onCurveNodes(layer, other)
			# Node indices only match on layers with the edited layer's structure
			focusedDots, dimmedDots = NSBezierPath.bezierPath(), NSBezierPath.bezierPath()
			for key, x, y in nodes:
				dots = focusedDots if focus is None or (matches and key in focus) else dimmedDots
				dots.appendBezierPathWithOvalInRect_(((x - r, y - r), (2 * r, 2 * r)))
			for dots, alpha in ((focusedDots, 1.0), (dimmedDots, dim)):
				color.colorWithAlphaComponent_(alpha).set()
				dots.fill()

		if chain:
			drawChain([nodesOf[l] for l, _ in chain] + [onCurveNodes(layer, layer)],
				[c for _, c in chain], scale, dim, focus)
	finally:
		context.restoreGraphicsState()


def drawChain(stops, colors, scale, dim, focus):
	"""Arrows through `stops` (on-curve nodes of each eye-on master in order,
	then of the edited layer), head to tail. Each piece has the color of the master it
	leaves from."""
	for nodesFrom, nodesTo, colorIndex in zip(stops, stops[1:], colors):
		# (shafts, heads) for the selected nodes' arrows and for the dimmed rest
		focused = (NSBezierPath.bezierPath(), NSBezierPath.bezierPath())
		dimmed = (NSBezierPath.bezierPath(), NSBezierPath.bezierPath())
		for (key, x0, y0), (_, x1, y1) in zip(nodesFrom, nodesTo):
			if abs(x1 - x0) >= MIN_DELTA or abs(y1 - y0) >= MIN_DELTA:
				addArrow(*(focused if focus is None or key in focus else dimmed),
					x0, y0, x1, y1, scale)
		color = colorForIndex(colorIndex)
		for (shafts, heads), alpha in ((focused, 1.0), (dimmed, dim)):
			color.colorWithAlphaComponent_(alpha).set()
			shafts.setLineWidth_(ARROW_WIDTH / scale)
			shafts.stroke()
			heads.fill()


def addArrow(shafts, heads, x0, y0, x1, y1, scale):
	"""Append one arrow: its shaft to `shafts` (stroked) and head to `heads` (filled)."""
	distance = math.hypot(x1 - x0, y1 - y0)
	ux, uy = (x1 - x0) / distance, (y1 - y0) / distance
	# Stop short of the node at the end so it stays visible
	gap = min(4.0 / scale, distance * 0.3)
	tipX, tipY = x1 - ux * gap, y1 - uy * gap
	length = min(HEAD_LENGTH / scale, distance * 0.6)
	half = length * HEAD_HALF_WIDTH / HEAD_LENGTH
	baseX, baseY = tipX - length * ux, tipY - length * uy

	shafts.moveToPoint_((x0, y0))
	shafts.lineToPoint_((baseX, baseY))
	heads.moveToPoint_((tipX, tipY))
	heads.lineToPoint_((baseX + half * uy, baseY - half * ux))
	heads.lineToPoint_((baseX - half * uy, baseY + half * ux))
	heads.closePath()
