from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable
from urllib.parse import quote


LEGACY_GENERATED_ARCHIVE_PREFIX = ".generated-folder-downloads/"
GENERATED_SITE_KEYS = frozenset({"index.html"})


@dataclass
class FileNode:
    name: str
    key: str
    size: int
    last_modified: str


@dataclass
class DirectoryNode:
    name: str
    directories: dict[str, "DirectoryNode"] = field(default_factory=dict)
    files: list[FileNode] = field(default_factory=list)


def is_generated_site_key(key: str) -> bool:
    return key in GENERATED_SITE_KEYS or key.startswith(LEGACY_GENERATED_ARCHIVE_PREFIX)


def _format_last_modified(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return str(value)


def build_tree(objects: Iterable[dict[str, Any]]) -> tuple[DirectoryNode, int]:
    root = DirectoryNode(name="")
    file_count = 0

    for obj in objects:
        key = str(obj.get("Key", ""))
        if not key or is_generated_site_key(key) or key.endswith("/"):
            continue

        parts = [part for part in key.split("/") if part]
        if not parts:
            continue

        current = root
        for folder_name in parts[:-1]:
            current = current.directories.setdefault(
                folder_name,
                DirectoryNode(name=folder_name),
            )

        current.files.append(
            FileNode(
                name=parts[-1],
                key=key,
                size=int(obj.get("Size", 0) or 0),
                last_modified=_format_last_modified(obj.get("LastModified", "")),
            )
        )
        file_count += 1

    _sort_tree(root)
    return root, file_count


def _sort_tree(node: DirectoryNode) -> None:
    node.directories = dict(sorted(node.directories.items(), key=lambda item: item[0].casefold()))
    node.files.sort(key=lambda file_node: file_node.name.casefold())
    for child in node.directories.values():
        _sort_tree(child)


def _format_size(size_bytes: int) -> str:
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{size_bytes} B"


def _make_file_href(key: str, cloudfront_domain: str | None) -> str:
    encoded_key = quote(key, safe="/-_.~")
    if not cloudfront_domain:
        return f"/{encoded_key}"

    base_url = cloudfront_domain.strip()
    if not base_url.startswith(("http://", "https://")):
        base_url = f"https://{base_url}"
    return f"{base_url.rstrip('/')}/{encoded_key}"


def _render_directory(node: DirectoryNode, cloudfront_domain: str | None) -> str:
    chunks: list[str] = []

    for child_dir in node.directories.values():
        display_name = html.escape(child_dir.name)
        data_name = html.escape(child_dir.name.casefold(), quote=True)
        child_html = _render_directory(child_dir, cloudfront_domain)
        chunks.append(
            "<li class=\"folder-item\" data-name=\""
            + data_name
            + "\"><details><summary><span class=\"folder-icon\" aria-hidden=\"true\">&#128193;</span>"
            + "<span class=\"entry-name\">"
            + display_name
            + "</span></summary><ul class=\"tree-list\">"
            + child_html
            + "</ul></details></li>"
        )

    for file_node in node.files:
        display_name = html.escape(file_node.name)
        data_name = html.escape(file_node.name.casefold(), quote=True)
        href = html.escape(_make_file_href(file_node.key, cloudfront_domain), quote=True)
        meta = html.escape(f"{_format_size(file_node.size)} | {file_node.last_modified}")
        chunks.append(
            "<li class=\"file-item\" data-name=\""
            + data_name
            + "\"><a class=\"file-link\" href=\""
            + href
            + "\"><span class=\"file-icon\" aria-hidden=\"true\">&#128196;</span>"
            + "<span class=\"entry-name\">"
            + display_name
            + "</span></a><span class=\"file-meta\">"
            + meta
            + "</span></li>"
        )

    return "".join(chunks)


def render_index_html(
    root: DirectoryNode,
    *,
    file_count: int,
    bucket_name: str,
    cloudfront_domain: str | None = None,
) -> str:
    tree_html = _render_directory(root, cloudfront_domain)
    has_files = file_count > 0
    tree_hidden_attr = "" if has_files else " hidden"
    empty_hidden_attr = " hidden" if has_files else ""
    file_count_label = "1 file" if file_count == 1 else f"{file_count} files"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>File Browser</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f6f7fb;
      color: #1f2933;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 32px 16px 48px;
    }}
    .page {{
      max-width: 1080px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #d9e2ec;
      border-radius: 16px;
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.08);
      padding: 28px;
    }}
    header h1 {{
      margin: 0 0 8px;
      font-size: 1.8rem;
      line-height: 1.2;
    }}
    .subtitle {{
      margin: 0;
      color: #52606d;
      line-height: 1.5;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin: 24px 0 18px;
    }}
    #search {{
      flex: 1 1 280px;
      min-width: 220px;
      padding: 12px 14px;
      border: 1px solid #bcccdc;
      border-radius: 12px;
      font-size: 1rem;
    }}
    .action-btn {{
      border: 1px solid #bcccdc;
      background: #f8fafc;
      color: #1f2933;
      border-radius: 12px;
      padding: 12px 16px;
      font-size: 0.95rem;
      cursor: pointer;
    }}
    .action-btn:hover {{
      background: #eef2f7;
    }}
    .stats {{
      margin-left: auto;
      color: #627d98;
      font-size: 0.95rem;
    }}
    .tree-list {{
      list-style: none;
      margin: 0;
      padding-left: 22px;
    }}
    #tree-root {{
      padding-left: 0;
    }}
    .folder-item,
    .file-item {{
      margin: 2px 0;
    }}
    summary {{
      cursor: pointer;
      list-style: none;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 8px 10px;
      border-radius: 10px;
    }}
    summary::-webkit-details-marker {{
      display: none;
    }}
    summary::before {{
      content: "\\25B8";
      display: inline-block;
      width: 14px;
      color: #627d98;
      transition: transform 120ms ease-in-out;
    }}
    details[open] > summary::before {{
      transform: rotate(90deg);
    }}
    .file-link {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      padding: 8px 10px;
      border-radius: 10px;
      color: #0b69a3;
      text-decoration: none;
      word-break: break-word;
    }}
    .file-link:hover,
    summary:hover {{
      background: #f0f4f8;
    }}
    .entry-name {{
      word-break: break-word;
    }}
    .file-meta {{
      color: #627d98;
      font-size: 0.9rem;
      margin-left: 12px;
      white-space: nowrap;
    }}
    .empty-state {{
      padding: 28px 16px;
      text-align: center;
      color: #627d98;
      background: #f8fafc;
      border-radius: 14px;
      border: 1px dashed #bcccdc;
    }}
    [hidden] {{
      display: none !important;
    }}
    @media (max-width: 640px) {{
      .page {{ padding: 20px 16px; }}
      .file-item {{ display: flex; flex-direction: column; align-items: flex-start; }}
      .file-meta {{ margin: 0 0 0 36px; white-space: normal; }}
      .stats {{ margin-left: 0; width: 100%; }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header>
      <h1>{html.escape(bucket_name)} File Browser</h1>
      <p class="subtitle">Browse and download files through CloudFront. Access is protected by one shared username/password.</p>
    </header>

    <section class="controls" aria-label="File browser controls">
      <input id="search" type="search" placeholder="Search files and folders" autocomplete="off" aria-label="Search files and folders">
      <button type="button" class="action-btn" id="expand-all">Expand all</button>
      <button type="button" class="action-btn" id="collapse-all">Collapse all</button>
      <span class="stats" id="stats">{html.escape(file_count_label)}</span>
    </section>

    <p class="empty-state" id="empty-state"{empty_hidden_attr}>No files available.</p>
    <nav id="tree" aria-label="File tree"{tree_hidden_attr}>
      <ul class="tree-list" id="tree-root">{tree_html}</ul>
    </nav>
  </main>

  <script>
    const treeRoot = document.getElementById("tree-root");
    const searchInput = document.getElementById("search");
    const emptyState = document.getElementById("empty-state");
    const treeContainer = document.getElementById("tree");

    function setAllFolders(open) {{
      treeRoot.querySelectorAll("details").forEach((item) => {{
        item.open = open;
      }});
    }}

    function filterNode(node, query) {{
      const ownName = node.dataset.name || "";

      if (node.classList.contains("file-item")) {{
        const visible = query === "" || ownName.includes(query);
        node.hidden = !visible;
        return visible;
      }}

      let childVisible = false;
      const childList = node.querySelector(":scope > details > ul");
      if (childList) {{
        Array.from(childList.children).forEach((child) => {{
          childVisible = filterNode(child, query) || childVisible;
        }});
      }}

      const visible = query === "" || ownName.includes(query) || childVisible;
      node.hidden = !visible;

      const details = node.querySelector(":scope > details");
      if (details && query !== "" && visible) {{
        details.open = true;
      }}

      return visible;
    }}

    function applyFilter() {{
      const query = searchInput.value.trim().toLowerCase();
      let anyVisible = false;

      Array.from(treeRoot.children).forEach((node) => {{
        anyVisible = filterNode(node, query) || anyVisible;
      }});

      emptyState.hidden = anyVisible;
      treeContainer.hidden = !anyVisible;
    }}

    document.getElementById("expand-all").addEventListener("click", () => setAllFolders(true));
    document.getElementById("collapse-all").addEventListener("click", () => setAllFolders(false));
    searchInput.addEventListener("input", applyFilter);
  </script>
</body>
</html>
"""


def summarize_tree(root: DirectoryNode, file_count: int) -> str:
    top_level_dirs = len(root.directories)
    top_level_files = len(root.files)
    payload = {
        "files": file_count,
        "top_level_folders": top_level_dirs,
        "top_level_files": top_level_files,
    }
    return json.dumps(payload, sort_keys=True)
