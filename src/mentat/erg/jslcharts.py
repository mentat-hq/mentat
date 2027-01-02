"""The part of jslread.py that turns the charts of a JMP script into mentat's own (erg/spec.py)."""
from __future__ import annotations

import re

from . import spec
from .jsl import Node, key
from .jslbase import LOOK, Col, No, Tab, slug
from .jslsteps import Steps

LOOKS = {"sendtoreport", "size", "showcontrolpanel", "showlegend", "fittowindow", "legend", "invisible", "position", "jitter", "roworder", "nlegend", "showpoints",
         "framesize", "automaticrecalc", "summarystatistic", "barstyle", "label", "points", "x", "y", "variables", "elements", "cause", "column", "quantiles",
         "smoothness", "side", "boxplottype", "horizontallayout", "vertical", "moments", "moremoments", "summarystatistics", "histogram", "outlierboxplot", "stack"}
# What an element of Graph Builder becomes
SHAPES = {"bar": "bar", "points": "scatter", "line": "line", "boxplot": "compare", "histogram": "histogram"}
PLATFORMS = {"controlchart", "controlchartbuilder", "graphbuilder", "distribution", "oneway", "bivariate", "paretoplot", "variabilitychart"}
NO_CHART = {"runchart", "fitmodel", "tabulate", "contingency", "chart", "overlayplot", "multivariate", "contourplot", "surfaceplot",
            "scatterplotmatrix", "partition", "cellplot", "bubbleplot", "processcapability", "capability", "timeseries", "neural", "logistic", "matchedpairs", "scatterplot3d",
            "principalcomponents", "hierarchicalcluster", "kmeanscluster", "discriminant", "nonlinear", "lifedistribution", "ternaryplot", "parallelplot", "treemap"}
SHOWN = {"showcenterline", "showcontrollimits", "shadezones", "connectpoints", "showpoints", "needle"}  # what a control chart shows, which changes no number
OF_CONTROL = {"samplesize", "groupsize", "ksigma", "rangespan", "samplelabel", "chartcol", "variables", "phase", "chart", "showtwoshewhartcharts"}  # _single() looks at them
TYPED = {"lcl": "low", "avg": "center", "ucl": "high", "sigma": "sigma"}  # control limits that the script gives itself
OWN = TYPED.keys() | {"phaselevel"}
# What the label of a line says it is. UCL and LCL come from the readings themselves, so they are no limits of the file
LIMITS = {"low": "lsl|lower spec|low spec|min spec|spec min", "high": "usl|upper spec|high spec|max spec|spec max", "target": "target"}


