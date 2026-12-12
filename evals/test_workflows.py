"""Small public fixtures. The tests need no private data, network, model or GPU."""
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]
SKILLS=ROOT/"skills"
for name in ("skill-auditor","shared-skill-index","blog-publish","obsidian-notes","academic-review","voice-production"):
    sys.path.insert(0,str(SKILLS/name/"scripts"))
sys.path.insert(0,str(ROOT/"tools"))
from audit import check, compare as benchmark
from catalog import public, search
from compare import compare
from directory import inventory
from inspect_note import inspect_note
from preview import changes
from voice import phrases


class Workflows(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_package(self):
        self.assertEqual(check(SKILLS)["errors"],[])
        records=inventory(SKILLS)
        self.assertEqual(json.loads((ROOT/"catalog.json").read_text("utf8")),records)
        for record in records:
            self.assertEqual(record["files"],sorted(record["files"]))

    def test_new_skill_appears(self):
        folder=self.root/"example"
        folder.mkdir()
        (folder/"SKILL.md").write_text("---\nname: example\ndescription: Example.\n---\n# 新技能\n", "utf8")
        self.assertEqual(inventory(self.root)[0]["title"],"新技能")

    def test_chinese_queries(self):
        for tag,expected in {"健身":"fitness-video-production","旁白":"voice-production",
                             "笔记":"obsidian-notes","博客":"blog-publish","论文校对":"academic-review",
                             "技能评测":"skill-auditor","技能查找":"shared-skill-index"}.items():
            with self.subTest(query=tag):
                self.assertEqual(search(public(),tag)[0][2],expected)

    def test_keep_distinct_origins(self):
        items=[dict(name="slides",path="a",group="全局共享"),dict(name="slides",path="b",group="Agent 专用版本")]
        hits=search(items+items,"幻灯片")
        self.assertEqual(len(hits),1)
        self.assertEqual(len(hits[0][-1]),2)

    def test_detect_bad_directory(self):
        for name in ("sample","alias"):
            folder=self.root/name
            folder.mkdir()
            (folder/"SKILL.md").write_text("---\nname: sample\ndescription: Example.\n---\n# Example\n","utf8")
        self.assertTrue(any("Duplicate" in issue for issue in check(self.root)["errors"]))

    def test_note(self):
        note=self.root/"notes.md"
        note.write_text("![[a.png]] [[missing]] [other](../out) [[duplicate]]", "utf8")
        (self.root/"a.png").touch()
        for name in ("one","two"):
            (self.root/name).mkdir()
            (self.root/name/"duplicate.md").touch()
        out=inspect_note(self.root,note)
        self.assertEqual(out["targets"],["a.png"])
        self.assertEqual([x["reason"] for x in out["issues"]],["missing","outside vault","ambiguous"])

    def test_release_keeps_staged_state(self):
        def git(*args):
            return subprocess.check_output(["git","-C",str(self.root),*args])
        git("init","-q")
        for file in ("draft.md","article.md"):
            (self.root/file).touch()
        git("add","draft.md")
        before=git("status","--porcelain")
        self.assertEqual(changes(self.root,["article.md"])["stagedOutside"],["draft.md"])
        self.assertEqual(before,git("status","--porcelain"))

    def test_citation_counts(self):
        self.assertEqual(compare(r"0.5 m \cite{a}",r"0.5m \cite{a}"),[])
        self.assertEqual(len(compare(r"10% \cite{a}",r"12% \cite{b}")),4)

    def test_original_voice_preserved(self):
        slots=[dict(role="source"),dict(role="narrator",startFrame=40,endFrame=90,captions=[[42,84,"讲解"]])]
        self.assertEqual(list(phrases(dict(segments=slots))),[(42,84,"讲解")])
        slots[1]["endFrame"]=80
        with self.assertRaises(ValueError):
            list(phrases(dict(segments=slots)))

    def test_benchmark_with_unknown_tokens(self):
        old=[dict(task="one",seconds=5,passed=True)]
        new=[dict(task="one",seconds=2,passed=False)]
        report=benchmark(old,new)
        self.assertIsNone(report["current"]["tokens"])
        self.assertEqual(report["regressions"],["one"])
        with self.assertRaises(ValueError):
            benchmark(old,[dict(task="two",seconds=2,passed=True)])
