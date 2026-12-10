import contextlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_dialoguer_resource as p


def ptr(fid,pid):
    return {"m_FileID":fid,"m_PathID":pid}


def payload():
    return {"globals":{key:{"variables":[{"id":3,"name":"private-key","variable":"private-input"}]}
                         for key in p.BANKS},"dialogues":[{}],"themes":{"themes":[{}]}}


class DialoguerResourceTests(unittest.TestCase):
    def test_unknown_schema_exception_is_replaced_by_fixed_phase(self):
        with self.assertRaisesRegex(p.DialoguerResourceError, "^dialoguer_script_payload_decode_unverified$"):
            with p.resource_phase("dialoguer_script_payload_decode_unverified"):
                raise ValueError("private-payload-must-not-escape")
        with self.assertRaisesRegex(p.DialoguerResourceError, "^dialoguer_unresolved_scoped_pointer$"):
            with p.resource_phase("dialoguer_script_payload_decode_unverified"):
                raise p.DialoguerResourceError("dialoguer_unresolved_scoped_pointer")

    def test_case_and_duplicate_namespace_not_silently_collapsed(self):
        node=("globalgamemanagers",7)
        target=ptr(1,123)
        self.assertEqual(p.lookup_resource([(node,{"m_Container":[[p.RESOURCE,target]]})],
                                           p.RESOURCE),(node,target))
        for rows in ([["Dialoguer_data_object",target]],[[p.RESOURCE,target],[p.RESOURCE,target]],
                     {p.RESOURCE:target}):
            with self.assertRaises(p.DialoguerResourceError):
                p.lookup_resource([(node,{"m_Container":rows})],p.RESOURCE)

    def test_loader_binds_container_and_script_in_scoped_original_files(self):
        with tempfile.TemporaryDirectory() as temp:
            data=Path(temp)
            managers,resources=(data/n for n in ("globalgamemanagers","resources.assets"))
            managers.touch()
            resources.touch()
            env={}
            def add(path,records,externals):
                serialized=Row(name=path.name,unity_version="2017.4.9f1",externals=externals)
                objects=[Row(assets_file=serialized,path_id=pid,type=Row(name=kind),
                             read_typetree=lambda check_read,data=body:data) for pid,kind,body in records]
                env[str(path)]=Row(file=serialized,objects=objects)
            s={"m_AssemblyName":p.GAME,"m_Namespace":p.WRAPPER[0],"m_ClassName":p.WRAPPER[1]}
            add(managers,[(7,"ResourceManager",{"m_Container":[[p.RESOURCE,ptr(1,123)]]})],
                [Row(path=resources.name,guid=bytes(16),type=0)])
            add(resources,[(123,"MonoBehaviour",{"m_GameObject":ptr(0,0),"m_Script":ptr(0,8),
                                                "data":payload()}),(8,"MonoScript",s)],[])
            store=p.Resources(data,env.__getitem__)
            owner,pointer=p.lookup_resource(store.manager_trees(),p.RESOURCE)
            exact=store.wrapper(owner,pointer)
            report=p.authored_payload(exact)
            self.assertEqual(report["variables"],dict.fromkeys(p.BANKS,1))
            self.assertNotIn("127",repr(report))
            self.assertNotIn("private-input",repr(report))
            self.assertFalse(report["covers_serialized_runtime_state"])
            s["m_Namespace"]="foreign"
            with self.assertRaisesRegex(p.DialoguerResourceError,"wrapper_script"):
                store.wrapper(owner,pointer)

    def test_failure_output_sanitized(self):
        with patch.object(p,"read_original",side_effect=RuntimeError("original private marker")):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(p.main(["install","audit"]),1)
            self.assertIn("unverified",out.getvalue())
            self.assertNotIn("original private marker",out.getvalue())

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_INSTALL_ROOT") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "needs original Resources and linked assemblies")
    def test_original_dialoguer_resource_lookup_and_payload(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        status=io.StringIO()
        with contextlib.redirect_stdout(status):
            rc=p.main([os.environ["CUPHEAD_ORIGINAL_INSTALL_ROOT"],str(audit)])
        if rc!=0:
            self.fail(status.getvalue())
        self.assertIn("verified_original_dialoguer_resource_input",status.getvalue())
