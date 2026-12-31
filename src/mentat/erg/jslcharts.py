"""The part of jslread.py that turns the charts of a JMP script into mentat's own (erg/spec.py)."""
from __future__ import annotations

from .jsl import Node
from .jslbase import LOOK, No, Tab, slug
from .jslsteps import Steps

LOOKS = {"sendtoreport", "size", "showcontrolpanel", "showlegend", "fittowindow", "legend", "invisible", "position", "jitter", "roworder", "nlegend", "showpoints",
         "framesize", "automaticrecalc", "summarystatistic", "barstyle", "label", "points", "x", "y", "variables", "elements", "cause", "column", "quantiles",
         "smoothness", "side", "boxplottype", "horizontallayout", "vertical", "moments", "moremoments", "summarystatistics", "histogram", "outlierboxplot", "stack"}
# What an element of Graph Builder becomes
SHAPES = {"bar": "bar", "points": "scatter", "line": "line", "boxplot": "compare", "histogram": "histogram"}
PLATFORMS = {"graphbuilder", "distribution", "oneway", "bivariate", "paretoplot", "variabilitychart"}
NO_CHART = {"controlchart", "controlchartbuilder", "runchart", "fitmodel", "tabulate", "contingency", "chart", "overlayplot", "multivariate", "contourplot", "surfaceplot",
            "scatterplotmatrix", "partition", "cellplot", "bubbleplot", "processcapability", "capability", "timeseries", "neural", "logistic", "matchedpairs", "scatterplot3d",
            "principalcomponents", "hierarchicalcluster", "kmeanscluster", "discriminant", "nonlinear", "lifedistribution", "ternaryplot", "parallelplot", "treemap"}


