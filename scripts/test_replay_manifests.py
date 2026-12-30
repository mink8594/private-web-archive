#!/usr/bin/env python3
"""Regression tests for dependency-aware MultiWACZ manifest generation."""
import importlib.util, hashlib, json, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("build_replay_manifests",ROOT/"scripts/build_replay_manifests.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)
class ReplayManifestTests(unittest.TestCase):
    def setup_fixture(self,root):
        archives=root/"archives";archives.mkdir()
        (archives/"main.wacz").write_bytes(b"main-wacz")
        (archives/"source.wacz").write_bytes(b"source-wacz")
        index=[{"name":"main.wacz","size":9},{"name":"source.wacz","size":11}]
        quality={"snapshots":[
            {"name":"main.wacz","crawlId":"crawl-main","declaredDependencies":[{"filename":"source.wacz"}],
             "revisitResolution":{"externalSources":["source.wacz"],"unresolvedCount":0}},
            {"name":"source.wacz","crawlId":None,"crawlIds":["crawl-source"],"declaredDependencies":[],
             "revisitResolution":{"externalSources":[],"unresolvedCount":0}}
        ]}
        ip=archives/"index.json";ip.write_text(json.dumps(index))
        qp=archives/"quality-report.json";qp.write_text(json.dumps(quality))
        return archives,ip,qp
    def test_builds_manifest_with_main_and_dependency_and_real_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root);out=archives/"replay-manifests"
            built=MOD.build(archives,ip,qp,out)
            self.assertEqual(built,["main.wacz.json"])
            manifest=json.loads((out/"main.wacz.json").read_text())
            self.assertEqual([x["name"] for x in manifest["resources"]],["main.wacz","source.wacz"])
            self.assertEqual(manifest["resources"][1]["crawlId"],"crawl-source")
            self.assertEqual(manifest["resources"][1]["hash"],hashlib.sha256(b"source-wacz").hexdigest())
            self.assertEqual(manifest["resources"][1]["path"],"../source.wacz")
    def test_refuses_manifest_with_unresolved_revisit_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            data=json.loads(qp.read_text());data["snapshots"][0]["revisitResolution"]["unresolvedCount"]=1
            qp.write_text(json.dumps(data))
            out=archives/"replay-manifests"
            self.assertEqual(MOD.build(archives,ip,qp,out),[])
            self.assertFalse((out/"main.wacz.json").exists())
if __name__=="__main__": unittest.main(verbosity=2)
