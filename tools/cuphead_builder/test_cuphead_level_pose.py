import unittest

try:
    from .cuphead_level_pose import extract_private_veggies_anchor_pose, summarize_veggies_anchor_pose
except ImportError:
    from cuphead_level_pose import extract_private_veggies_anchor_pose, summarize_veggies_anchor_pose


def ref(field, key, kind, file_id=0, status="resolved_local", **extra):
    return dict(field=field,path_id=key,target_type=kind,file_id=file_id,status=status,**extra)


def original_like():
    def owner(key, transform, include_script=False):
        refs = [ref("/m_Component/0/component",transform,"Transform")]
        if include_script:
            refs.append(ref("/m_Component/1/component",40,"MonoBehaviour"))
        return dict(path_id=key,type="GameObject",status="decoded",references=refs)

    def transform(key, owner_key, root=False):
        refs = [ref("/m_GameObject",owner_key,"GameObject")]
        if root:
            refs += [ref("/m_Father",0,None,status="null"),ref("/m_Children/0",10,"Transform")]
        else:
            refs.append(ref("/m_Father",11,"Transform"))
        pose = dict(m_LocalPosition=dict(x=0.,y=0.,z=0.),m_LocalRotation=dict(x=0.,y=0.,z=0.,w=1.),
                    m_LocalScale=dict(x=1.,y=1.,z=1.))
        return dict(path_id=key,type="Transform",status="decoded",references=refs,fields=pose)

    leaf = transform(10,20)
    root = transform(11,21,root=True)
    level = dict(path_id=40,type="MonoBehaviour",status="script_generated",
                 references=[ref("/m_GameObject",20,"GameObject"),
                             ref("/m_Script",90,"MonoScript",file_id=1,status="resolved_external",target_file="other")])
    script = dict(path_id=90,file="other",type="MonoScript",
                  fields=dict(m_ClassName="VeggiesLevel",m_Namespace="",m_AssemblyName="Assembly-CSharp.dll"))
    return [leaf,root,owner(20,10,True),owner(21,11),level], {"nodes":[script]}, [
        dict(transform_path_id=11,owner_path_id=21,parent_index=None),
        dict(transform_path_id=10,owner_path_id=20,parent_index=0)]


class LevelPoseTests(unittest.TestCase):
    def test_exact_binary32_words_and_private_summary(self):
        nodes, closure, rows = original_like()
        result = summarize_veggies_anchor_pose("level12",nodes,closure,rows)
        self.assertEqual(result, {"status":"verified_authored_veggies_collider_anchor_ancestry",
                                  "depth":2,"all_authored_bases_identity":True,
                                  "all_authored_trs_exact_identity":True,"covers_live_pose":False})
        nodes[0]["fields"]["m_LocalPosition"]["x"] = -0.
        private = extract_private_veggies_anchor_pose("level12",nodes,closure,rows)
        self.assertEqual([r["transform_path_id"] for r in private], [11,10])
        self.assertEqual(private[1]["local_position_words"][0], 0x80000000)
        report = summarize_veggies_anchor_pose("level12",nodes,closure,rows)
        self.assertTrue(report["all_authored_bases_identity"])
        self.assertFalse(report["all_authored_trs_exact_identity"])

    def test_rejects_noncanonical_root_ownership_and_bad_pose(self):
        for mutate, status in (
                (lambda n: n[1]["references"][1].update(file_id=1),"unverified_authored_transform_root"),
                (lambda n: n[2]["references"].pop(),"unverified_veggies_anchor_script_owner"),
                (lambda n: n[1]["references"].pop(),"nonreciprocal_authored_transform_parent"),
                (lambda n: n[0]["fields"]["m_LocalPosition"].update(x=float("nan")),"invalid_authored_float_pose"),
        ):
            nodes, closure, rows = original_like()
            mutate(nodes)
            self.assertEqual(summarize_veggies_anchor_pose("level12",nodes,closure,rows),
                             {"status":status,"covers_live_pose":False})
