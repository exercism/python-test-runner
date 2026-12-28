import unittest as ut
from unittest import TestCase as Case

from example_source_class_aliases import echo


class Before(object):
    def test_direct_import_alias(self):
        return "not a collected test"


class DirectAliasTest(Case):
    def test_direct_import_alias(self):
        self.assertEqual(echo("direct"), "direct")


class ModuleAliasTest(ut.TestCase):
    def test_module_import_alias(self):
        self.assertEqual(echo("module"), "module")


class After:
    def test_module_import_alias(self):
        return "not a collected test"
