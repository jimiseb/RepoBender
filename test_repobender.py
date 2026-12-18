import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from repobender import export_svg
from repository import Commit, Snapshot, git, lane_layout, scan


class RepoBenderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def commit(self, repo, subject):
        git(repo, "-c", "user.name=RepoBender Test", "-c", "user.email=test@example.invalid", "-c",
            "commit.gpgsign=false", "commit", "--allow-empty", "-m", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    def test_remote_divergence_and_snapshot(self):
        git(self.root, "init", "--bare", "-b", "main", "remote.git")
        git(self.root, "init", "-b", "main", "writer")
        writer = self.root / "writer"
        remote = self.root / "remote.git"
        git(writer, "remote", "add", "origin", str(remote))
        base = self.commit(writer, "Base")
        git(writer, "push", "-u", "origin", "main")
        git(self.root, "clone", str(remote), "reader")
        reader = self.root / "reader"
        self.assertEqual((scan(reader, False).ahead, scan(reader, False).behind), (0, 0))

        earlier = self.commit(reader, "Local only")
        head = self.commit(reader, "Local <&> HEAD")
        remote_tip = self.commit(writer, "Published")
        git(writer, "push")
        cached = scan(reader, False)
        self.assertEqual((cached.ahead, cached.behind), (2, 0))
        graph = scan(reader, True)
        self.assertEqual((graph.ahead, graph.behind), (2, 1))
        self.assertEqual(graph.remote_state, "Remote-tracking refs refreshed")
        self.assertEqual(graph.head, head)
        self.assertEqual(graph.trunk, "refs/remotes/origin/main")
        self.assertEqual(set(graph.pending), {earlier, head})
        layout = lane_layout(graph)
        self.assertEqual([layout.lanes[sha] for sha in (base, remote_tip, earlier, head)], [0, 0, 1, 1])

        saved = self.root / "reader.repo-bend"
        graph.save(saved)
        self.assertEqual(Snapshot.load(saved), graph)
        exported = self.root / "reader.svg"
        export_svg(exported, graph, layout)
        tree = ET.parse(exported)
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertIn("Local <&> HEAD", [text.text for text in tree.findall("s:text", ns)])
        borders = {(rect.get("stroke"), rect.get("stroke-dasharray")) for rect in tree.findall("s:rect", ns)}
        self.assertIn(("#d52230", "4 3"), borders)
        self.assertIn(("#182530", "4 3"), borders)
        self.assertIn(("#078828", None), borders)

        git(reader, "remote", "set-url", "origin", str(self.root / "nonexistent.git"))
        failed_refresh = scan(reader, True)
        self.assertTrue(failed_refresh.remote_state.startswith("Fetch failed"))
        self.assertEqual(failed_refresh.refs, graph.refs)

    def test_empty_and_detached_worktrees(self):
        git(self.root, "init", "-b", "main")
        empty = scan(self.root)
        self.assertListEqual(empty.commits, [])
        self.assertIsNone(empty.head)
        base = self.commit(self.root, "Base")
        git(self.root, "switch", "--detach", base)
        head = self.commit(self.root, "Detached")
        detached = scan(self.root)
        self.assertIsNone(detached.branch)
        self.assertEqual(detached.head, head)
        self.assertEqual(set(detached.pending), {base, head})

    def test_merging_releases_lane_for_later_branch(self):
        history = [Commit(sha, parents.split(), "Author", "2026-01-01", sha) for sha, parents in
                   (("base", ""), ("feature", "base"), ("trunk", "base"), ("merge", "trunk feature"),
                    ("next", "merge"), ("later", "next"), ("end", "next"))]
        refs = {"refs/heads/main": "end", "refs/heads/feature": "feature", "refs/heads/later": "later"}
        graph = Snapshot(".", "test", history, refs, "end", "refs/heads/main", None, "refs/heads/main",
                         None, None, [], "No remotes configured")
        layout = lane_layout(graph)
        self.assertEqual(layout.lanes, {"base": 0, "trunk": 0, "merge": 0, "next": 0, "end": 0,
                                        "feature": 1, "later": 1})
        self.assertEqual(layout.forks, {"feature": "feature", "later": "later"})


if __name__ == "__main__":
    unittest.main()
