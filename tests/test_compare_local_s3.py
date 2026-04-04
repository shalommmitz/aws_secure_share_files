import unittest

from compare_local_s3 import FileDiff, compare_file_maps


class CompareLocalS3Tests(unittest.TestCase):
    def test_compare_file_maps_reports_missing_and_size_mismatches(self) -> None:
        diffs = compare_file_maps(
            {
                "docs/local-only.txt": 10,
                "docs/mismatch.txt": 15,
                "docs/same.txt": 20,
            },
            {
                "docs/mismatch.txt": 25,
                "docs/s3-only.txt": 30,
                "docs/same.txt": 20,
            },
        )

        self.assertEqual(
            diffs,
            [
                FileDiff(kind="LOCAL_ONLY", path="docs/local-only.txt", local_size=10),
                FileDiff(
                    kind="SIZE_MISMATCH",
                    path="docs/mismatch.txt",
                    local_size=15,
                    s3_size=25,
                ),
                FileDiff(kind="S3_ONLY", path="docs/s3-only.txt", s3_size=30),
            ],
        )


if __name__ == "__main__":
    unittest.main()
