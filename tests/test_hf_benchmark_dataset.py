# ruff: noqa: I001

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.shared.hf_benchmark_dataset import count_benchmark_cases, load_hf_benchmark_cases


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_ROOT / "data" / "benchmarks" / "medical_calc_mcp_hf_v1"


class HfBenchmarkDatasetTests(unittest.TestCase):
    # A public checkout deliberately omits private splits. Exercise the real
    # generator in a disposable directory, keeping released snapshots intact.
    bundle: Path

    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.bundle = Path(temp.name)
        subprocess.run(
            [sys.executable, "scripts/build_hf_benchmark_dataset.py", "--output-dir", str(cls.bundle)],
            cwd=PROJECT_ROOT,
            check=True,
        )

    def test_published_public_split_matches_snapshot(self) -> None:
        metadata = json.loads((DATASET_DIR / "metadata.json").read_text(encoding="utf-8"))
        published = DATASET_DIR / "release" / "public-dev" / "public-dev.jsonl"
        self.assertEqual(count_benchmark_cases(published), metadata["release_packaging"]["public_dev_total"])

    def test_dataset_has_at_least_500_cases(self) -> None:
        self.assertTrue((self.bundle / "all.jsonl").exists())
        self.assertGreaterEqual(count_benchmark_cases(self.bundle / "all.jsonl"), 500)

    def test_dataset_covers_all_guideline_domains(self) -> None:
        cases = load_hf_benchmark_cases(self.bundle / "all.jsonl")
        covered = {domain for case in cases for domain in case.guideline_domains}
        self.assertEqual(
            covered,
            {
                "Anesthesiology",
                "Burns",
                "Cardiovascular",
                "GI Bleeding",
                "Kidney Disease",
                "Liver Disease",
                "Neurology",
                "Nutrition",
                "Oncology",
                "Osteoporosis",
                "Pediatrics",
                "Respiratory / Pneumonia",
                "Rheumatology",
                "Sepsis / Critical Care",
                "Thromboembolism",
                "Trauma",
            },
        )

    def test_metadata_matches_case_count(self) -> None:
        payload = json.loads((self.bundle / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["total_cases"], count_benchmark_cases(self.bundle / "all.jsonl"))
        self.assertGreaterEqual(payload["unique_tools"], 65)

    def test_release_bundle_exists_and_counts_match(self) -> None:
        public_train = (self.bundle / "release/public-dev") / "train.jsonl"
        public_validation = (self.bundle / "release/public-dev") / "validation.jsonl"
        public_dev = (self.bundle / "release/public-dev") / "public-dev.jsonl"
        hidden_test = (self.bundle / "release/hidden-test") / "hidden-test.jsonl"

        self.assertTrue(public_train.exists())
        self.assertTrue(public_validation.exists())
        self.assertTrue(public_dev.exists())
        self.assertTrue(hidden_test.exists())

        public_cases = load_hf_benchmark_cases([public_train, public_validation])
        combined_public_cases = load_hf_benchmark_cases(public_dev)
        hidden_cases = load_hf_benchmark_cases(hidden_test)

        self.assertEqual(len(public_cases), len(combined_public_cases))
        self.assertTrue(all(case.split in {"train", "validation"} for case in public_cases))
        self.assertTrue(all(case.split == "hidden_test" for case in hidden_cases))
        self.assertEqual(len(public_cases) + len(hidden_cases), count_benchmark_cases(self.bundle / "all.jsonl"))

    def test_release_manifest_matches_metadata(self) -> None:
        metadata = json.loads((self.bundle / "metadata.json").read_text(encoding="utf-8"))
        manifest = json.loads((self.bundle / "release_manifest.json").read_text(encoding="utf-8"))

        self.assertEqual(
            manifest["public_release"]["splits"]["public_dev"],
            metadata["release_packaging"]["public_dev_total"],
        )
        self.assertEqual(
            manifest["private_release"]["splits"]["hidden_test"],
            metadata["release_packaging"]["hidden_test_total"],
        )
