from datetime import datetime, timezone
import unittest

from file_index import build_tree, render_index_html


class FileIndexTests(unittest.TestCase):
    def test_build_tree_sorts_and_skips_generated_and_placeholder_objects(self) -> None:
        root, file_count = build_tree(
            [
                {
                    "Key": "root-file.txt",
                    "Size": 99,
                    "LastModified": datetime(2024, 1, 2, 3, 4, 4, tzinfo=timezone.utc),
                },
                {
                    "Key": "docs/Zebra.txt",
                    "Size": 10,
                    "LastModified": datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
                },
                {
                    "Key": "docs/apple.txt",
                    "Size": 20,
                    "LastModified": datetime(2024, 1, 2, 3, 4, 6, tzinfo=timezone.utc),
                },
                {"Key": "index.html", "Size": 999, "LastModified": datetime.now(timezone.utc)},
                {
                    "Key": ".generated-folder-downloads/docs.zip",
                    "Size": 111,
                    "LastModified": datetime.now(timezone.utc),
                },
                {"Key": "docs/", "Size": 0, "LastModified": datetime.now(timezone.utc)},
            ]
        )

        self.assertEqual(file_count, 3)
        self.assertEqual(list(root.directories), ["docs"])
        self.assertEqual([file_node.name for file_node in root.files], ["root-file.txt"])
        self.assertEqual(
            [file_node.name for file_node in root.directories["docs"].files],
            ["apple.txt", "Zebra.txt"],
        )

    def test_render_index_html_escapes_names_and_encodes_links(self) -> None:
        root, file_count = build_tree(
            [
                {
                    "Key": "docs/report & notes/über <final>.pdf",
                    "Size": 0,
                    "LastModified": "2024-01-02 03:04:05 UTC",
                }
            ]
        )

        html_body = render_index_html(
            root,
            file_count=file_count,
            bucket_name="z-files-oldpc",
            cloudfront_domain=None,
        )

        self.assertIn("über &lt;final&gt;.pdf", html_body)
        self.assertIn("/docs/report%20%26%20notes/%C3%BCber%20%3Cfinal%3E.pdf", html_body)
        self.assertIn("<details><summary>", html_body)
        self.assertNotIn("<details open>", html_body)
        self.assertIn("No files available.", html_body)


if __name__ == "__main__":
    unittest.main()
