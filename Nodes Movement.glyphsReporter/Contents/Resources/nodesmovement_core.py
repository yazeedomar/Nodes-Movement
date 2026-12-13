"""
Drawing logic for the Nodes Movement reporter.

Kept separate from plugin.py so it can be rendered and tested without
registering the ReporterPlugin class a second time.

Only layers whose eye icon is on in the Layers panel take part. Their outlines
are drawn here in their color, centered on the edited layer's width just as
Glyphs places them; plugin.py makes Glyphs' own eye outline color transparent
meanwhile, so there is only one line per layer. Eye-on layers that are not
masters or brace/bracket layers (backups etc.) get an outline but no arrows.
The edited layer is never drawn by the plugin.

Arrows start at the first eye-on master (in master order) and are chained head
to tail through the other eye-on masters and brace/bracket layers, ending at
the shape on screen: the edited master or, at a Font Axes slider position
(Glyphs 4), the interpolated preview.

Each piece has the color of the layer it leaves from, the same color as that
layer's outline and dots.

Nothing is drawn when no other layer has its eye on.
"""

import math
import objc
from GlyphsApp import Glyphs, GSOFFCURVE
from AppKit import (NSColor, NSBezierPath, NSKeyedArchiver, NSAffineTransform,
	NSGraphicsContext, NSCompositingOperationMultiply, NSCompositingOperationScreen,
	NSAppearance, NSAppearanceNameAqua, NSAppearanceNameDarkAqua)

MIN_DELTA = 0.5  # ignore movements smaller than this (font units)
OUTLINE_WIDTH = 1.0  # eye-on outlines, in screen points
ARROW_WIDTH = 1.5  # arrow shaft, in screen points
HEAD_LENGTH = 8.0  # arrow tip, in screen points
HEAD_HALF_WIDTH = 6.0
DOT_RADIUS = 2.0

try:  # the temporary font of a Font Axes slider position (Glyphs 4)
	_PREVIEW_FONT = objc.lookUpClass("GSInterpolationFontProxy")
except objc.nosuchclass_error:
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
	"""What to draw for `layer`: (outlines, chain).

	outlines: [(eye-on layer, color index, has the edited layer's structure)],
	          empty when no other eye is on.
	chain:    [(eye-on master or brace/bracket layer, color index)] in master
	          order, only those with the edited layer's structure. Arrows run
	          from the first through the others to `layer`.
	"""
	glyph, preview = sourceGlyph(layer)
	if glyph is None:
		return [], []
	# Masters and brace/bracket layers get arrows; other layers only an outline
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
	outlines = [(l, i, structure(l) == shape) for i, l in enumerate(others + extras)]
	chain = [(l, i) for l, i, matches in outlines[:len(others)] if matches]
	return outlines, chain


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
OUTLINE_ALPHA = 0.5  # outlines stay lighter than the arrows
FILL_ALPHA = 0.1  # fill of the first eye-on layer only, so fills never overlap
DIM = 0.5  # with some nodes selected, everything not linked to them is dimmed to this
# System colors resolve under these, so they follow Glyphs' canvas, not the app
_LIGHT = NSAppearance.appearanceNamed_(NSAppearanceNameAqua)
_DARK = NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua)


def colorForIndex(index):
	"""Palette color for an index; the palette repeats after its last color."""
	return _PALETTE[index % len(_PALETTE)]()


# ── Glyphs' own eye-outline color ───────────────────────────────
# Glyphs draws eye-on layers with one global color (Settings > Appearance).
# While the plugin draws its colored outlines, that color is set to transparent;
# the user's value is kept under SAVED_KEY and put back by restoreEyeColor().

EYE_COLOR_KEYS = ("GSColorOtherLayersStroke", "GSColorOtherLayersStrokeDark")
SAVED_KEY = "com.yazeedomar.NodesMovement.savedEyeColor"
# Cached so the per-redraw calls don't read the defaults each time
_hidden = Glyphs.defaults[SAVED_KEY] is not None


def eyeColorHidden():
	return _hidden


def hideEyeColor():
	global _hidden
	if _hidden:
		return False
	_hidden = True
	# Only keys the user has set; restoreEyeColor() removes the others again
	Glyphs.defaults[SAVED_KEY] = {key: Glyphs.defaults[key] for key in EYE_COLOR_KEYS
		if Glyphs.defaults[key] is not None}
	clear = NSKeyedArchiver.archivedDataWithRootObject_(NSColor.clearColor())
	for key in EYE_COLOR_KEYS:
		Glyphs.defaults[key] = clear
	return True


def restoreEyeColor():
	global _hidden
	if not _hidden:
		return
	_hidden = False
	saved = Glyphs.defaults[SAVED_KEY] or {}
	for key in EYE_COLOR_KEYS:
		Glyphs.defaults[key] = saved.get(key)  # None removes the key
	Glyphs.defaults[SAVED_KEY] = None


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


def drawRelations(layer, outlines, chain, scale, dark, focus):
	"""Draw what relations(layer) returned.

	focus: selectedNodes(layer). Arrows and dots of those nodes stay as they
	are; all other arrows, dots and outlines are dimmed.

	Drawn in the foreground with Multiply (Screen on a dark canvas): colors show
	on the empty canvas, but the edited master's outline stays black (white) on top.
	"""
	context = NSGraphicsContext.currentContext()
	context.saveGraphicsState()
	appearance = NSAppearance.currentAppearance()
	NSAppearance.setCurrentAppearance_(_DARK if dark else _LIGHT)
	try:
		context.setCompositingOperation_(
			NSCompositingOperationScreen if dark else NSCompositingOperationMultiply)
		r = DOT_RADIUS / scale
		dim = DIM if focus else 1.0
		nodesOf = {}  # each eye-on layer is read once, for its dots and its arrows

		for position, (other, colorIndex, matches) in enumerate(outlines):
			color = colorForIndex(colorIndex)
			outline = other.completeBezierPath
			if outline:
				context.saveGraphicsState()
				move = NSAffineTransform.transform()
				move.translateXBy_yBy_(xShift(layer, other), 0)
				move.concat()
				if position == 0:
					color.colorWithAlphaComponent_(FILL_ALPHA * dim).set()
					outline.fill()
				# Replaces Glyphs' own eye outline, which the plugin makes transparent
				color.colorWithAlphaComponent_(OUTLINE_ALPHA * dim).set()
				outline.setLineWidth_(OUTLINE_WIDTH / scale)
				outline.stroke()
				context.restoreGraphicsState()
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
		NSAppearance.setCurrentAppearance_(appearance)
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
