import unittest
from types import SimpleNamespace as NS
from managed_script_index import script_identity,assembly_filename,match_managed_type

def row(ns,name,*methods):
    return NS(TypeName=name,TypeNamespace=ns,MethodList=[NS(row=NS(Name=x)) for x in methods])

class ScriptIndexTests(unittest.TestCase):
    def test_identity_and_lifecycle(self):
        ident=script_identity({"m_AssemblyName":"Generic.Example","m_Namespace":"Example","m_ClassName":"Startup"})
        self.assertEqual(assembly_filename(ident),"Generic.Example.dll")
        flags=match_managed_type([row("Other","Startup","Start"),row("Example","Startup","Awake","Update")],ident)
        self.assertTrue(flags["Awake"])
        self.assertTrue(flags["Update"])
        self.assertFalse(flags["Start"])
    def test_invalid(self):
        ident=script_identity({"m_AssemblyName":"../file","m_Namespace":"","m_ClassName":"Startup"})
        with self.assertRaises(ValueError): assembly_filename(ident)
        with self.assertRaises(ValueError): match_managed_type([],ident)
        with self.assertRaises(ValueError): match_managed_type([row("","Startup"),row("","Startup")],ident)
        with self.assertRaises(ValueError): script_identity({})
