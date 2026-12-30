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
    def test_includes_declared_and_revisit_dependencies_recursively_in_deterministic_order(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            (archives/"third.wacz").write_bytes(b"third-wacz")
            (archives/"fourth.wacz").write_bytes(b"fourth-wacz")
            index=json.loads(ip.read_text())
            index.extend([{"name":"third.wacz","size":10},{"name":"fourth.wacz","size":11}])
            ip.write_text(json.dumps(index))
            quality=json.loads(qp.read_text())
            source=quality["snapshots"][1]
            source["declaredDependencies"]=[{"filename":"third.wacz"}]
            source["revisitResolution"]["externalSources"]=["fourth.wacz"]
            quality["snapshots"].extend([
                {"name":"third.wacz","crawlId":"crawl-third","declaredDependencies":[],"revisitResolution":{"externalSources":[],"unresolvedCount":0}},
                {"name":"fourth.wacz","crawlId":"crawl-fourth","declaredDependencies":[],"revisitResolution":{"externalSources":[],"unresolvedCount":0}},
            ])
            qp.write_text(json.dumps(quality))
            out=archives/"replay-manifests"
            built=MOD.build(archives,ip,qp,out)
            self.assertEqual(built,["main.wacz.json","source.wacz.json"])
            manifest=json.loads((out/"main.wacz.json").read_text())
            self.assertEqual([x["name"] for x in manifest["resources"]],[
                "main.wacz","fourth.wacz","third.wacz","source.wacz"
            ])

    def test_uses_explicit_index_crawl_ids_when_wacz_has_no_crawlids_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            index=json.loads(ip.read_text())
            index[0]["crawlId"]="crawl-main-exact"
            index[1]["crawlId"]="crawl-source-exact"
            ip.write_text(json.dumps(index))
            quality=json.loads(qp.read_text())
            for snapshot in quality["snapshots"]:
                snapshot["crawlId"]=None;snapshot["crawlIds"]=[]
            qp.write_text(json.dumps(quality))
            built=MOD.build(archives,ip,qp,archives/"replay-manifests")
            self.assertEqual(built,["main.wacz.json"])
            manifest=json.loads((archives/"replay-manifests"/"main.wacz.json").read_text())
            self.assertEqual([x["crawlId"] for x in manifest["resources"]],[
                "crawl-main-exact","crawl-source-exact"
            ])

    def test_does_not_invent_missing_crawl_id_and_removes_stale_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            quality=json.loads(qp.read_text())
            quality["snapshots"][1]["crawlIds"]=[]
            qp.write_text(json.dumps(quality))
            out=archives/"replay-manifests";out.mkdir()
            stale=out/"main.wacz.json";stale.write_text('{"resources":[]}')
            self.assertEqual(MOD.build(archives,ip,qp,out),[])
            self.assertFalse(stale.exists())

    def test_refuses_ambiguous_source_crawl_ids_without_index_disambiguation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            quality=json.loads(qp.read_text())
            quality["snapshots"][1]["crawlId"]=None
            quality["snapshots"][1]["crawlIds"]=["crawl-a","crawl-b"]
            qp.write_text(json.dumps(quality))
            out=archives/"replay-manifests";out.mkdir()
            stale=out/"main.wacz.json";stale.write_text('{"resources":[]}')
            self.assertEqual(MOD.build(archives,ip,qp,out),[])
            self.assertFalse(stale.exists())

    def test_rejects_quality_snapshot_path_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            quality=json.loads(qp.read_text())
            quality["snapshots"][0]["name"]="../outside.wacz"
            qp.write_text(json.dumps(quality))
            with self.assertRaisesRegex(ValueError,"invalid or unindexed quality snapshot"):
                MOD.build(archives,ip,qp,archives/"replay-manifests")

    def test_refuses_manifest_with_unresolved_revisit_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archives,ip,qp=self.setup_fixture(root)
            data=json.loads(qp.read_text());data["snapshots"][0]["revisitResolution"]["unresolvedCount"]=1
            qp.write_text(json.dumps(data))
            out=archives/"replay-manifests"
            self.assertEqual(MOD.build(archives,ip,qp,out),[])
            self.assertFalse((out/"main.wacz.json").exists())
if __name__=="__main__": unittest.main(verbosity=2)
