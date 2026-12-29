"""预览或应用新项目的 GitHub 协作设置。"""

import argparse
import json
import subprocess
import sys

from scripts.shared.github.labels import current_repository, sync_labels

DEFAULTS = {
    "has_issues": True,
    "has_discussions": True,
    "has_projects": True,
    "has_wiki": False,
    "allow_squash_merge": True,
    "delete_branch_on_merge": True,
}


def _read_settings(endpoint: str) -> dict:
    return json.loads(
        subprocess.check_output(["gh", "api", endpoint], encoding="utf-8", timeout=30)
    )


def _update_settings(endpoint: str, method: str, changes: dict[str, bool]) -> None:
    subprocess.run(
        ["gh", "api", "--silent", "-X", method, endpoint, "--input", "-"],
        input=json.dumps(changes),
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    actual = _read_settings(endpoint)
    for key, expected in changes.items():
        if actual.get(key) is not expected:
            raise ValueError(f"GitHub did not confirm {key}={expected}")


def main() -> None:
    """锁定目标仓库，按实际差异应用设置并补齐标签。"""
    parser = argparse.ArgumentParser(prog="just github-init", allow_abbrev=False)
    parser.add_argument("--apply", action="store_true", help="Apply repository defaults and labels")
    options = parser.parse_args()
    repository = current_repository()
    print(f"{'Apply' if options.apply else 'Preview'}: {repository}", flush=True)
    endpoint = f"repos/{repository}"
    settings = _read_settings(endpoint)
    if settings["full_name"].casefold() != repository.casefold():
        raise ValueError("Repository changed. Check the remote before proceeding.")
    if not settings["permissions"]["admin"] or settings["archived"]:
        raise ValueError("An active repository and administrator access are required.")
    actions_endpoint = f"{endpoint}/actions/permissions"
    actions = _read_settings(actions_endpoint)
    changes = {}
    for key, expected in DEFAULTS.items():
        current = settings[key]
        if not isinstance(current, bool):
            raise ValueError(f"Unknown setting: {key}")
        if current != expected:
            changes[key] = expected
        print(f"{key}: {current} -> {expected}")
    if not isinstance(actions["enabled"], bool):
        raise ValueError("Unknown Actions status")
    print(f"actions.enabled: {actions['enabled']} -> True", flush=True)
    if options.apply:
        if changes:
            _update_settings(endpoint, "PATCH", changes)
        if not actions["enabled"]:
            _update_settings(actions_endpoint, "PUT", {"enabled": True})
    sync_labels(repository, apply=options.apply)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        sys.exit(
            f"Setup stopped. Check access and policy, then preview again before retrying: {error}"
        )
