# Two programs in one folder: JobAgent (the window) and jobtool (the commands Claude runs).
from PyInstaller.utils.hooks import collect_all

datas = [("../src/jobagent_app/page.html", "jobagent_app"), ("../src/jobagent_app/cv.typ", "jobagent_app"),
         ("../src/jobagent_app/workspace", "jobagent_app/workspace")]
td, tb, th = collect_all("typst")
opts = dict(pathex=["../src"], datas=datas + td, binaries=tb, hiddenimports=th, excludes=["tkinter", "pytest", "PIL"])
app = Analysis(["run_app.py"], **opts)
tool = Analysis(["run_tool.py"], **{**opts, "excludes": opts["excludes"] + ["webview", "clr"]})
app_exe = EXE(PYZ(app.pure), app.scripts, exclude_binaries=True, name="JobAgent", console=False, icon="icon.ico", upx=False)
tool_exe = EXE(PYZ(tool.pure), tool.scripts, exclude_binaries=True, name="jobtool", console=True, icon="icon.ico", upx=False)
COLLECT(app_exe, app.binaries, app.datas, tool_exe, tool.binaries, tool.datas, name="JobAgent", upx=False)
