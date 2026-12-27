import sys
from datetime import datetime
from pathlib import Path

import pytest

from mdsite import mdsite


def test_default_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["mdsite"])
    args = mdsite.parse_command_line_args()
    assert args.config == "mdsite.yaml"
    assert not args.version


def test_version_without_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["mdsite", "--version"])
    monkeypatch.setattr(mdsite, "version", lambda name: "1.2.3")
    mdsite.entrypoint()
    assert capsys.readouterr().out == "mdsite version: 1.2.3\n"


def test_custom_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["mdsite", "--config", "site.yml"])
    calls: list[str] = []
    monkeypatch.setattr(mdsite, "main", calls.append)
    mdsite.entrypoint()
    assert calls == ["site.yml"]


def test_config_excludes(tmp_path: Path) -> None:
    config_file = tmp_path / "site.yml"
    config_file.write_text("input_dir: posts\nexcludes: ['*.bak.md', 'drafts/*.md']\n")
    config = mdsite.parse_config(str(config_file))
    assert config["input_dir"] == "posts"
    assert mdsite.is_excluded(Path("posts/drafts/note.md"), config)
    assert mdsite.is_excluded(Path("posts/note.bak.md"), config)
    assert not mdsite.is_excluded(Path("posts/note.md"), config)
    assert not mdsite.is_excluded(Path("posts/drafts/note.md"), {})


def test_links_to_root() -> None:
    assert mdsite.calc_link_to_root(Path("in/index.md")) == "./"
    assert mdsite.calc_link_to_root(Path("in/a/one.md")) == "../"
    assert mdsite.calc_link_to_root(Path("in/a/b/two.md")) == "../../"


@pytest.mark.parametrize("root", ["in", "site/in", ".", "absolute"])
def test_collect_and_convert_nested_pages(
    root: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "in" if root == "absolute" else Path(root)
    article = source / "notes" / "2024" / "post.md"
    article.parent.mkdir(parents=True)
    article.write_text("\nIntro\n# First\n# Second\n")
    (source / "index.md").write_text("No heading\n")
    (source / "draft.md").write_text("# Hidden\n")
    (source / "other.txt").write_text("Ignored")
    config = {
        "input_dir": str(source),
        "output_dir": "out",
        "excludes": ["draft.md"],
        "date_format": "%Y-%m-%d",
    }
    pages = mdsite.load_markdown_files(config)
    assert len(pages) == 2
    index, post = sorted(pages, key=lambda page: page.path.name)
    assert index.title == ""
    assert index.link == "index.html"
    assert index.link_to_root == "./"
    assert post.title.strip() == "First"
    assert post.contents == article.read_text()
    assert post.link == "notes/2024/post.html"
    assert post.category == "notes/2024"
    assert post.link_to_root == "../../"
    assert post.output_path == Path("out/notes/2024/post.html")

    mdsite.make_output_dirs(pages)
    mdsite.convert(
        pages,
        config,
        '<a href="{{ markdown.link_to_root }}index.html">Home</a>{{ contents }}',
    )
    assert "<p>No heading</p>" in index.output_path.read_text()
    assert '<a href="../../index.html">Home</a>' in post.output_path.read_text()
    assert "<h1>First</h1>" in post.output_path.read_text()


def test_date_format() -> None:
    timestamp = datetime(2024, 2, 29, 12).timestamp()
    assert mdsite.make_time_str(timestamp, {"date_format": "%d.%m.%Y"}) == "29.02.2024"


def test_copy_assets(tmp_path: Path) -> None:
    source = tmp_path / "in"
    output = tmp_path / "out"
    output.mkdir()
    config = {"input_dir": str(source), "output_dir": str(output)}
    mdsite.write_css("p { color: red; }", config)
    assert (output / "mdsite.css").read_text() == "p { color: red; }"
    mdsite.write_static(config)
    assert not (output / "static").exists()

    asset = source / "static/images/icon.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"first")
    mdsite.write_static(config)
    asset.write_bytes(b"second")
    mdsite.write_static(config)
    assert (output / "static/images/icon.png").read_bytes() == b"second"