class Charts(Steps):
    charts = PLATFORMS | NO_CHART

    def __init__(self, *args):
        super().__init__(*args)
        self.typed: list[tuple[Tab, str, list[Node]]] = []  # the control limits that a column has, such as XBar( LCL( 45 ), UCL( 55 ) )
        self.drawn: list[dict] = []  # each line at a limit: table, column, which, value, whose, where, line

    def _drawn(self, node: Node, parts: list[Node]) -> object:
        return self.chart(self.now(), node)
    _call_graphbuilder = _call_distribution = _call_oneway = _call_bivariate = _call_paretoplot = _call_variabilitychart = _call_controlchart = _call_controlchartbuilder = _drawn

    def _table_graphbuilder(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        return self.chart(tab, message)
    _table_distribution = _table_oneway = _table_bivariate = _table_paretoplot = _table_variabilitychart = _table_controlchart = _table_controlchartbuilder = _table_graphbuilder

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
        elif kind in ("controlchart", "controlchartbuilder"):
            phase = self._phase(node, parts)
            label, columns = self._subgroups(node, parts) or (None, [(c, "", own) for c, own in self._single(node, parts)])
            if len(columns) > 1 and node.key == "controlchartbuilder" and any(own for *_, own in columns):
                raise No("which of its columns the control limits are for isn't sure")
            columns = [(c, within, self._fixed(own, self._of_column(tab, c), within, phase is not None)) for c, within, own in columns]
            if not (x := self.column(tab, label) if label else self.order(tab)):
                raise No("which column puts the points of a control chart in order isn't known, and a mentat file keeps no order of rows")
            if any(self.kinds.get((tab.name, self.column(tab, c))) == "category" for c, *_ in columns):
                raise No("a control chart takes numbers, and one of its columns is a category")
            made = [{"chart": "control", "x": x, "y": self.column(tab, c), **({"within": within} if label else {}), **({"fixed": fixed} if fixed else {}), **({"phase": self.column(tab, phase)} if phase else {})} for c, within, fixed in columns]
            if phase:
                self.leave(f"The phases follow each other by their first {self._label(tab, x)}. If that is a number or a time, a {self._label(tab, made[0]['phase'])} that comes back later is a phase of its own; what JMP does then wasn't compared")
            source = self.found.tables[tab.name]["from"]
            while "table" in source:
                source = self.found.tables[source["table"]]["from"]
            if source.get("file", "").lower().endswith(".jmp") and not all(isinstance(d.get("fixed"), dict) and ("within" in d["fixed"] or not label) for d in made):
                self.leave("Control limits that a column of the JMP table may hold itself: mentat doesn't look for them and works the limits out from the readings")
            self.leave(f"All rows with the same {self._label(tab, x)} are one subgroup, wherever they stand" if label else f"The points of a control chart go by {self._label(tab, x)}, as the rows do in the script. Rows with the same {self._label(tab, x)} count as one point, their mean")
        else:  # Oneway, Variability Chart
            groups = fit("x")
            if kind != "oneway":
                groups = [self.both(tab, groups)] if groups else []
            made = [{"chart": "compare", "y": y, "group": g} for y in fit("y") for g in groups]
        if not made:
            raise No("which columns it draws isn't known")
        if each := fit("by") + ([self.column(tab, c) for p in parts if p.calls("variables") for name in ("groupx", "groupy", "wrap", "page") for c in role(name, p.parts)] if kind == "graphbuilder" else []):
            for d in made:
                d["group"] = self.both(tab, [*each, *([d["group"]] if "group" in d and d["group"] not in each else [])])
            self.leave(f"One chart for each {' and '.join(self._label(tab, c) for c in each)}: mentat shows them as groups in one chart" + (", and its test takes all of them together" if any(d["chart"] == "compare" for d in made) else ""))
        if any(d.get("phase") and d["phase"] in (d["x"], d["y"], d.get("group")) for d in made):
            raise No("the column of the phases already is another part of the chart")
        for p in parts:
            if p.kind in ("call", "name") and p.key not in LOOKS and not (kind.startswith("controlchart") and p.key in OF_CONTROL) and p.key not in ("where", "continuousdistribution", "nominaldistribution", "columns", "freq", "by"):
                self.leave(f"In {node.said}: {self.script.source(p, 80)}")
        title = self._title(node)
        for d in made:
            for f in ("y", "group", "phase", "x"):
                if f in d and not (f == "x" and d["chart"] not in ("bar", "scatter")) and d.get("stat") != "count":
                    want = "number" if f == "y" or d["chart"] == "scatter" else "category"
                    if f != "x" or d["chart"] == "bar":
                        self.kinds.setdefault((tab.name, d[f]), want)
            told = " by ".join(self._label(tab, d[f]) for f in ("y", "x", "group") if f in d and (f != "group" or "x" not in d))
            name = slug(title if title and len(made) == 1 else told, self.found.charts, "chart")
            self.mark(("chart", name))
            self.put(self.found.charts, name, {"title": title if title and len(made) == 1 else told, "table": tab.name, "chart": {**d, **({"where": rows} if rows else {})}})
        self.hang(tab.name)
        if before < len(self.found.charts) and any(p.calls("sendtoreport") for p in parts):
            self.leave("Colors, sizes, axis settings and drawings that the script adds to its charts")
        for p in parts:
            if p.calls("sendtoreport"):
                self._lines(tab, node, p, made, rows)
        return LOOK

    def _col_setproperty(self, col: Col, message: Node, parts: list[Node]) -> None:
        """Only control limits matter: any other property changes no number of a chart."""
        try:
            what = key(said).replace(" ", "") if parts and isinstance(said := self.value(parts[0]), str) else None
        except No:
            what = None
        if what == "controllimits" or parts and parts[0].kind != "text" and what in ("sigma", None):  # with its name in a variable _of_column() counts one too many, and refuses
            self.add(self.typed, (col.tab, col.name, [c for p in parts[1:] for c in (p.parts if p.kind == "list" else [p])]))

    def _of_column(self, tab: Tab, node: Node) -> dict[str, list[Node]]:
        """The control limits that the script gave this column before."""
        said = len(re.findall(r'(?i)property\s*\(\s*"\s*(?:control\s*limits|sigma)\s*"', "\n".join(s.text for s in (self.script, *self.script.included))))
        if said != len(self.typed):  # in a new column, for a whole table, after the chart, or a sigma
            raise No("the script gives control limits of its own in a way that mentat doesn't read")
        short, names = self.column(tab, node), [self.key(name, tab.name) for _, name, _ in self.typed]
        mine = [(at, own) for (at, _, own), name in zip(self.typed, names) if self.cols[tab.name].get(name) == short]
        if len(mine) > 1 or mine and mine[0][0] is not tab or any((tab.name, name) in self.gone for name in names):
            raise No("which of the script's own control limits count for this chart isn't sure")
        given = mine[0][1] if mine else []
        if any(c.key in TYPED for c in given):
            raise No("the script gives control limits without the kind of chart they are for")
        if len({c.key for c in given}) < len(given) or any(c.kind != "call" or not c.parts or any(p.key not in TYPED for p in c.parts) for c in given):
            raise No("the script gives control limits of its own in a way that mentat doesn't read")
        return {c.key: c.parts for c in given}

    def _phase(self, node: Node, parts: list[Node]) -> Node | None:
        """The column whose values each have control limits of their own."""
        said = [c for p in parts for q in (p.parts if p.calls("variables") else [p]) if q.calls("phase") for c in q.parts]
        if len(said) > 1:
            raise No("mentat takes one column for the phases of a control chart, not several: " + self.script.source(node, 60))
        return said[0] if said else None

    def _fixed(self, own: dict[str, list[Node]], column: dict[str, list[Node]], within: str, phases: bool = False) -> dict | list[dict]:
        """Typed control limits as a mentat chart has them, from what each part of the chart says of its own, or its column."""
        if phases and (own or column):
            if column or any(p.key != "phaselevel" for given in own.values() for p in given):
                raise No("the script gives one set of control limits for a chart with phases, and which of them it counts for isn't known")
            levels: dict[str, dict[str, list[Node]]] = {}
            for part, given in own.items():
                for level in given:
                    name = level.parts[0] if level.kind == "call" and level.parts else None
                    if not name or name.kind not in ("text", "number") or part in levels.setdefault(name.said, {}):
                        raise No("which phase the control limits are for isn't sure: " + self.script.source(level, 60))
                    if any(p.key not in TYPED for p in level.parts[1:]):
                        raise No("mentat doesn't know all of what the script says of a phase: " + self.script.source(level, 60))
                    levels[name.said][part] = level.parts[1:]
            fixed = [{"phase": name, **one} for name, of in levels.items() if (one := self._fixed({k: v for k, v in of.items() if v}, {}, within))]
            if wrong := spec.fixed_wrong(fixed, within or None, "phase") if fixed else "":
                raise No(f"the control limits that the script gives don't fit: {wrong}")
            return fixed
        if any(p.key == "phaselevel" for given in own.values() for p in given):
            raise No("the script gives limits for phases without saying which column holds the phases")
        if own and column:
            raise No("both the chart and its column have control limits of their own, and which JMP takes isn't known")
        own = own or column
        means = {"xbar"} if within else {"individualmeasurement"}
        spread = {"range": "r", "sd": "s", "": "movingrange"}[within]
        limits = {k: self._three(parts) for k, parts in own.items()}
        if odd := limits.keys() - means - {spread}:
            raise No(f"the script gives control limits for another kind of chart: {', '.join(sorted(odd))}")
        limits = {k: v for k, v in limits.items() if v}
        if not limits.keys() - {"movingrange"}:
            return {}
        fixed, beside = next((v for k, v in limits.items() if k in means), {}), limits.get(spread, {}) if within else {}
        if not {"low", "high"} <= fixed.keys() or beside and not {"low", "high"} <= beside.keys():
            raise No("the script gives only some of the control limits, and what JMP takes for the others isn't known")
        fixed = fixed | ({"within": beside} if beside else {})
        if wrong := spec.fixed_wrong(fixed, within or None):
            raise No(f"the control limits that the script gives don't fit: {wrong}")
        return fixed

    def _three(self, parts: list[Node]) -> dict:
        """LCL( 45 ), Avg( 50 ), UCL( 55 ), and nothing for a part without a number."""
        out = {}
        for p in parts:
            if (which := TYPED.get(p.key)) and p.kind == "call":
                try:
                    value = self.value(p.parts[0]) if len(p.parts) == 1 else None
                except No:
                    value = None
                if type(value) not in (int, float) or which in out:
                    raise No("a control limit in the script isn't a plain number, or is there twice: " + self.script.source(p, 60))
                out[which] = value
        if (sigma := out.pop("sigma", None)) is not None:
            if not {"low", "high"} <= out.keys():
                raise No("the script gives the spread itself, and mentat works it out from the readings")
            self.leave(f"The spread that the script gives beside its control limits, {sigma:.12g}: mentat takes the limits as they are, and works out from the readings what isn't given")
        return {k: out[k] for k in ("low", "center", "high") if k in out}

    def _subgroups(self, node: Node, parts: list[Node]) -> tuple[Node, list[tuple[Node, str, dict]]] | None:
        """What tells the subgroups apart, and the columns with where each one's spread comes from and the limits typed for it. None for a chart of single readings."""
        builder, labels, sizes, columns, both, odd, shared, shown = node.key == "controlchartbuilder", [], [], [], set(), None, {}, []
        word = lambda s: key(s.parts[0].said).replace(" ", "") if s.parts else ""
        for p in parts:
            if p.calls("chartcol") and not builder and p.parts:
                columns.append((p.parts[0], {q.key for q in p.parts[1:]}, {q.key: [r for r in q.parts if r.key in OWN] for q in p.parts[1:]}))
                odd = odd or next((r for q in p.parts[1:] for r in q.parts if r.key not in SHOWN | OWN), None)
            elif p.calls("samplesize", "samplelabel") and not builder:
                (sizes if p.key == "samplesize" else labels).extend(p.parts)
            elif p.calls("variables") and builder:
                labels += [c for q in p.parts if q.calls("subgroup") for c in q.parts]
                columns += [(c, both, shared) for q in p.parts if q.calls("y") for c in q.parts]
                odd = odd or next((q for q in p.parts if not q.calls("subgroup", "y", "phase")), None)
            elif p.calls("chart") and builder:
                said = {s.key: word(s) for q in p.parts if q.calls("points", "limits") for s in q.parts}
                spread = said.get("sigma", said.get("statistic") if said.get("statistic") != "average" else None)
                both |= {"range": {"r"}, "standarddeviation": {"s"}}.get(spread, {f"{spread}"})
                bad = said.get("statistic") not in ("average", spread) or not said.keys() <= {"statistic", "sigma"}
                odd = odd or (p if bad else next((q for q in p.parts if not q.calls("position", "points", "limits", "connectingline", "setcontrollimits")), None))
                shown.append((p, {"range": "r", "standarddeviation": "s"}.get(spread, ""), said.get("statistic") == "average"))
            elif p.calls("ksigma"):
                odd = odd or (p if word(p) not in ("3", "3.0") else None)
            elif p.kind != "nothing" and p.key not in ("by", "where", "phase", "sendtoreport", "showcontrolpanel", "size", "invisible", "showtwoshewhartcharts"):
                odd = odd or p
        if not (labels if builder else any(seen & {"xbar", "r", "s"} for _, seen, _ in columns)):
            return None
        for p, spread, means in shown:
            own = self._set_limits(p, "xbar", spread, shared)
            if own and ("xbar" in own) != means:
                raise No("whose control limits these are isn't sure: " + self.script.source(p, 60))
            shared |= own
        if odd or any(not seen <= {"xbar", "r", "s"} or {"r", "s"} <= seen or not seen and not builder for _, seen, _ in columns):
            raise No("mentat has XBar charts with R or S, and limits at 3 spreads from the readings, not this one: " + self.script.source(odd or node, 60))
        label = sizes or labels  # a number of rows says nothing of which belong together, since a mentat file keeps no order of rows
        if len(label) != 1 or label[0].kind == "number":
            raise No("which rows make a subgroup isn't known: it takes one column that says so")
        if builder and not both:
            raise No("whether the limits come from the ranges or the standard deviations isn't said in " + self.script.source(node, 60))
        if any(seen in ({"r"}, {"s"}) for _, seen, _ in columns) and not builder:
            self.leave("The script shows only how far the readings lie apart: mentat's chart has the means too")
        if any(seen == {"xbar"} for _, seen, _ in columns):
            self.leave("JMP's own choice of the spread behind the limits of the means: mentat takes the ranges")
        return label[0], [(c, "sd" if "s" in seen else "range", {k: v for k, v in own.items() if v}) for c, seen, own in columns]

    def _set_limits(self, chart: Node, means: str, spread: str, before: dict) -> dict[str, list[Node]]:
        """Chart( Position( 1 ), Set Control Limits( {LCL( 45 ), UCL( 55 )} ) ) of a Control Chart Builder: whose limits, and which."""
        given = [q for q in chart.parts if q.calls("setcontrollimits")]
        if not given:
            return {}
        place = [q.parts[0].said for q in chart.parts if q.calls("position") and len(q.parts) == 1]
        if len(given) > 1 or place not in (["1"], ["2"]) or len(given[0].parts) != 1 or given[0].parts[0].kind != "list" or any(q.key not in TYPED for q in given[0].parts[0].parts):
            raise No("whose control limits these are isn't sure: " + self.script.source(given[0], 60))
        if (whose := means if place == ["1"] else spread) in before:
            raise No("the script gives two sets of control limits for one chart")
        return {whose: given[0].parts[0].parts}

    def _single(self, node: Node, parts: list[Node]) -> list[tuple[Node, dict]]:
        """The columns of a control chart of single readings, each with the limits typed for it. Another kind has other limits, so whatever could change them is refused."""
        builder, columns, shared, hidden, zones, span = node.key == "controlchartbuilder", [], {}, False, False, 2
        for p in parts:
            one = p.parts[0] if p.kind == "call" and len(p.parts) == 1 else None
            if p.calls("samplesize", "groupsize", "ksigma", "rangespan") and not builder:
                value = float(one.said) if one and one.kind == "number" else None
                if p.key == "rangespan" and value:
                    span = value
                elif value != (3 if p.key == "ksigma" else 1):
                    raise No("mentat has control charts of single readings with limits at 3 spreads, not this one: " + self.script.source(p, 60))
            elif p.calls("samplelabel") and not builder:
                self.leave(f"The names of the points: {self.script.source(p, 80)}")
            elif p.calls("chartcol") and not builder and p.parts:
                for q in p.parts[1:]:
                    if q.key == "runchart":
                        raise No("a run chart only shows the points in the order of the rows, and a mentat file keeps no such order")
                    if q.key not in ("individualmeasurement", "movingrange") or any(r.key not in SHOWN | OWN for r in q.parts):
                        raise No("mentat has control charts of single readings with limits from the readings, not this one: " + self.script.source(q, 60))
                    if q.key == "movingrange":
                        self.leave("The chart of the moving ranges")
                    else:
                        columns.append((p.parts[0], {"individualmeasurement": own} if (own := [r for r in q.parts if r.key in OWN]) else {}))
                        hidden |= any(r.calls("showcontrollimits") and r.parts and r.parts[0].said == "0" for r in q.parts)
                        zones |= any(r.calls("shadezones") and r.parts and r.parts[0].said == "1" for r in q.parts)
            elif p.calls("variables") and builder and p.parts and all(q.calls("y", "phase") for q in p.parts):
                columns += [(c, shared) for q in p.parts if q.calls("y") for c in q.parts]
            elif p.calls("chart") and builder and all(q.calls("position", "setcontrollimits") or q.calls("points", "limits") and all(
                    s.calls("statistic", "sigma") and s.parts and key(s.parts[0].said).replace(" ", "") in (("individual", "movingrange") if s.key == "statistic" else ("movingrange",)) for s in q.parts) for q in p.parts):
                shared |= self._set_limits(p, "individualmeasurement", "movingrange", shared)
            elif p.kind != "nothing" and p.key not in ("by", "where", "phase", "sendtoreport", "showcontrolpanel", "size", "invisible", "showtwoshewhartcharts"):
                raise No("mentat has control charts of single readings only, and doesn't know this in one: " + self.script.source(p, 60))
        if not columns:  # JMP takes means of five rows then
            raise No("mentat has no such chart or analysis")
        if builder:
            self.leave("The chart of the moving ranges")
        if span != 2 and not hidden:
            raise No("mentat's control limits come from neighbouring points two by two, not from more")
        if hidden:
            self.leave("The script hides its control limits" + (" and shades the zones between them" if zones else "") + ", and mentat works them out and tells them")
        return columns

    def _lines(self, tab: Tab, node: Node, sent: Node, made: list[dict], rows: list) -> None:
        """Lines at a value, such as Dispatch( {}, "nm", ScaleBox, {Add Ref Line( 5, "Solid", "Red", "LSL" )} )."""
        axes = {id(n): self._axis(tab, node, d, made) for d in sent.parts if d.calls("dispatch") and len(d.parts) == 4 for n in d.parts[3].all()}
        for n in sent.all():
            if n.calls("addrefrange"):
                self.leave(f"A shaded range on a chart: {self.script.source(n, 80)}")
            if not n.calls("addrefline"):
                continue
            try:
                value, label = self.value(n.parts[0]) if n.parts else None, self.plain(n.parts[3]) if len(n.parts) > 3 else ""
            except No:
                value = None
            if type(value) not in (int, float):
                self.leave(f"A line on a chart, whose place or label is only known when the script runs: {self.script.source(n, 80)}")
                continue
            told = f" called {label}" if label and n.parts[3].kind == "text" else f": {self.script.source(n, 80)}" if label else ""  # from a variable it can be a name to sign in with
            said, column = f"The line at {value:.12g}{told}", axes.get(id(n), "")
            which = self._limit(label, value, self._label(tab, column) if column else "")
            if not which:
                self.leave(f"{said}: only one called LSL, USL or target, and nothing more than its value and column, becomes a limit")
            elif not column:
                self.leave(f"{said}: which column's axis it stands on isn't known, or that axis shows no single values")
            else:
                self.add(self.drawn, {"table": tab.name, "column": column, "which": which, "value": value, "where": rows, "said": said, "line": self.script.line(n), "start": self.begin})

    def _limit(self, label: str, value: float, column: str) -> str:
        """Which limit a label means: "LSL", "nm USL = 5 mm". Not "80% of USL", "Target max" or "USL" at a value that isn't its own."""
        label = label.lower().removeprefix(column.lower()) if len(label) < 100 else ""
        for which, words in LIMITS.items():
            if m := re.fullmatch(rf"[\s:_-]*(?:{words})(?: limit)?[\s:=_-]*(?:(\d+\.?\d*)\s*[^\W\d_]{{0,5}})?\s*", label):
                return which if m[1] is None or round(abs(value), len(m[1].partition(".")[2])) == float(m[1]) else ""
        return ""

    def _axis(self, tab: Tab, node: Node, sent: Node, made: list[dict]) -> str:
        """The column on the axis that a Dispatch means, or "" if that isn't sure or the axis shows no readings of it."""
        path, name, box, _ = sent.parts
        shown = {d["y"] for d in made if "y" in d and d.get("stat") not in ("sum", "count")}
        if box.kind != "name" or box.key != "scalebox":
            return ""
        if node.key in ("oneway", "variabilitychart"):  # its other axis has groups
            return shown.pop() if len(shown) == 1 and name.said.isdigit() else ""
        if node.key == "graphbuilder":
            shared = any(p.calls("y") and any(q.calls("position") for q in p.parts) for v in node.parts if v.calls("variables") for p in v.parts)
            said = name.said if path.kind == "list" and not path.parts and not shared else ""
        else:
            said = path.parts[0].said if node.key == "distribution" and path.kind == "list" and len(path.parts) == 1 and name.said == "1" else ""
        return column if (column := self.cols[tab.name].get(key(said), "")) in shown else ""

    def _finish(self) -> None:
        super()._finish()
        for table, column in dict.fromkeys((d["table"], d["column"]) for d in self.drawn):
            lines = [d for d in self.drawn if (d["table"], d["column"]) == (table, column)]
            limits = {d["which"]: d["value"] for d in lines}
            of = [c["chart"].get("where", []) for c in self.found.charts.values() if c["table"] == table and c["chart"].get("y") == column]
            why = ""
            if any(limits[d["which"]] != d["value"] for d in lines):
                why = f"the script draws several for {self._label(Tab(table), column)}, and a mentat file has one low, one target and one high"
            elif any(d["where"] != where for d in lines for where in of):
                why = f"the charts of {self._label(Tab(table), column)} show different rows, and a limit counts for all of them"
            elif (order := [limits[k] for k in ("low", "target", "high") if k in limits]) != sorted(order):
                why = "low, target and high aren't in their order"
            if not why:
                self.found.limits.setdefault(table, {})[column] = limits
                continue
            for d in lines:
                self.at, self.begin = d["line"], d["start"]
                self.leave(f"{d['said']}: {why}")

    def both(self, tab: Tab, columns: list[str]) -> str:
        """One column for groups inside groups, such as "P1 / ETCH02". A step makes it, once for each set of columns."""
        columns = list(dict.fromkeys(c for one in columns for c in self.joined.get((tab.name, one), [one])))
        if len(columns) == 1:
            return columns[0]
        for c in columns:
            if self.kinds.setdefault((tab.name, c), "category") == "time":
                raise No("mentat can't put a time together with another group")
        formula = f"join({', '.join(f'[{c}]' + (chr(44) + ' ' + chr(39) + ' / ' + chr(39) if i < len(columns) - 1 else '') for i, c in enumerate(columns))})"
        if there := next((s["column"] for s in self.found.tables[tab.name].get("steps", []) if s["step"] == "add" and s["as"] == formula), None):
            return there
        name = " / ".join(self._label(tab, c) for c in columns)
        self.step(tab, {"step": "add", "column": (short := self.made(tab, name, "category")), "as": formula})
        self.joined[tab.name, short] = columns
        return short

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
            if p.kind == "call" and p.key not in ("x", "y", "overlay", "groupx", "groupy", "wrap", "page") and not (p.key == "color" and not fit("overlay")):
                self.leave(f"In Graph Builder: {self.script.source(p, 80)}")
        drawn = [e for p in parts if p.calls("elements") for e in p.parts if e.kind == "call" and e.key != "position"]
        shapes = [e for e in drawn if e.key in SHAPES]
        if not shapes:
            raise No("mentat has no such chart")
        shape = min(shapes, key=lambda e: ["line", "bar", "boxplot", "histogram", "points"].index(e.key))
        kind, kinds = SHAPES[shape.key], self.kinds
        told = next((s.parts[0].said.lower() for s in shape.parts if s.calls("summarystatistic") and s.parts), "")
        text = lambda c: kinds.get((tab.name, c)) == "category"
        boxes = kind == "compare" or kind == "scatter" and x and text(x[0])
        for e in drawn:
            says = next((s.parts[0].said.lower() for s in e.parts if s.calls("summarystatistic") and s.parts), "mean") if e.key == "captionbox" else ""
            if e is not shape and says not in (("mean", "median", "n", "std dev") if boxes else (told or "mean",) if kind == "bar" else ()):  # those stand in the chart's table
                self.leave(f"In the same graph: {self.script.source(Node(e.kind, e.said, [], e.start, e.start + len(e.said)), 40)}")
        if kind == "scatter" and told not in ("", "none"):
            raise No(f"mentat's points are the rows, not their {told}")
        stat = told or "mean"
        inside = [p for p in variables if p.calls("x") and any(q.calls("position") for q in p.parts)]
        if boxes and len(x) > 1 and len(inside) == len(x) - 1:  # a second column on the same axis
            x = [self.both(tab, x)]
        if kind == "bar" and x and y and text(y[0]) and not text(x[0]):  # lying bars
            x, y = y, x
        out = []
        for one in y or [""]:
            if kind == "histogram":
                d = {"chart": kind, "y": one or (x or [""])[0]}
            elif boxes:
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
