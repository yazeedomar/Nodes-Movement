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
from AppKit import NSAppearance, NSAppearanceNameAqua, NSAppearanceNameDarkAqua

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
		# Looked up here, not at import, so a renamed tool class can't stop the plugin from loading
		self.quietTools = []
		for name in ("GlyphsToolText", "GlyphsToolHand"):
			try:
				self.quietTools.append(objc.lookUpClass(name))
			except objc.nosuchclass_error:
				pass

	@objc.python_method
	def background(self, layer):
		# Soft fill of the first eye-on layer, under Glyphs' own eye outlines
		eyeLayers, _, preview = core.relations(layer)
		if not eyeLayers:
			return
		core.drawFill(layer, eyeLayers, self.focusFor(layer, self.showArrows()))
		if preview:  # Glyphs draws no eye outlines at a Font Axes slider position
			core.drawEyeLines(layer, eyeLayers, self.getScale(), self.isDarkCanvas())

	@objc.python_method
	def foreground(self, layer):
		# Dots and arrows on top; the blend mode in drawRelations keeps the
		# edited master's outline visible
		eyeLayers, chain, _ = core.relations(layer)
		if not eyeLayers:
			return
		arrows = self.showArrows()
		core.drawRelations(layer, eyeLayers, chain if arrows else [],
			self.getScale(), self.isDarkCanvas(), self.focusFor(layer, arrows))

	@objc.python_method
	def focusFor(self, layer, arrows):
		"""Selected nodes to focus on; none (no dimming) with the Text or Hand tool."""
		return core.selectedNodes(layer) if arrows else None

	@objc.python_method
	def isDarkCanvas(self):
		"""Glyphs sets the drawing appearance to dark for a dark canvas."""
		names = [NSAppearanceNameAqua, NSAppearanceNameDarkAqua]
		return NSAppearance.currentAppearance().bestMatchFromAppearancesWithNames_(names) == NSAppearanceNameDarkAqua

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
