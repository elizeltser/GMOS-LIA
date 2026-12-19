"""GMOS-LIA web viewer: a read-only browser for Results/ and Plots/.

Run from the repository root::

    .venv/bin/python ate_lia/webviewer/server.py --results Results --plots Plots

See README.md in this folder and REQUIREMENTS.md for the specification.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    # Started as a script: make ``ate_lia.webviewer`` importable.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse  # noqa: E402
import os  # noqa: E402
import posixpath  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from datetime import datetime  # noqa: E402
from urllib.parse import quote  # noqa: E402

from flask import (  # noqa: E402
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    stream_with_context,
)
from werkzeug.wrappers import Response  # noqa: E402

from ate_lia.webviewer.archive import ZipItem, archive_name, stream_zip  # noqa: E402
from ate_lia.webviewer.auth import DEFAULT_PASSWORD, init_auth  # noqa: E402
from ate_lia.webviewer.catalog import Catalog, Entry, Listing, kind_of  # noqa: E402
from ate_lia.webviewer.csv_reader import read_head  # noqa: E402
from ate_lia.webviewer.ignore import DEFAULT_IGNORE_FILE, IgnoreRules  # noqa: E402
from ate_lia.webviewer.pairing import group_files, natural_key  # noqa: E402
from ate_lia.webviewer.paths import (  # noqa: E402
    PLOTS,
    RESULTS,
    ROOT_NAMES,
    Roots,
    clean_rel,
    join_rel,
    parent_rel,
    split_virtual,
)

HERE = Path(__file__).resolve().parent
TEXT_LIMIT = 256 * 1024  # larger text files show their tail (W-VIEW-4)
CONFIG_USED = "config_used.toml"  # W-VIEW-6
BOTH = ROOT_NAMES
PLOTS_ONLY = (PLOTS,)


@dataclass
class ViewerConfig:
    results: str = "Results"
    plots: str = "Plots"
    password: str = DEFAULT_PASSWORD
    preview_rows: int = 10
    ignore_file: str | None = None  # None: the default file next to this module
    no_ignore: bool = False


# -- formatting helpers --------------------------------------------------------


def human_size(n: int | None) -> str:
    if n is None:
        return "…"
    size = float(n)
    for unit in ("B", "kB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} TB"


def fmt_time(ts: float | None) -> str:
    if not ts:
        return "…" if ts is None else "–"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def urlpath(rel: str) -> str:
    return quote(rel, safe="/")


def _sides_arg(sides: tuple[str, ...]) -> str:
    return "plots" if sides == PLOTS_ONLY else ""


def _sides_from_request() -> tuple[str, ...]:
    return (
        PLOTS_ONLY
        if request.args.get("root", request.form.get("root")) == "plots"
        else BOTH
    )


def browse_url(rel: str, sides: tuple[str, ...] = BOTH) -> str:
    prefix = "/plots/" if sides == PLOTS_ONLY else "/browse/"
    if not rel:
        return "/plots/" if sides == PLOTS_ONLY else "/"
    return prefix + urlpath(rel)


def with_root(url: str, sides: tuple[str, ...], **params: str) -> str:
    query = dict(params)
    if sides == PLOTS_ONLY:
        query["root"] = "plots"
    if not query:
        return url
    return url + "?" + "&".join(f"{k}={quote(v)}" for k, v in query.items())


def crumbs(rel: str, sides: tuple[str, ...]) -> list[tuple[str, str]]:
    out = [("Plots root" if sides == PLOTS_ONLY else "Results", browse_url("", sides))]
    acc = ""
    for part in rel.split("/") if rel else []:
        acc = join_rel(acc, part)
        out.append((part, browse_url(acc, sides)))
    return out


def _read_text(path: Path, limit: int = TEXT_LIMIT) -> tuple[str, bool]:
    """Whole text, or the tail of a large file (and True)."""
    size = path.stat().st_size
    with open(path, "rb") as fh:
        if size <= limit:
            return fh.read().decode("utf-8", errors="replace"), False
        fh.seek(size - limit)
        data = fh.read()
    text = data.decode("utf-8", errors="replace")
    return text.partition("\n")[2], True


# -- application -----------------------------------------------------------------


def create_app(cfg: ViewerConfig) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(HERE / "templates"),
        static_folder=str(HERE / "static"),
    )
    roots = Roots.create(cfg.results, cfg.plots)
    ignore_file = (
        Path(cfg.ignore_file).resolve() if cfg.ignore_file else DEFAULT_IGNORE_FILE
    )
    rules = IgnoreRules(roots, ignore_file, enabled=not cfg.no_ignore)
    catalog = Catalog(roots, rules)
    app.extensions["webviewer"] = {"catalog": catalog, "config": cfg, "roots": roots}
    init_auth(app, cfg.password)

    app.jinja_env.filters["size"] = human_size
    app.jinja_env.filters["time"] = fmt_time
    app.jinja_env.filters["urlpath"] = urlpath
    app.jinja_env.globals.update(
        browse_url=browse_url, with_root=with_root, RESULTS=RESULTS, PLOTS=PLOTS
    )

    @app.before_request
    def _refresh_rules() -> None:
        rules.refresh()  # W-FLT-6

    @app.after_request
    def _headers(resp: Response) -> Response:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        return resp

    # -- page builders ---------------------------------------------------------

    def get_listing(rel: str, sides: tuple[str, ...]) -> Listing:
        listing = catalog.listing(rel, sides)
        if listing is None:
            abort(404)
        return listing

    def session_count(rel: str, sides: list[str]) -> int:
        names: set[str] = set()
        loose = False
        for root in sides:
            for e in catalog.list_dir(root, rel):
                if e.is_dir:
                    names.add(e.name)
                else:
                    loose = True
        return len(names) + (1 if loose else 0)

    def render_index(sides: tuple[str, ...]) -> str:
        listing = catalog.listing("", sides)
        dirs = (
            sorted(listing.dirs, key=lambda d: natural_key(d.name)) if listing else []
        )
        setups = []
        for d in dirs:
            stats = catalog.merged_stats(d.rel, d.sides)
            setups.append(
                {
                    "dir": d,
                    "sessions": session_count(d.rel, d.sides),
                    "stats": stats,
                    "plots_only": RESULTS in sides and RESULTS not in d.sides,
                }
            )
        files = (
            sorted(listing.files, key=lambda e: natural_key(e.name)) if listing else []
        )
        return render_template(
            "index.html",
            setups=[s for s in setups if not s["plots_only"]],
            plots_only=[s for s in setups if s["plots_only"]],
            files=files,
            sides=sides,
            root_arg=_sides_arg(sides),
            crumbs=crumbs("", sides),
            title="Plots root" if sides == PLOTS_ONLY else "Experiments",
        )

    def render_setup(listing: Listing, sides: tuple[str, ...]) -> str:
        sessions = sorted(listing.dirs, key=lambda d: d.mtime, reverse=True)
        rows = [
            {
                "dir": d,
                "stats": catalog.merged_stats(d.rel, d.sides),
                "plots_only": RESULTS in sides and RESULTS not in d.sides,
            }
            for d in sessions
        ]
        loose = None
        if listing.files:
            loose = {
                "count": len(listing.files),
                "size": sum(f.size for f in listing.files),
                "mtime": max(f.mtime for f in listing.files),
            }
        return render_template(
            "setup.html",
            listing=listing,
            sessions=[r for r in rows if not r["plots_only"]],
            plots_only=[r for r in rows if r["plots_only"]],
            loose=loose,
            sides=sides,
            root_arg=_sides_arg(sides),
            crumbs=crumbs(listing.rel, sides),
            title=listing.rel,
        )

    def folder_body(listing: Listing, sides: tuple[str, ...], loose: bool) -> dict:
        files = listing.files
        images = sorted(
            (f for f in files if f.kind == "image"), key=lambda e: natural_key(e.name)
        )
        subdirs = (
            [] if loose else sorted(listing.dirs, key=lambda d: natural_key(d.name))
        )
        return {
            "listing": listing,
            "groups": group_files(files),
            "images": images,
            "subdirs": [(d, catalog.merged_stats(d.rel, d.sides)) for d in subdirs],
            "sides": sides,
            "root_arg": _sides_arg(sides),
            "multi_root": len(sides) > 1,
        }

    def render_folder(
        listing: Listing, sides: tuple[str, ...], loose: bool = False
    ) -> str:
        rel = listing.rel
        config_text = None
        if not loose and RESULTS in listing.sides:
            cfg_rel = join_rel(rel, CONFIG_USED)
            if catalog.file_visible(RESULTS, cfg_rel):
                config_text, _ = _read_text(roots.get(RESULTS) / cfg_rel, 64 * 1024)
        body = folder_body(listing, sides, loose)
        trail = crumbs(rel, sides)
        if loose:
            trail.append(("(loose files)", ""))
        return render_template(
            "folder.html",
            body=body,
            loose=loose,
            config_text=config_text,
            crumbs=trail,
            title=(rel + " (loose files)") if loose else rel,
            zip_url=with_root(
                "/zip/" + urlpath(rel), sides, **({"loose": "1"} if loose else {})
            ),
            stats=None if loose else catalog.merged_stats(rel, listing.sides),
            **body,
        )

    def dispatch(rel_raw: str, sides: tuple[str, ...]) -> str:
        rel = clean_rel(rel_raw)
        if rel is None:
            abort(404)
        if not rel:
            return render_index(sides)
        listing = get_listing(rel, sides)
        if "/" not in rel:
            return render_setup(listing, sides)
        return render_folder(listing, sides)

    # -- routes ------------------------------------------------------------------

    @app.route("/")
    def index() -> str:
        return render_index(BOTH)

    @app.route("/browse/")
    def browse_root() -> Response:
        return redirect("/")

    @app.route("/browse/<path:rel>")
    def browse(rel: str) -> str:
        return dispatch(rel, BOTH)

    @app.route("/plots/")
    @app.route("/plots/<path:rel>")
    def plots(rel: str = "") -> str:
        return dispatch(rel, PLOTS_ONLY)

    @app.route("/loose/<path:rel>")
    def loose(rel: str) -> str:
        sides = _sides_from_request()
        cleaned = clean_rel(rel)
        if not cleaned:
            abort(404)
        listing = get_listing(cleaned, sides)
        if not listing.files:
            abort(404)
        return render_folder(listing, sides, loose=True)

    @app.route("/fragment/<path:rel>")
    def fragment(rel: str) -> str:
        """Contents of a sub-folder, loaded when it is folded open (§4.0 level 3+)."""
        sides = _sides_from_request()
        cleaned = clean_rel(rel)
        if not cleaned:
            abort(404)
        listing = get_listing(cleaned, sides)
        return render_template(
            "_folder_body.html", **folder_body(listing, sides, False)
        )

    def visible_file(vpath: str) -> tuple[str, str, Path]:
        parsed = split_virtual(vpath)
        if parsed is None:
            abort(404)
        root, rel = parsed
        path = roots.resolve(root, rel)
        if path is None or not catalog.file_visible(root, rel):
            abort(404)
        return root, rel, path

    @app.route("/view/<path:vpath>")
    def view(vpath: str) -> str:
        root, rel, path = visible_file(vpath)
        st = path.stat()
        name = rel.rpartition("/")[2]
        kind = kind_of(name)
        entry = Entry(name, rel, root, False, st.st_size, st.st_mtime, kind)
        ctx: dict = {
            "entry": entry,
            "kind": kind,
            "root": root,
            "crumbs": crumbs(parent_rel(rel), BOTH) + [(entry.name, "")],
            "title": entry.name,
            "raw_url": "/raw/" + urlpath(f"{root}/{rel}"),
        }
        if kind == "csv":
            ctx["csv"] = read_head(path, cfg.preview_rows)
            ctx["preview_rows"] = cfg.preview_rows
        elif kind == "text":
            ctx["text"], ctx["truncated"] = _read_text(path)
            ctx["text_limit"] = TEXT_LIMIT
        return render_template("view.html", **ctx)

    @app.route("/raw/<path:vpath>")
    def raw(vpath: str) -> Response:
        _, _, path = visible_file(vpath)
        resp = send_file(
            path,
            as_attachment=request.args.get("download") == "1",
            download_name=path.name,
            conditional=True,
            max_age=0,
        )
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:"
        )
        return resp

    def zip_response(items: list[ZipItem], name: str) -> Response:
        resp = Response(
            stream_with_context(stream_zip(items)), mimetype="application/zip"
        )
        resp.headers["Content-Disposition"] = f'attachment; filename="{name}"'
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def folder_items(rel: str, sides: tuple[str, ...], loose: bool) -> list[ZipItem]:
        items: list[ZipItem] = []
        for root in sides:
            if not catalog.folder_visible(root, rel):
                continue
            prefix = "Plots/" if root == PLOTS and len(sides) > 1 else ""  # W-DL-4
            base = roots.get(root)
            for e in catalog.walk_files(root, rel, recursive=not loose):
                inner = posixpath.relpath(e.rel_path, rel) if rel else e.rel_path
                items.append(ZipItem(base / e.rel_path, prefix + inner, e.size))
        return items

    @app.route("/zip/", defaults={"rel": ""})
    @app.route("/zip/<path:rel>")
    def zip_folder(rel: str) -> Response | str:
        sides = _sides_from_request()
        cleaned = clean_rel(rel)
        if cleaned is None:
            abort(404)
        loose_only = request.args.get("loose") == "1"
        if cleaned and catalog.listing(cleaned, sides) is None:
            abort(404)
        items = folder_items(cleaned, sides, loose_only)
        folder = cleaned.rpartition("/")[2] or "results"
        if loose_only:
            folder += "_loose"
        if request.args.get("go") != "1":
            return render_template(
                "zip_confirm.html",
                rel=cleaned,
                count=len(items),
                size=sum(i.size for i in items),
                name=archive_name(folder),
                go_url=with_root(
                    "/zip/" + urlpath(cleaned),
                    sides,
                    go="1",
                    **({"loose": "1"} if loose_only else {}),
                ),
                back_url=browse_url(cleaned, sides),
                crumbs=crumbs(cleaned, sides),
                title="Download " + (cleaned or "everything"),
            )
        return zip_response(items, archive_name(folder))

    @app.route("/zip", methods=["POST"])
    def zip_selection() -> Response:
        sides = _sides_from_request()
        base = clean_rel(request.form.get("base", "")) or ""
        items: list[ZipItem] = []
        seen: set[str] = set()
        for vpath in request.form.getlist("path"):
            if vpath in seen:
                continue
            seen.add(vpath)
            parsed = split_virtual(vpath)
            if parsed is None:
                continue
            root, rel = parsed
            path = roots.resolve(root, rel)
            if path is None or not catalog.file_visible(root, rel):
                continue
            inner = (
                posixpath.relpath(rel, base)
                if base and rel.startswith(base + "/")
                else rel
            )
            prefix = "Plots/" if root == PLOTS and sides != PLOTS_ONLY else ""
            items.append(ZipItem(path, prefix + inner, path.stat().st_size))
        if not items:
            abort(400, "No file selected.")
        folder = (base.rpartition("/")[2] or "results") + "_selection"
        return zip_response(items, archive_name(folder))

    @app.route("/api/stats")
    def api_stats() -> Response:
        """Folder sizes for the "…" placeholders (computed in the background)."""
        sides = _sides_from_request()
        out: dict[str, dict | None] = {}
        for p in request.args.getlist("p")[:500]:
            rel = clean_rel(p)
            if rel is None:
                continue
            present = [s for s in sides if catalog.folder_visible(s, rel)]
            stats = catalog.merged_stats(rel, present) if present else None
            out[p] = (
                None
                if stats is None
                else {
                    "size": human_size(stats.size),
                    "files": stats.files,
                    "newest": fmt_time(stats.newest),
                }
            )
        return jsonify(out)

    return app


# -- command line ------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    env = os.environ
    p = argparse.ArgumentParser(
        description="Read-only web viewer for Results/ and Plots/."
    )
    p.add_argument(
        "--results",
        default=env.get("GMOS_RESULTS", "Results"),
        help="results root (env GMOS_RESULTS, default ./Results)",
    )
    p.add_argument(
        "--plots",
        default=env.get("GMOS_PLOTS", "Plots"),
        help="plots root (env GMOS_PLOTS, default ./Plots)",
    )
    p.add_argument("--host", default="0.0.0.0", help="listen address (default 0.0.0.0)")
    p.add_argument("--port", type=int, default=8050, help="port (default 8050)")
    p.add_argument(
        "--password",
        default=env.get("GMOS_WEBVIEW_PASSWORD", DEFAULT_PASSWORD),
        help="shared password (env GMOS_WEBVIEW_PASSWORD, default 'gmos')",
    )
    p.add_argument(
        "--preview-rows", type=int, default=10, help="CSV data rows shown in a preview"
    )
    p.add_argument(
        "--ignore-file", default=None, help="replaces the default .webviewignore"
    )
    p.add_argument(
        "--no-ignore",
        action="store_true",
        help="show everything: no .webviewignore rules, no empty-folder rule",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cfg = ViewerConfig(
        results=args.results,
        plots=args.plots,
        password=args.password,
        preview_rows=max(0, args.preview_rows),
        ignore_file=args.ignore_file,
        no_ignore=args.no_ignore,
    )
    for label, folder in (("results", cfg.results), ("plots", cfg.plots)):
        if not Path(folder).is_dir():
            print(f"warning: {label} root {folder!r} is not a folder", file=sys.stderr)
    app = create_app(cfg)
    print(f"GMOS-LIA web viewer on http://{args.host}:{args.port}/", file=sys.stderr)
    app.run(host=args.host, port=args.port, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
