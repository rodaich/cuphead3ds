import unittest
from managed_native_layout import plan_payload

class LayoutTests(unittest.TestCase):
    def test_opaque_and_typed_fields(self):
        rows=[("a","A::flag","0602"),("b","A::number","0609"),("c","A::opaque","061c"),
              ("d","A::object","061204"),("e","A::last","0608")]
        size,slots=plan_payload(rows,{"0x02000001":"A"})
        self.assertEqual(size,20)
        self.assertEqual({k:v[2] for k,v in slots.items()},{"a":0,"b":4,"d":12,"e":16})
    def test_array_fields_are_reserved_not_accessible(self):
        rows=[("a","A::flag","0602"),("b","A::array","061d08"),
              ("c","A::nested","061d1d1204"),("d","A::end","0608")]
        size,slots=plan_payload(rows,{})
        self.assertEqual(size,16)
        self.assertEqual({k:v[2] for k,v in slots.items()},{"a":0,"d":12})
        for bad in ("061d","061d0808","061d1200","061d10"):
            with self.assertRaises(ValueError): plan_payload([("x","A::x",bad)],{})
    def test_empty_and_invalid(self):
        self.assertEqual(plan_payload([],{}),(4,{}))
        for row in [("a","A::float64","060d"),("a","A::array","061d01"),("a","A::bad","0612")]:
            with self.assertRaises(ValueError):
                plan_payload([row],{})
        with self.assertRaises(ValueError): plan_payload([("a","a","0608"),("a","a","0608")],{})
