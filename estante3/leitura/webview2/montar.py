"""Compila JanelaWebView2.exe a partir de JanelaWebView2.cs usando o csc.exe do Windows."""
import os
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"


def montar():
    cmd = [
        str(CSC),
        "/nologo",
        "/optimize+",
        "/platform:x64",
        "/target:winexe",
        "/r:System.Windows.Forms.dll",
        "/r:System.Drawing.dll",
        "/r:System.Web.Extensions.dll",
        f"/r:{AQUI / 'Microsoft.Web.WebView2.Core.dll'}",
        f"/r:{AQUI / 'Microsoft.Web.WebView2.WinForms.dll'}",
        f"/out:{AQUI / 'JanelaWebView2.exe'}",
        str(AQUI / "JanelaWebView2.cs"),
    ]
    subprocess.run(cmd, check=True)
    print("Compilado:", AQUI / "JanelaWebView2.exe")


if __name__ == "__main__":
    montar()
