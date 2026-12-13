# encoding: utf-8

###########################################################################################################
#
#
# Reporter Plugin
#
# Read the docs:
# https://github.com/schriftgestalt/GlyphsSDK/tree/master/Python%20Templates/Reporter
#
#
###########################################################################################################


import objc
from GlyphsApp import Glyphs
from GlyphsApp.plugins import ReporterPlugin
from AppKit import NSTimer, NSNotificationCenter, NSApplicationWillTerminateNotification

import nodesmovement_core as core

class NodesMovement(ReporterPlugin):

	@objc.python_method
	def settings(self):
		self.menuName = Glyphs.localize({
			'en': 'Nodes Movement',
			'de': 'Knotenbewegung',
			'fr': 'Mouvement des nœuds',
			'es': 'Movimiento de nodos',
			'pt': 'Movimento de nós',
		})
		self.observedLayers = []
		# Looked up here, not at import, so a renamed tool class can't stop the plugin from loading
		self.quietTools = []
		for name in ("GlyphsToolText", "GlyphsToolHand"):
			try:
				self.quietTools.append(objc.lookUpClass(name))
			except objc.nosuchclass_error:
				pass

	@objc.python_method
	def start(self):
		# Put Glyphs' eye-outline color back if Glyphs quit while it was hidden
		core.restoreEyeColor()
		NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
			self, "applicationWillTerminate:", NSApplicationWillTerminateNotification, None)
		# Reporters get no "switched off" call, so check once a second
		self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
			1.0, self, "checkActive:", None, True)
		self.timer.setTolerance_(0.5)

	@objc.python_method
	def foreground(self, layer):
		# Foreground, because Glyphs paints its eye outlines over the background.
		# The blend mode in drawRelations keeps the edited master's outline on top.
		self.watchEyes(layer)
		if core.hideEyeColor():  # first draw: hide Glyphs' eye outlines, we draw our own
			Glyphs.redraw()
		outlines, chain = core.relations(layer)
		if not outlines:
			return
		if self.showArrows():
			focus = core.selectedNodes(layer)
		else:
			chain, focus = [], None  # Text/Hand tool: keep the outlines, no arrows, no dimming
		core.drawRelations(layer, outlines, chain, self.getScale(), self.isDarkCanvas(), focus)

	def checkActive_(self, timer):
		active = self in Glyphs.activeReporters
		if core.eyeColorHidden() and not active:
			core.restoreEyeColor()
			Glyphs.redraw()
		# Let go of the observed layers once the plugin is off or their font closed
		if self.observedLayers and (not active or not self.observedFontIsOpen()):
			self.unwatchEyes()

	@objc.python_method
	def observedFontIsOpen(self):
		try:
			font = self.observedLayers[0].parent.parent
		except Exception:
			return False
		return font in Glyphs.fonts

	@objc.python_method
	def isDarkCanvas(self):
		try:
			return bool(self.controller.graphicView().drawDark())
		except Exception:
			return False

	def applicationWillTerminate_(self, notification):
		core.restoreEyeColor()

	# ── Live update when an eye icon is toggled ──────────────

	@objc.python_method
	def watchEyes(self, layer):
		"""Observe the eye (visible) of every layer of the current glyph."""
		glyph, _ = core.sourceGlyph(layer)  # the real glyph, also in Font Axes preview
		layers = list(glyph.layers) if glyph is not None else []
		if [l.layerId for l in layers] == [l.layerId for l in self.observedLayers]:
			return
		self.unwatchEyes()
		for l in layers:
			l.addObserver_forKeyPath_options_context_(self, "visible", 0, None)
		self.observedLayers = layers

	@objc.python_method
	def unwatchEyes(self):
		for l in self.observedLayers:
			try:
				l.removeObserver_forKeyPath_(self, "visible")
			except Exception:
				pass
		self.observedLayers = []

	def observeValueForKeyPath_ofObject_change_context_(self, keyPath, obj, change, context):
		Glyphs.redraw()

	# ─────────────────────────────────────────────────────────

	@objc.python_method
	def showArrows(self):
		"""No arrows while the Text or Hand tool is active."""
		try:
			windowController = self.controller.view().window().windowController()
			tool = windowController.toolDrawDelegate()
		except Exception:
			return True
		return tool is None or not any(tool.isKindOfClass_(c) for c in self.quietTools)

	@objc.python_method
	def __file__(self):
		"""Please leave this method unchanged"""
		return __file__
