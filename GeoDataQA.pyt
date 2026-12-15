# -*- coding: utf-8 -*-
"""GeoData QA Toolbox for ArcGIS Pro.

Add to ArcGIS Pro: Catalog pane > Toolboxes > Add Toolbox > GeoDataQA.pyt
Keep this file next to the ``geoqa`` folder.
"""
import importlib
import json
import os
import sys

import arcpy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import geoqa  # noqa: E402
from geoqa import checks, engine, geometry, model, report, rules, template  # noqa: E402
from geoqa.backends import arcpy_backend  # noqa: E402

# ArcGIS Pro keeps modules loaded between runs; reload so edits to geoqa/ take effect.
for _mod in (model, geometry, rules, checks, engine, report, template, arcpy_backend, geoqa):
    importlib.reload(_mod)


class Toolbox(object):
    def __init__(self):
        self.label = "GeoData QA Toolbox"
        self.alias = "geodataqa"
        self.tools = [RunQAChecks, CreateRulesTemplate]


class RunQAChecks(object):
    def __init__(self):
        self.label = "Run QA Checks"
        self.description = (
            "Checks the feature classes in a geodatabase against a JSON rules file "
            "(required fields, unique IDs, domains, ranges, ID patterns, geometry, "
            "extent and network connectivity) and writes an HTML/CSV report plus an "
            "error point feature class."
        )
        self.canRunInBackground = False
        self.category = "Quality Control"

    def getParameterInfo(self):
        in_ws = arcpy.Parameter(displayName="Input Workspace", name="in_workspace",
                                datatype="DEWorkspace", parameterType="Required", direction="Input")
        rules_file = arcpy.Parameter(displayName="Rules File (JSON)", name="rules_file",
                                     datatype="DEFile", parameterType="Required", direction="Input")
        rules_file.filter.list = ["json"]
        out_folder = arcpy.Parameter(displayName="Output Folder", name="out_folder",
                                     datatype="DEFolder", parameterType="Required", direction="Input")
        write_fc = arcpy.Parameter(displayName="Write error feature class", name="write_error_fc",
                                   datatype="GPBoolean", parameterType="Optional", direction="Input")
        write_fc.value = True
        open_report = arcpy.Parameter(displayName="Open HTML report when finished", name="open_report",
                                      datatype="GPBoolean", parameterType="Optional", direction="Input")
        open_report.value = False
        out_report = arcpy.Parameter(displayName="HTML Report", name="out_report",
                                     datatype="DEFile", parameterType="Derived", direction="Output")
        out_errors = arcpy.Parameter(displayName="Error Points", name="out_errors",
                                     datatype="DEFeatureClass", parameterType="Derived", direction="Output")
        out_count = arcpy.Parameter(displayName="Error Count", name="error_count",
                                    datatype="GPLong", parameterType="Derived", direction="Output")
        return [in_ws, rules_file, out_folder, write_fc, open_report, out_report, out_errors, out_count]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):
        rules_param = parameters[1]
        if rules_param.altered and rules_param.valueAsText:
            try:
                rules.load_rules(rules_param.valueAsText)
            except (rules.RulesError, OSError) as exc:
                rules_param.setErrorMessage(str(exc))
        return

    def execute(self, parameters, messages):
        workspace = parameters[0].valueAsText
        rules_path = parameters[1].valueAsText
        out_folder = parameters[2].valueAsText
        write_fc = bool(parameters[3].value) if parameters[3].value is not None else True
        open_report = bool(parameters[4].value)

        cfg = rules.load_rules(rules_path)
        messages.addMessage(f"Rules: {cfg.get('name', os.path.basename(rules_path))} "
                            f"({len(cfg['layers'])} layer(s))")
        layers = arcpy_backend.read_workspace(workspace, only=cfg["layers"].keys(),
                                              progress=messages.addMessage)
        result = engine.run_qa(layers, cfg, source=workspace, progress=messages.addMessage)

        paths = report.write_all(result, out_folder, wkid=cfg.get("expected_wkid"))
        messages.addMessage(f"Report: {paths['html']}")
        messages.addMessage(f"CSV:    {paths['csv']}")

        for layer, by_rule in result.summary().items():
            detail = ", ".join(f"{r}={n}" for r, n in sorted(by_rule.items()))
            messages.addMessage(f"  {layer}: {detail}")

        arcpy.SetParameterAsText(5, paths["html"])
        if write_fc:
            gdb = os.path.join(out_folder, "qa_results.gdb")
            fc = arcpy_backend.write_error_feature_class(result, gdb, wkid=cfg.get("expected_wkid"))
            messages.addMessage(f"Error points: {fc}")
            arcpy.SetParameterAsText(6, fc)
        arcpy.SetParameter(7, result.errors)

        summary = f"{result.errors} error(s), {result.warnings} warning(s)"
        if result.errors:
            messages.addWarningMessage(summary)
        else:
            messages.addMessage(summary + " - data passed")

        if open_report and hasattr(os, "startfile"):
            os.startfile(paths["html"])
        return

    def postExecute(self, parameters):
        return


class CreateRulesTemplate(object):
    def __init__(self):
        self.label = "Create Rules Template"
        self.description = (
            "Scans a workspace and writes a starter rules JSON with each feature class, "
            "its geometry type, spatial reference, extent and field list."
        )
        self.canRunInBackground = False
        self.category = "Quality Control"

    def getParameterInfo(self):
        in_ws = arcpy.Parameter(displayName="Input Workspace", name="in_workspace",
                                datatype="DEWorkspace", parameterType="Required", direction="Input")
        out_rules = arcpy.Parameter(displayName="Output Rules File", name="out_rules",
                                    datatype="DEFile", parameterType="Required", direction="Output")
        out_rules.filter.list = ["json"]
        name = arcpy.Parameter(displayName="Rule Set Name", name="rule_set_name",
                               datatype="GPString", parameterType="Optional", direction="Input")
        name.value = "Data QA"
        return [in_ws, out_rules, name]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):
        return

    def execute(self, parameters, messages):
        workspace = parameters[0].valueAsText
        out_path = parameters[1].valueAsText
        name = parameters[2].valueAsText or "Data QA"
        layers = arcpy_backend.read_workspace(workspace, progress=messages.addMessage)
        if not layers:
            messages.addErrorMessage("No point, line or polygon feature classes found in the workspace.")
            raise arcpy.ExecuteError
        cfg = template.build_template(layers, name=name)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, default=str)
        messages.addMessage(f"Wrote {out_path} with {len(layers)} layer(s). "
                            "Fill in domains, ranges and connectivity, then run 'Run QA Checks'.")
        return
