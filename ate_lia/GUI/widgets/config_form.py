"""The generated form for ``[experiment]`` and ``[ate]`` (REQUIREMENTS §4.2, §5.2).

One row per ``FieldState`` of the ``ConfigSession``. Every row shows the field
name (help text as tooltip, G-CFG-5), an "overridden" mark, the editor, the
dataclass default, a reset button (G-CFG-3) and an error line (G-CFG-6).
Editors follow the §5.2 table; forced fields (G-CFG-4) are read-only.

Rows only change their ``FieldState`` in ``collect()``; an edit marks the
field overridden at once.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from ..schema import (
    SWEEP_SCALES,
    FieldSpec,
    Kind,
    ParseError,
    format_scalar,
    format_value,
    is_sweep_table,
    parse_raw,
    parse_text,
    sweep_preview,
)
from ..session import ConfigSession, FieldState
from .common import ScrollableFrame, Tooltip

OVERRIDDEN_MARK = "●"
REQUIRED_MARK = "*"


class FieldRow:
    """Widgets of one field, in grid row ``row`` of ``parent``."""

    def __init__(
        self,
        parent: ttk.Frame,
        row: int,
        state: FieldState,
        on_change: Callable[[], None],
        locked: bool = False,
    ) -> None:
        self.locked = locked  # set elsewhere (the result-name folder field)
        self.parent = parent
        self.state = state
        self.spec: FieldSpec = state.spec
        self.on_change = on_change
        self._loading = False

        name = self.spec.name + (f" {REQUIRED_MARK}" if self.spec.required else "")
        self.name_label = ttk.Label(parent, text=name)
        self.name_label.grid(row=row, column=0, sticky="nw", padx=(4, 2), pady=2)
        help_text = self.spec.help
        if self.spec.warning:
            help_text = f"⚠ {self.spec.warning}\n\n{help_text}".strip()
        Tooltip(self.name_label, help_text or "(no help text in the example file)")

        self.mark_label = ttk.Label(parent, text="", width=2, foreground="#1f4e9e")
        self.mark_label.grid(row=row, column=1, sticky="nw", pady=2)
        Tooltip(self.mark_label, "overridden in the file")

        self.editor = ttk.Frame(parent)
        self.editor.grid(row=row, column=2, sticky="ew", pady=2)
        self.build_editor(self.editor)

        default = self.spec.default_text()
        if self.spec.is_forced:
            default = "forced by the experiment name"
        elif locked:
            default = "set from 'Result name' when the run starts"
        self.default_label = ttk.Label(
            parent, text=f"default: {default}", foreground="#666666"
        )
        self.default_label.grid(row=row, column=3, sticky="nw", padx=6, pady=2)

        self.reset_button = ttk.Button(parent, text="↺", width=3, command=self.reset)
        self.reset_button.grid(row=row, column=4, sticky="nw", pady=2)
        Tooltip(self.reset_button, "reset to default (remove from the file)")
        if self.spec.is_forced or locked:
            self.reset_button.state(["disabled"])

        self.error_label = ttk.Label(parent, text="", foreground="#c00000")
        self.error_label.grid(row=row + 1, column=2, columnspan=3, sticky="w")
        self.error_label.grid_remove()

        self.load()

    # -- to override in subclasses --------------------------------------------

    def build_editor(self, frame: ttk.Frame) -> None:
        raise NotImplementedError

    def set_value(self, value: Any) -> None:
        raise NotImplementedError

    def get_value(self) -> Any:
        """The TOML-form value; raises ``ParseError``."""
        raise NotImplementedError

    def set_enabled(self, enabled: bool) -> None:
        for child in self._all_children(self.editor):
            try:
                child.state(["!disabled"] if enabled else ["disabled"])  # type: ignore[attr-defined]
            except (AttributeError, tk.TclError):
                pass

    # -- common -----------------------------------------------------------------

    @staticmethod
    def _all_children(widget: tk.Misc) -> list[tk.Misc]:
        out: list[tk.Misc] = []
        for child in widget.winfo_children():
            out.append(child)
            out.extend(FieldRow._all_children(child))
        return out

    def load(self) -> None:
        self._loading = True
        try:
            value = self.spec.forced if self.spec.is_forced else self.state.value
            self.set_value(value)
        finally:
            self._loading = False
        self.update_mark()
        if self.spec.is_forced or self.locked:
            self.set_enabled(False)

    def changed(self, *_args: object) -> None:
        if self._loading or self.spec.is_forced:
            return
        self.state.overridden = True
        self.update_mark()
        self.clear_error()
        self.on_change()

    def update_mark(self) -> None:
        self.mark_label.configure(text=OVERRIDDEN_MARK if self.state.overridden else "")

    def reset(self) -> None:
        self.state.reset()
        self.load()
        self.clear_error()
        self.on_change()

    def collect(self) -> str | None:
        """Store the editor value in the ``FieldState``; return an error or None."""
        if self.spec.is_forced or not self.state.overridden:
            return None
        try:
            self.state.value = self.get_value()
        except ParseError as exc:
            self.show_error(str(exc))
            return str(exc)
        if self.spec.required and self.state.value in (None, ""):
            msg = f"{self.spec.name}: required"
            self.show_error(msg)
            return msg
        return None

    def show_error(self, message: str) -> None:
        self.error_label.configure(text=message)
        self.error_label.grid()

    def clear_error(self) -> None:
        self.error_label.configure(text="")
        self.error_label.grid_remove()


class OptionalMixin:
    """``X | None``: a "set" checkbox in front of the editor (unchecked → the
    key is left out)."""

    set_var: tk.BooleanVar

    def build_set_checkbox(self, frame: ttk.Frame, row: FieldRow) -> None:
        self.set_var = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(
            frame, text="set", variable=self.set_var, command=self._toggled
        )
        cb.pack(side="left", padx=(0, 4))
        self._row = row

    def _toggled(self) -> None:
        self.apply_set_state()
        self._row.changed()

    def apply_set_state(self) -> None:
        raise NotImplementedError


class EntryRow(FieldRow, OptionalMixin):
    """INT, FLOAT, STR, LIST (not sweepable) and RAW fields."""

    def build_editor(self, frame: ttk.Frame) -> None:
        if self.spec.optional:
            self.build_set_checkbox(frame, self)
        self.var = tk.StringVar()
        width = 40 if self.spec.kind in (Kind.LIST, Kind.RAW) else 18
        self.entry = ttk.Entry(frame, textvariable=self.var, width=width)
        self.entry.pack(side="left", fill="x", expand=True)
        self.var.trace_add("write", self.changed)
        if self.spec.kind is Kind.LIST:
            Tooltip(self.entry, "comma-separated values")
        elif self.spec.kind is Kind.RAW:
            Tooltip(self.entry, 'raw TOML value, e.g. [1, 2] or "text"')

    def set_value(self, value: Any) -> None:
        if self.spec.optional:
            self.set_var.set(value is not None)
        self.var.set(format_value(self.spec, value) if value is not None else "")
        if self.spec.optional:
            self.apply_set_state()

    def apply_set_state(self) -> None:
        self.entry.state(["!disabled"] if self.set_var.get() else ["disabled"])

    def get_value(self) -> Any:
        if self.spec.optional and not self.set_var.get():
            return None
        text = self.var.get()
        if self.spec.kind is Kind.STR:
            return text
        if self.spec.required and not text.strip():
            return None
        if self.spec.kind is Kind.BOOL:  # ``bool | None``: true/false text
            value = parse_raw(text, self.spec.name)
            if not isinstance(value, bool):
                raise ParseError(f"{self.spec.name}: write true or false")
            return value
        return parse_text(self.spec, text)


class BoolRow(FieldRow):
    def build_editor(self, frame: ttk.Frame) -> None:
        self.var = tk.BooleanVar()
        ttk.Checkbutton(frame, variable=self.var, command=self.changed).pack(
            side="left"
        )

    def set_value(self, value: Any) -> None:
        self.var.set(bool(value))

    def get_value(self) -> Any:
        return bool(self.var.get())


class EnumRow(FieldRow, OptionalMixin):
    def build_editor(self, frame: ttk.Frame) -> None:
        assert self.spec.enum_cls is not None
        if self.spec.optional:
            self.build_set_checkbox(frame, self)
        self.var = tk.StringVar()
        names = [m.name for m in self.spec.enum_cls]
        self.combo = ttk.Combobox(
            frame, textvariable=self.var, values=names, state="readonly", width=16
        )
        self.combo.pack(side="left")
        self.combo.bind("<<ComboboxSelected>>", self.changed)

    def set_value(self, value: Any) -> None:
        if self.spec.optional:
            self.set_var.set(value is not None)
        self.var.set("" if value is None else str(value))
        if self.spec.optional:
            self.apply_set_state()

    def apply_set_state(self) -> None:
        self.combo.state(
            ["readonly", "!disabled"] if self.set_var.get() else ["disabled"]
        )

    def get_value(self) -> Any:
        if self.spec.optional and not self.set_var.get():
            return None
        value = self.var.get()
        if not value:
            if self.spec.required:
                return None
            raise ParseError(f"{self.spec.name}: choose a value")
        return value


class SweepRow(FieldRow, OptionalMixin):
    """``list[float]`` named in ``_SWEEP_FIELDS``: list or Sweep sub-table,
    with a preview of the expanded values."""

    def build_editor(self, frame: ttk.Frame) -> None:
        top = ttk.Frame(frame)
        top.pack(side="top", fill="x")
        if self.spec.optional:
            self.build_set_checkbox(top, self)
        self.mode_var = tk.StringVar(value="list")
        for mode in ("list", "sweep"):
            ttk.Radiobutton(
                top,
                text=mode,
                value=mode,
                variable=self.mode_var,
                command=self._mode_changed,
            ).pack(side="left")
        self.list_var = tk.StringVar()
        self.list_entry = ttk.Entry(top, textvariable=self.list_var, width=40)
        self.list_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.list_var.trace_add("write", self.changed)

        self.sweep_frame = ttk.Frame(frame)
        self.start_var = tk.StringVar()
        self.stop_var = tk.StringVar()
        self.num_var = tk.StringVar()
        self.scale_var = tk.StringVar(value="linear")
        for label, var, width in (
            ("start", self.start_var, 9),
            ("stop", self.stop_var, 9),
            ("num", self.num_var, 5),
        ):
            ttk.Label(self.sweep_frame, text=label).pack(side="left", padx=(0, 2))
            ttk.Entry(self.sweep_frame, textvariable=var, width=width).pack(
                side="left", padx=(0, 6)
            )
            var.trace_add("write", self._sweep_changed)
        ttk.Label(self.sweep_frame, text="scale").pack(side="left", padx=(0, 2))
        scale = ttk.Combobox(
            self.sweep_frame,
            textvariable=self.scale_var,
            values=list(SWEEP_SCALES),
            state="readonly",
            width=13,
        )
        scale.pack(side="left")
        scale.bind("<<ComboboxSelected>>", self._sweep_changed)
        self.preview = ttk.Label(frame, text="", foreground="#666666", wraplength=520)

    def _mode_changed(self) -> None:
        self._show_mode()
        self.changed()

    def _show_mode(self) -> None:
        if self.mode_var.get() == "sweep":
            self.list_entry.pack_forget()
            self.sweep_frame.pack(side="top", fill="x", pady=(2, 0))
            self.preview.pack(side="top", anchor="w")
            self._update_preview()
        else:
            self.sweep_frame.pack_forget()
            self.preview.pack_forget()
            self.list_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _sweep_changed(self, *_args: object) -> None:
        self._update_preview()
        self.changed()

    def _sweep_value(self) -> dict[str, Any]:
        name = self.spec.name
        try:
            start = float(self.start_var.get())
            stop = float(self.stop_var.get())
        except ValueError:
            raise ParseError(f"{name}: sweep start/stop must be numbers") from None
        try:
            num = int(self.num_var.get())
        except ValueError:
            raise ParseError(f"{name}: sweep num must be an integer") from None
        return {"start": start, "stop": stop, "num": num, "scale": self.scale_var.get()}

    def _update_preview(self) -> None:
        try:
            v = self._sweep_value()
            values = sweep_preview(v["start"], v["stop"], v["num"], v["scale"])
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self.preview.configure(text=f"preview: {exc}")
            return
        shown = ", ".join(format_scalar(x) for x in values[:12])
        if len(values) > 12:
            shown += f", … ({len(values)} values)"
        self.preview.configure(text=f"→ {shown}")

    def set_value(self, value: Any) -> None:
        if self.spec.optional:
            self.set_var.set(value is not None)
        if is_sweep_table(value):
            self.mode_var.set("sweep")
            self.start_var.set(format_scalar(value["start"]))
            self.stop_var.set(format_scalar(value["stop"]))
            self.num_var.set(str(value["num"]))
            self.scale_var.set(value.get("scale", "linear"))
            self.list_var.set("")
        else:
            self.mode_var.set("list")
            self.list_var.set(
                format_value(self.spec, value) if value is not None else ""
            )
        self._show_mode()
        if self.spec.optional:
            self.apply_set_state()

    def apply_set_state(self) -> None:
        enabled = self.set_var.get()
        for child in self._all_children(self.editor):
            try:
                if isinstance(child, ttk.Checkbutton):
                    continue
                child.state(["!disabled"] if enabled else ["disabled"])  # type: ignore[attr-defined]
            except (AttributeError, tk.TclError):
                pass

    def get_value(self) -> Any:
        if self.spec.optional and not self.set_var.get():
            return None
        if self.mode_var.get() == "sweep":
            value = self._sweep_value()
            try:
                sweep_preview(
                    value["start"], value["stop"], value["num"], value["scale"]
                )
            except Exception as exc:  # noqa: BLE001
                raise ParseError(f"{self.spec.name}: {exc}") from None
            return value
        return parse_text(self.spec, self.list_var.get())


class NestedRow(FieldRow):
    """``heater1``/``heater3``: an "enabled" checkbox and the sub-fields."""

    def build_editor(self, frame: ttk.Frame) -> None:
        self.enabled_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frame, text="enabled", variable=self.enabled_var, command=self._toggled
        ).pack(side="left", padx=(0, 6))
        self.sub_vars: dict[str, tk.StringVar] = {}
        self.sub_entries: list[ttk.Entry] = []
        for sub in self.spec.nested:
            label = ttk.Label(frame, text=sub.name)
            label.pack(side="left", padx=(0, 2))
            if sub.help:
                Tooltip(label, sub.help)
            var = tk.StringVar()
            entry = ttk.Entry(frame, textvariable=var, width=9)
            entry.pack(side="left", padx=(0, 6))
            var.trace_add("write", self.changed)
            self.sub_vars[sub.name] = var
            self.sub_entries.append(entry)

    def _toggled(self) -> None:
        self._apply_enabled()
        self.changed()

    def _apply_enabled(self) -> None:
        for entry in self.sub_entries:
            entry.state(["!disabled"] if self.enabled_var.get() else ["disabled"])

    def set_value(self, value: Any) -> None:
        self.enabled_var.set(isinstance(value, dict))
        for sub in self.spec.nested:
            v = value.get(sub.name) if isinstance(value, dict) else None
            if v is None and sub.default is not None and not sub.required:
                v = sub.default
            self.sub_vars[sub.name].set("" if v is None else format_scalar(v))
        self._apply_enabled()

    def get_value(self) -> Any:
        if not self.enabled_var.get():
            return None
        result: dict[str, Any] = {}
        for sub in self.spec.nested:
            text = self.sub_vars[sub.name].get()
            if not text.strip():
                if sub.required:
                    raise ParseError(f"{self.spec.name}.{sub.name}: required")
                continue
            if sub.kind in (Kind.INT, Kind.FLOAT, Kind.STR, Kind.LIST, Kind.RAW):
                result[sub.name] = parse_text(sub, text)
            elif sub.kind is Kind.BOOL:
                result[sub.name] = text.strip().lower() in ("1", "true", "yes")
            else:
                result[sub.name] = text
        return result


def make_row(
    parent: ttk.Frame,
    row: int,
    state: FieldState,
    on_change: Callable[[], None],
    locked: bool = False,
) -> FieldRow:
    spec = state.spec
    if spec.kind is Kind.BOOL and not spec.optional:
        return BoolRow(parent, row, state, on_change, locked)
    if spec.kind is Kind.ENUM:
        return EnumRow(parent, row, state, on_change, locked)
    if spec.kind is Kind.LIST and spec.sweepable:
        return SweepRow(parent, row, state, on_change, locked)
    if spec.kind is Kind.NESTED:
        return NestedRow(parent, row, state, on_change, locked)
    return EntryRow(parent, row, state, on_change, locked)


class ConfigForm(ttk.Frame):
    """Both sections, rebuilt whenever another config is opened."""

    def __init__(self, master: tk.Misc, on_change: Callable[[], None]) -> None:
        super().__init__(master)
        self.on_change = on_change
        self.scroll = ScrollableFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.rows: dict[tuple[str, str], FieldRow] = {}
        self.session: ConfigSession | None = None
        self.locked: str | None = None

    def load(self, session: ConfigSession, locked: str | None = None) -> None:
        """Build the rows. ``locked`` names an [experiment] field shown
        read-only because it is set from the result name (G-OUT-1)."""
        self.session = session
        self.locked = locked
        for child in self.scroll.inner.winfo_children():
            child.destroy()
        self.rows.clear()
        inner = self.scroll.inner
        inner.columnconfigure(2, weight=1)
        r = 0
        r = self._unknown_banner(inner, r)
        for table, states in (
            ("experiment", session.experiment_fields),
            ("ate", session.ate_fields),
        ):
            title = f"[{table}]"
            if table == "experiment" and session.info.config_cls is not None:
                title += f"  ({session.info.config_cls.__name__})"
            if table == "ate":
                title += "  (ATEConfig: ESD, fan, heaters, debug_device_io)"
            ttk.Label(inner, text=title, font="TkHeadingFont").grid(
                row=r, column=0, columnspan=5, sticky="w", pady=(8, 2), padx=4
            )
            r += 1
            for name, state in states.items():
                self.rows[(table, name)] = make_row(
                    inner,
                    r,
                    state,
                    self.on_change,
                    locked=table == "experiment" and name == locked,
                )
                r += 2
        self.scroll.scroll_to_top()

    def _unknown_banner(self, inner: ttk.Frame, r: int) -> int:
        assert self.session is not None
        unknown = self.session.unknown_keys()
        for table, keys in unknown.items():
            for key in keys:
                frame = ttk.Frame(inner)
                frame.grid(row=r, column=0, columnspan=5, sticky="ew", padx=4)
                ttk.Label(
                    frame,
                    text=f"⚠ [{table}] {key}: not a field of this experiment "
                    "(the CLI refuses unknown keys)",
                    foreground="#c00000",
                ).pack(side="left")
                ttk.Button(
                    frame,
                    text="Remove from file",
                    command=lambda t=table, k=key: self._remove_unknown(t, k),
                ).pack(side="left", padx=6)
                r += 1
        return r

    def _remove_unknown(self, table: str, key: str) -> None:
        assert self.session is not None
        self.collect()
        self.session.remove_unknown_key(table, key)
        self.load(self.session, self.locked)
        self.on_change()

    def collect(self) -> list[str]:
        """Store all editor values in the session; return parse errors."""
        errors = []
        for row in self.rows.values():
            row.clear_error()
            err = row.collect()
            if err:
                errors.append(err)
        return errors

    def show_errors(self, message: str, field_names: list[str]) -> None:
        shown = False
        for (table, name), row in self.rows.items():
            if name in field_names:
                row.show_error(message)
                shown = True
        if not shown and self.rows:
            # Not tied to a field: show it on the first row of [experiment].
            next(iter(self.rows.values())).show_error(message)

    def refresh_row(self, table: str, name: str) -> None:
        row = self.rows.get((table, name))
        if row is not None:
            row.load()
