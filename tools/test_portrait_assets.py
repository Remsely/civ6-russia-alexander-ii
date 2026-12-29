"""Regression checks for loaded scenes, not Blender file addresses."""
from copy import deepcopy
from types import SimpleNamespace as Record
import unittest

from portrait_assets import digest, differences, tree_data


class AssetComparison(unittest.TestCase):
    def setUp(self):
        self.base = {k: {"item": 1} for k in (
            "objects", "meshes", "curves", "actions", "images", "materials", "node_groups")}
        self.base["views"] = dict.fromkeys(("WORK", "PORTRAIT", "AUDIENCE"), [1, 144])
        self.copy = deepcopy(self.base)

    def test_equal_but_incomplete(self):
        self.assertEqual(list(differences(self.base, self.copy)), [])
        del self.base["views"]["WORK"]
        with self.assertRaisesRegex(ValueError, "scene"):
            list(differences(self.base, self.base))
        with self.assertRaisesRegex(ValueError, "inventory"):
            list(differences({}, {}))

    def test_reports_specific_changes(self):
        self.copy["meshes"]["orphan"] = 0
        self.copy["images"]["item"] = 2
        self.copy["actions"]["item"] = 3
        self.assertEqual(list(differences(self.base, self.copy)),
                         [["actions", "item"], ["images", "item"], ["meshes", "orphan"]])

    def test_links_and_socket_changes(self):
        socket = Record(identifier="color", default_value=[1, 0, 0])
        node = Record(bl_rna=Record(properties=[]), name="surface", bl_idname="test",
                      inputs=[socket], outputs=[])
        edge = Record(from_node=Record(name="color"), from_socket=Record(identifier="output"),
                      to_node=node, to_socket=socket, is_muted=False)
        graph = Record(nodes=[node], links=[edge])
        baseline = digest(tree_data(graph))
        edge.is_muted = True
        self.assertNotEqual(baseline, digest(tree_data(graph)))
        edge.is_muted = False
        socket.default_value[1] = 1
        self.assertNotEqual(baseline, digest(tree_data(graph)))
