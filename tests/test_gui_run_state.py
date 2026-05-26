import os
import shutil
import uuid
import unittest

from gui.run_state import (
    cache_artifact,
    cleanup_legacy_excel_duplicates,
    cleanup_legacy_json_duplicates,
    get_resumable_run,
    get_state_path,
    load_run_state,
    resolve_artifact_path,
    save_run_state,
    set_stage_status,
    set_run_status,
    start_new_run,
)


class GuiRunStateTests(unittest.TestCase):
    def _create_workspace_tmpdir(self):
        path = os.path.join(os.getcwd(), "tests", "_tmp_state", uuid.uuid4().hex)
        os.makedirs(path, exist_ok=True)
        return path

    def _cleanup_workspace_tmpdir(self, path):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    def test_start_new_run_and_resume(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            state, run_id, _ = start_new_run(
                tmp_dir,
                stages=[1, 2],
                options={"mode": "new"},
            )
            set_run_status(state, run_id, "paused")
            save_run_state(tmp_dir, state)

            loaded = load_run_state(tmp_dir)
            resumed_id, resumed_run = get_resumable_run(loaded)
            self.assertEqual(run_id, resumed_id)
            self.assertEqual("paused", resumed_run.get("status"))
            self.assertEqual({"1": "pending", "2": "pending"}, resumed_run.get("stage_status"))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_error_run_is_resumable(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            state, run_id, _ = start_new_run(
                tmp_dir,
                stages=[1, 2],
                options={"mode": "new"},
            )
            set_run_status(state, run_id, "error")
            save_run_state(tmp_dir, state)

            loaded = load_run_state(tmp_dir)
            resumed_id, resumed_run = get_resumable_run(loaded)
            self.assertEqual(run_id, resumed_id)
            self.assertEqual("error", resumed_run.get("status"))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_resolve_last_success_artifact(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            artifact_dir = os.path.join(tmp_dir, ".run_artifacts")
            os.makedirs(artifact_dir, exist_ok=True)
            artifact_path = os.path.join(artifact_dir, "review_results.json")
            with open(artifact_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("[]")

            state, run_id, run_data = start_new_run(
                tmp_dir,
                stages=[2],
                options={"mode": "new"},
            )
            state["last_success_artifacts"]["review_results"] = ".run_artifacts/review_results.json"
            save_run_state(tmp_dir, state)

            resolved = resolve_artifact_path(tmp_dir, state, run_data, "review_results")
            self.assertEqual(os.path.normpath(artifact_path), os.path.normpath(resolved))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_legacy_phase_state_is_mapped_to_stage_state(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            legacy_state = {
                "active_run": "legacy-1",
                "runs": {
                    "legacy-1": {
                        "id": "legacy-1",
                        "status": "paused",
                        "created_at": "2026-04-16 12:00:00",
                        "updated_at": "2026-04-16 12:00:01",
                        "phases": [1, 2, 3, 4],
                        "phase_status": {
                            "1": "completed",
                            "2": "completed",
                            "3": "completed",
                            "4": "completed",
                        },
                        "options": {"mode": "new"},
                        "artifacts": {},
                    }
                },
                "last_success_artifacts": {},
            }
            save_run_state(tmp_dir, legacy_state)

            loaded = load_run_state(tmp_dir)
            run_data = loaded["runs"]["legacy-1"]
            self.assertEqual([1, 2], run_data.get("stages"))
            self.assertEqual(
                {"1": "completed", "2": "completed"},
                run_data.get("stage_status"),
            )
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_set_stage_status_updates_run(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            state, run_id, _ = start_new_run(
                tmp_dir,
                stages=[1, 2],
                options={"mode": "new"},
            )
            set_stage_status(state, run_id, 2, "running")
            self.assertEqual("running", state["runs"][run_id]["stage_status"]["2"])
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_state_file_is_written_under_run_artifacts(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            state, _, _ = start_new_run(
                tmp_dir,
                stages=[1],
                options={"mode": "new"},
            )
            save_run_state(tmp_dir, state)

            state_path = get_state_path(tmp_dir)
            legacy_path = os.path.join(tmp_dir, ".gui_run_state.json")
            self.assertTrue(os.path.exists(state_path))
            self.assertFalse(os.path.exists(legacy_path))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_legacy_state_file_is_migrated_into_run_artifacts(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            legacy_path = os.path.join(tmp_dir, ".gui_run_state.json")
            with open(legacy_path, "w", encoding="utf-8") as file_obj:
                file_obj.write(
                    '{"active_run":null,"runs":{},"last_success_artifacts":{}}'
                )

            loaded = load_run_state(tmp_dir)

            self.assertEqual({"active_run": None, "runs": {}, "last_success_artifacts": {}}, loaded)
            self.assertTrue(os.path.exists(get_state_path(tmp_dir)))
            self.assertFalse(os.path.exists(legacy_path))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_final_excel_artifacts_are_not_copied_to_alias_files(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            final_path = os.path.join(tmp_dir, "glossary_output.xlsx")
            with open(final_path, "wb") as file_obj:
                file_obj.write(b"fake")

            cached = cache_artifact(tmp_dir, final_path, "final_output")

            self.assertIsNone(cached)
            self.assertFalse(
                os.path.exists(os.path.join(tmp_dir, ".run_artifacts", "final_output.xlsx"))
            )
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_success_json_artifacts_use_canonical_cache_names(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            artifact_dir = os.path.join(tmp_dir, ".run_artifacts")
            os.makedirs(artifact_dir, exist_ok=True)
            source_path = os.path.join(artifact_dir, "consistency_issues.json")
            with open(source_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("[]")

            cached = cache_artifact(tmp_dir, source_path, "issues_output")

            self.assertEqual(
                os.path.join(".run_artifacts", "consistency_issues.json"),
                cached,
            )
            self.assertFalse(
                os.path.exists(os.path.join(artifact_dir, "issues_output.json"))
            )
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_cleanup_removes_legacy_json_alias_when_canonical_exists(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            artifact_dir = os.path.join(tmp_dir, ".run_artifacts")
            os.makedirs(artifact_dir, exist_ok=True)
            canonical_path = os.path.join(artifact_dir, "consistency_issues.json")
            alias_path = os.path.join(artifact_dir, "issues_output.json")
            with open(canonical_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("[]")
            with open(alias_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("[]")

            cleanup_legacy_json_duplicates(tmp_dir)

            self.assertTrue(os.path.exists(canonical_path))
            self.assertFalse(os.path.exists(alias_path))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_legacy_excel_aliases_are_removed(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            artifact_dir = os.path.join(tmp_dir, ".run_artifacts")
            os.makedirs(artifact_dir, exist_ok=True)
            for path in (
                os.path.join(tmp_dir, "final_output.xlsx"),
                os.path.join(tmp_dir, "log_output.xlsx"),
                os.path.join(artifact_dir, "final_output.xlsx"),
                os.path.join(artifact_dir, "log_output.xlsx"),
            ):
                with open(path, "wb") as file_obj:
                    file_obj.write(b"fake")

            cleanup_legacy_excel_duplicates(tmp_dir)

            self.assertFalse(os.path.exists(os.path.join(tmp_dir, "final_output.xlsx")))
            self.assertFalse(os.path.exists(os.path.join(tmp_dir, "log_output.xlsx")))
            self.assertFalse(os.path.exists(os.path.join(artifact_dir, "final_output.xlsx")))
            self.assertFalse(os.path.exists(os.path.join(artifact_dir, "log_output.xlsx")))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)


if __name__ == "__main__":
    unittest.main()