class Charts(Steps):
    charts = PLATFORMS | NO_CHART

    def _drawn(self, node: Node, parts: list[Node]) -> object:
        return self.chart(self.now(), node)
    _call_graphbuilder = _call_distribution = _call_oneway = _call_bivariate = _call_paretoplot = _call_variabilitychart = _drawn

    def _table_graphbuilder(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        return self.chart(tab, message)
    _table_distribution = _table_oneway = _table_bivariate = _table_paretoplot = _table_variabilitychart = _table_graphbuilder

    def unknown(self, name: str) -> No:
        return No("mentat has no such chart or analysis") if name in NO_CHART else super().unknown(name)

    def _call_platform(self, node: Node, parts: list[Node]) -> object:
        if len(parts) != 2 or parts[1].kind != "call":
            raise No("mentat doesn't know this command")
        if parts[1].key not in PLATFORMS:
            raise No("mentat has no such chart or analysis")
        return self.chart(self.table(parts[0]), parts[1])

    def chart(self, tab: Tab, node: Node) -> object:
        self.sound(tab)
        kind, parts, before = node.key, node.parts, len(self.found.charts)
        if any(p.calls("where") for q in parts if "datafilter" in q.key for p in q.all()):
            raise No("which rows its own filter leaves isn't known")
        if any(p.calls("freq", "frequency", "weight") and not (kind == "paretoplot" and p.key == "freq" and p in parts) for p in node.all()):
            raise No("mentat's charts can't count a row more than once, or by a weight")
        role = lambda name, box=parts: [c for p in box if p.calls(name) for c in p.parts if c.kind != "call" or c.calls("column")]
        fit = lambda *names: [self.column(tab, c) for name in names for c in role(name)]
        rows = next((self.where(tab, p.parts[0]) for p in parts if p.calls("where") and p.parts), [])
        made: list[dict] = []
        if kind == "graphbuilder":
            made = self._graph(tab, parts, role)
        elif kind == "paretoplot":
            cause, freq = fit("cause", "y"), fit("freq")
            made = [{"chart": "bar", "x": c, **({"y": freq[0], "stat": "sum"} if freq else {})} for c in cause]
            self.leave("The order of a Pareto plot, largest first, and its line of running percent")
            for p in parts:
                if p.calls("x"):
                    self.leave(f"In {node.said}: {self.script.source(p, 80)}")
        elif kind == "distribution":
            for p in parts:
                if p.calls("continuousdistribution", "nominaldistribution", "y", "column", "columns"):
                    for c in [c for q in p.parts for c in (q.parts if q.calls("column") and q.parts and q.parts[0].kind != "text" else [q]) if c.kind in ("column", "name") or c.calls("column")] if p.key != "column" else [p]:
                        short = self.column(tab, c)
                        plain = p.key != "nominaldistribution" and self.kinds.get((tab.name, short)) != "category"
                        made.append({"chart": "histogram", "y": short} if plain else {"chart": "bar", "x": short})
        elif kind == "bivariate":
            made = [{"chart": "scatter", "x": x, "y": y} for y in fit("y") for x in fit("x")]
        else:  # Oneway, Variability Chart
            groups = fit("x")
            made = [{"chart": "compare", "y": y, "group": g} for y in fit("y") for g in (groups if kind == "oneway" else groups[:1])]
            if len(groups) > 1 and kind != "oneway":
                self.leave(f"Groups inside groups: {', '.join(groups[1:])}")
        if not made:
            raise No("which columns it draws isn't known")
        for p in parts:
            if p.kind in ("call", "name") and p.key not in LOOKS and p.key not in ("where", "continuousdistribution", "nominaldistribution", "columns", "freq"):
                self.leave(f"In {node.said}: {self.script.source(p, 80)}")
        title = self._title(node)
        for d in made:
            for f in ("y", "group", "x"):
                if f in d and not (f == "x" and d["chart"] not in ("bar", "scatter")) and d.get("stat") != "count":
                    want = "number" if f == "y" or d["chart"] == "scatter" else "category"
                    if f != "x" or d["chart"] == "bar":
                        self.kinds.setdefault((tab.name, d[f]), want)
            told = " by ".join(self._label(tab, d[f]) for f in ("y", "x", "group") if f in d and (f != "group" or "x" not in d))
            name = slug(title if title and len(made) == 1 else told, self.found.charts, "chart")
            self.put(self.found.lines, ("chart", name), self.at)
            self.put(self.found.charts, name, {"title": title if title and len(made) == 1 else told, "table": tab.name, "chart": {**d, **({"where": rows} if rows else {})}})
        self.hang(tab.name)
        if before < len(self.found.charts) and any(p.calls("sendtoreport") for p in parts):
            self.leave("Colors, sizes, axis settings and lines that the script adds to its charts")
        return LOOK

    def _label(self, tab: Tab, short: str) -> str:
        return next((said for table in self.found.tables.values() for said in [table.get("labels", {}).get(short) or table.get("expect", {}).get(short, {}).get("column")] if said), short)

    def _title(self, node: Node) -> str:
        """The one that the script gives the chart, if it can be told."""
        for p in node.all():
            if p.calls("dispatch") and len(p.parts) == 4 and (p.parts[1].said == "graph title" or p.parts[2].key == "outlinebox"):
                for q in p.parts[3].all():
                    if q.calls("settext", "settitle") and q.parts:
                        try:
                            return self.plain(q.parts[0])
                        except No:
                            return ""
        return ""

    def _graph(self, tab: Tab, parts: list[Node], role) -> list[dict]:
        variables = next((p.parts for p in parts if p.calls("variables")), [])
        fit = lambda name: [self.column(tab, c) for c in role(name, variables)]
        x, y, group = fit("x"), fit("y"), fit("overlay") or fit("color")
        for p in variables:
            if p.kind == "call" and p.key not in ("x", "y", "overlay") and not (p.key == "color" and not fit("overlay")):
                self.leave(f"In Graph Builder: {self.script.source(p, 80)}")
        drawn = [e for p in parts if p.calls("elements") for e in p.parts if e.kind == "call" and e.key != "position"]
        shapes = [e for e in drawn if e.key in SHAPES]
        if not shapes:
            raise No("mentat has no such chart")
        shape = min(shapes, key=lambda e: ["line", "bar", "boxplot", "histogram", "points"].index(e.key))
        for e in drawn:
            if e is not shape:
                self.leave(f"In the same graph: {self.script.source(Node(e.kind, e.said, [], e.start, e.start + len(e.said)), 40)}")
        kind, kinds = SHAPES[shape.key], self.kinds
        told = next((s.parts[0].said.lower() for s in shape.parts if s.calls("summarystatistic") and s.parts), "")
        if kind == "scatter" and told not in ("", "none"):
            raise No(f"mentat's points are the rows, not their {told}")
        stat = told or "mean"
        text = lambda c: kinds.get((tab.name, c)) == "category"
        if kind == "bar" and x and y and text(y[0]) and not text(x[0]):  # lying bars
            x, y = y, x
        out = []
        for one in y or [""]:
            if kind == "histogram":
                d = {"chart": kind, "y": one or (x or [""])[0]}
            elif kind == "compare" or kind == "scatter" and x and text(x[0]):
                d = {"chart": "compare", "y": one, "group": (x or group or [""])[0]}
            elif kind == "line" and x and text(x[0]):
                self.leave("The line between the groups: mentat draws bars")
                d = {"chart": "bar", "x": x[0], "y": one}
            else:
                d = {"chart": kind, "x": (x or [""])[0], **({"y": one} if one or kind != "bar" else {})}
            if group and "group" not in d:
                d["group"] = group[0]
            elif group and d["group"] != group[0]:
                self.leave(f"Colors by {group[0]}")
            if d["chart"] in ("bar", "line") and "y" in d and stat != "mean":
                if stat not in ("median", "min", "max", "sum"):
                    raise No(f"mentat's charts have no {stat}")
                d["stat"] = stat
            if "" in d.values():
                raise No("which columns it draws isn't known")
            out.append(d)
        if len(x) > 1:
            self.leave(f"More columns along the x axis: {', '.join(x[1:])}")
        return out
