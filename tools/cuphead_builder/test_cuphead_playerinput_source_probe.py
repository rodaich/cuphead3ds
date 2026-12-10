"""Synthetic source-report gates; no original installation required."""
import io
from contextlib import redirect_stdout, redirect_stderr
import unittest
from unittest.mock import patch
try:
    from . import cuphead_playerinput_source_probe as probe
except ImportError:
    import cuphead_playerinput_source_probe as probe


class PlayerInputSourceProbeTests(unittest.TestCase):
    def test_entire_base_and_derived_verified(self):
        classes=[]
        fields={}
        for idx,(owner,name) in enumerate(((probe.BASE,"AbstractMonoBehaviour"),(probe.PLAYER,"PlayerInput"))):
            key="0x04001111" if idx==0 else probe.CAMERA
            short_name="testField" if idx==0 else "cameraTransform"
            data=dict(metadata_token=key,name=short_name,signature_hex="06120d",flags="fdStatic  False")
            classes.append(dict(assembly=probe.ASSEMBLY,metadata_token=owner,full_name=name,
                                field_metadata=[data,dict(data,flags="fdStatic True")]))
            fields[key]=dict(owner_token=owner,symbol=name+"::"+short_name,signature_hex="06120d")
        layout=dict(fields=fields,inherited_prefixes={probe.PLAYER:probe.BASE},engine_root_payload_prefix=0)
        self.assertEqual(probe.verify_coverage(layout,{"classes":classes}),2)
        fields.pop("0x04001111")
        with self.assertRaises(probe.ProbeError):
            probe.verify_coverage(layout,{"classes":classes})

    def test_camera_selection_never_invents_runtime_target(self):
        row=dict(field_token=probe.CAMERA,declaring_type_token=probe.PLAYER,slot=(12,16),
                 target_kind="internal",template_target=("private",8,"Transform"))
        self.assertEqual(probe.summarize_camera({"private_bindings":[row]}),"verified_internal")
        row.update(target_kind="null",template_target=None)
        self.assertEqual(probe.summarize_camera({"private_bindings":[row]}),"verified_explicit_null")
        self.assertEqual(probe.summarize_camera({"private_bindings":[]}),"not_verified")
        row["slot"]=None
        with self.assertRaises(probe.ProbeError):
            probe.summarize_camera({"private_bindings":[row]})

    def test_cli_prints_counts_and_scrubs_unexpected_errors(self):
        out,err=io.StringIO(),io.StringIO()
        args=["private-path","private-metadata","private-assembly","--require-authored-camera"]
        with patch.object(probe,"run_probe",return_value={
                "verified_instance_fields":3,"authored_camera":"not_verified"}):
            with redirect_stdout(out):
                self.assertEqual(probe.main(args),1)
        self.assertNotIn("private",out.getvalue())
        with patch.object(probe,"run_probe",side_effect=ValueError("secret-raw-path")):
            with redirect_stderr(err):
                self.assertEqual(probe.main(args),1)
        self.assertNotIn("secret",err.getvalue())
        with patch.object(probe,"run_probe",side_effect=probe.PlayerInputLayoutError("player_layout_wrong_inline_enum_storage")):
            with redirect_stderr(err):
                self.assertEqual(probe.main(args),1)
        self.assertIn("player_layout_wrong_inline_enum_storage",err.getvalue())


if __name__=="__main__":
    unittest.main()
