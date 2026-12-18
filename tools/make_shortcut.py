"""Builds and signs 'Log Expense' (debit SMS) and 'Log Credit' (IDFC credit SMS) shortcuts.
Both append `time <tab> purpose | category <tab> SMS` to iCloud Drive/Shortcuts/expense_log.tsv."""
import plistlib
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from expenses.settings import CREDIT_CATEGORIES, SHORTCUT_STAMP, load_settings  # noqa: E402

OUT = ROOT / "output" / "shortcut"
OTHER, SKIP = "Other…", "Skip"


def uid():
    return str(uuid.uuid4()).upper()


def action(ident, **params):
    return {"WFWorkflowActionIdentifier": f"is.workflow.actions.{ident}", "WFWorkflowActionParameters": params}


def output(u, name):
    return {"Type": "ActionOutput", "OutputUUID": u, "OutputName": name}


def variable(name):
    return {"Type": "Variable", "VariableName": name}


def attachment(ref):
    return {"Value": ref, "WFSerializationType": "WFTextTokenAttachment"}


def text(*parts):
    """Text with inline variables; each variable is a U+FFFC placeholder at its position."""
    s, refs = "", {}
    for p in parts:
        if isinstance(p, str):
            s += p
        else:
            refs[f"{{{len(s)}, 1}}"] = p
            s += "￼"
    return {"Value": {"string": s, "attachmentsByRange": refs}, "WFSerializationType": "WFTextTokenString"}


def build(purposes: dict, categories: list[str], question: str) -> dict:
    u = {k: uid() for k in ("clean", "list", "pick", "ask", "cats", "cat", "joined", "line")}
    group = uid()
    now = {"Type": "CurrentDate", "Aggrandizements": [{
        "Type": "WFDateFormatVariableAggrandizement", "WFDateFormatStyle": "Custom", "WFDateFormat": "yyyy-MM-dd HH:mm"}]}
    items = [f"{p} | {c}" for c, ps in purposes.items() for p in ps] + [OTHER, SKIP]
    actions = [
        action("text.replace", UUID=u["clean"], WFInput=text({"Type": "ExtensionInput"}),
               WFReplaceTextFind=r"\s+", WFReplaceTextReplace=" ", WFReplaceTextRegularExpression=True),
        action("setvariable", WFVariableName="SMS", WFInput=attachment(output(u["clean"], "Updated Text"))),
        action("list", UUID=u["list"], WFItems=items),
        action("choosefromlist", UUID=u["pick"], WFInput=attachment(output(u["list"], "List")),
               WFChooseFromListActionPrompt=text(f"{question}\n", variable("SMS"))),
        action("setvariable", WFVariableName="Label", WFInput=attachment(output(u["pick"], "Chosen Item"))),
        action("conditional", GroupingIdentifier=group, WFControlFlowMode=0, WFCondition=4,
               WFConditionalActionString=OTHER,
               WFInput={"Type": "Variable", "Variable": attachment(variable("Label"))}),
        action("ask", UUID=u["ask"], WFAskActionPrompt=question, WFInputType="Text"),
        action("list", UUID=u["cats"], WFItems=categories),
        action("choosefromlist", UUID=u["cat"], WFInput=attachment(output(u["cats"], "List")),
               WFChooseFromListActionPrompt="Category?"),
        action("gettext", UUID=u["joined"],
               WFTextActionText=text(output(u["ask"], "Provided Input"), " | ", output(u["cat"], "Chosen Item"))),
        action("setvariable", WFVariableName="Label", WFInput=attachment(output(u["joined"], "Text"))),
        action("conditional", GroupingIdentifier=group, WFControlFlowMode=2),
        action("gettext", UUID=u["line"], WFTextActionText=text(now, "\t", variable("Label"), "\t", variable("SMS"))),
        action("file.append", WFFilePath="expense_log.tsv", WFAppendOnNewLine=True,
               WFInput=text(output(u["line"], "Text"))),
    ]
    return {
        "WFWorkflowActions": actions,
        "WFWorkflowClientVersion": "2302.0.4",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4292093695, "WFWorkflowIconGlyphNumber": 59446},
        "WFWorkflowImportQuestions": [],
        "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowTypes": [],
        "WFWorkflowHasShortcutInputVariables": True,
    }


def main():
    s = load_settings()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, args in {"Log Expense": (s.purposes, s.shortcut_categories, "What was this for?"),
                       "Log Credit": (s.credit_purposes, CREDIT_CATEGORIES, "What is this credit?")}.items():
        unsigned, signed = OUT / "unsigned.shortcut", OUT / f"{name}.shortcut"
        unsigned.write_bytes(plistlib.dumps(build(*args), fmt=plistlib.FMT_BINARY))
        subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", unsigned, "--output", signed], check=True)
        unsigned.unlink()
        print(f"Created: {signed}")
    SHORTCUT_STAMP.write_text(s.shortcut_fingerprint())
    print("AirDrop them to your iPhone, tap each and choose Replace.")


if __name__ == "__main__":
    main()
