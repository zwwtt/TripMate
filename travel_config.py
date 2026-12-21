"""Read Windows user settings added after the parent terminal started."""
import os
import shutil
from pathlib import Path
from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().with_name(".env")


def windows_user_value(name):
    if os.name != "nt":
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
            return value.strip() if isinstance(value, str) else ""
    except OSError:
        return ""


def machine_value(name):
    if os.name != "nt":
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as key:
            return winreg.QueryValueEx(key, name)[0].strip()
    except OSError:
        return ""


def setting(name):
    return (os.getenv(name, "").strip() or windows_user_value(name) or machine_value(name)
            or (dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False).get(name) or "").strip())


def travel_command():
    """Run the npm entry without routing the user's query through cmd.exe."""
    if os.name != "nt":
        cli = shutil.which("mttravel")
        return [cli] if cli else []
    paths = [windows_user_value("Path"), machine_value("Path"), os.getenv("PATH", "")]
    folders = [Path(os.path.expandvars(d.strip().strip('"'))) for path in paths
               for d in path.split(os.pathsep) if d.strip()]
    folders = [d for d in folders if d.is_absolute()]
    for name, sub in [("APPDATA", "npm"), ("ProgramFiles", "nodejs"), ("NVM_SYMLINK", ""),
                      ("NODE_HOME", ""), ("NPM_CONFIG_PREFIX", "")]:
        value = setting(name)
        if value:
            folders.append(Path(value) / sub)
    override = setting("NODE_EXE").strip('"')
    if override:
        node = Path(os.path.expandvars(override))
        if not node.is_absolute() or not node.is_file() or node.name.lower() != "node.exe":
            raise RuntimeError("请将 NODE_EXE 设置为 node.exe 的完整路径。")
        folders.insert(0, node.parent)
    node = next((d / "node.exe" for d in folders if (d / "node.exe").is_file()), None)
    if not node:
        raise RuntimeError("找不到 Node.js，请设置 NODE_EXE 为 node.exe 的完整路径。")
    for folder in folders:
        entry = folder / "node_modules/@meituan-travel/travel-cli/mttravel-bundle.cjs"
        if entry.is_file():
            return [str(node), str(entry)]
    return []
