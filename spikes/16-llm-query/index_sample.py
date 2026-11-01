"""Index the spike sample into OpenSearch as file_id "spike16", using the backend's own code."""

import sys

from run_eval import FILE_ID, REPO_ROOT, load_lines


def main() -> None:
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    from app.search import index_lines

    lines = load_lines()
    print(f"indexed {index_lines(FILE_ID, lines):,} lines as file_id {FILE_ID!r}")


if __name__ == "__main__":
    main()
