"""Builds and signs 'Log Expense.shortcut'. Appends `time <tab> purpose | category <tab> SMS`
to iCloud Drive/Shortcuts/expense_log.tsv. Run: .venv/bin/python tools/make_shortcut.py"""
import plistlib
import subprocess
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "output" / "shortcut"
PURPOSES = {
    "Here & There": ["auto", "misc", "groceries", "office lunch", "office snacks", "Swiggy", "Zomato",
                     "Urban Company", "Instamart", "Blinkit", "hawkers", "nimbu soda", "eating out",
                     "personal care", "gift"],
    "Shopping": ["shopping"],
    "Bills": ["petrol"],
}
CATEGORIES = ["Here & There", "Shopping", "Bills", "Flights", "For Ri", "FD", "Mutual Fund", "Rent"]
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


def build() -> dict:
    u = {k: uid() for k in ("clean", "list", "pick", "ask", "cats", "cat", "joined", "line")}
    group = uid()
    now = {"Type": "CurrentDate", "Aggrandizements": [{
        "Type": "WFDateFormatVariableAggrandizement", "WFDateFormatStyle": "Custom", "WFDateFormat": "yyyy-MM-dd HH:mm"}]}
    items = [f"{p} | {c}" for c, ps in PURPOSES.items() for p in ps] + [OTHER, SKIP]
    actions = [
        action("text.replace", UUID=u["clean"], WFInput=text({"Type": "ExtensionInput"}),
               WFReplaceTextFind=r"\s+", WFReplaceTextReplace=" ", WFReplaceTextRegularExpression=True),
        action("setvariable", WFVariableName="SMS", WFInput=attachment(output(u["clean"], "Updated Text"))),
        action("list", UUID=u["list"], WFItems=items),
        action("choosefromlist", UUID=u["pick"], WFInput=attachment(output(u["list"], "List")),
               WFChooseFromListActionPrompt=text("What was this for?\n", variable("SMS"))),
        action("setvariable", WFVariableName="Label", WFInput=attachment(output(u["pick"], "Chosen Item"))),
        action("conditional", GroupingIdentifier=group, WFControlFlowMode=0, WFCondition=4,
               WFConditionalActionString=OTHER,
               WFInput={"Type": "Variable", "Variable": attachment(variable("Label"))}),
        action("ask", UUID=u["ask"], WFAskActionPrompt="What was this for?", WFInputType="Text"),
        action("list", UUID=u["cats"], WFItems=CATEGORIES),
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


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    unsigned, signed = OUT / "unsigned.shortcut", OUT / "Log Expense.shortcut"
    unsigned.write_bytes(plistlib.dumps(build(), fmt=plistlib.FMT_BINARY))
    subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", unsigned, "--output", signed], check=True)
    unsigned.unlink()
    print(f"Created: {signed}\nAirDrop it to your iPhone and tap to add.")
