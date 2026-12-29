"""Bind Python as an existing interpreter. Never rewrite a student's source or SDK."""

import os
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path


def write_xml(path, tree):
    ET.indent(tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".cb-new")
    with tmp.open("xb") as out:
        tree.write(out, encoding="utf-8", xml_declaration=True)
    os.replace(tmp, path)


def configure(project, table, source):
    idea = project / ".idea"
    misc = idea / "misc.xml"
    iml = idea / "test.iml"
    mods = idea / "modules.xml"
    dest = project / "augment.py"
    if dest.exists() and dest.read_bytes() != source.read_bytes():
        raise RuntimeError(f"Existing script differs, preserved: {dest}")
    if project.exists() and not idea.exists() and any(project.iterdir()):
        raise RuntimeError(f"Not an empty directory: {project}")
    tree = (
        ET.parse(table)
        if table.exists()
        else ET.ElementTree(
            ET.fromstring(
                '<application><component name="ProjectJdkTable"/></application>'
            )
        )
    )
    container = tree.find("./component[@name='ProjectJdkTable']")
    if container is None:
        raise RuntimeError(f"Unexpected SDK table: {table}")
    prefix = "$USER_HOME$/Miniconda3/envs/test"
    names = {
        j.find("name").get("value"): j.find("homePath").get("value")
        for j in container.findall("jdk")
        if j.find("homePath") is not None
    }
    matches = [
        n
        for n, p in names.items()
        if p in (prefix + "/python.exe", Path(sys.executable).as_posix())
    ]
    name = matches[0] if matches else "Python 3.12 (test)"
    if not matches and name in names:
        raise RuntimeError(f"Existing SDK uses another interpreter: {name}")
    if misc.exists():
        root = ET.parse(misc).find("./component[@name='ProjectRootManager']")
        if root is None or root.get("project-jdk-name") != name:
            raise RuntimeError("Existing project has another interpreter")
    if iml.exists():
        sdk = ET.parse(iml).find(".//orderEntry[@type='jdk']")
        if sdk is not None and sdk.get("jdkName") != name:
            raise RuntimeError("Existing module has another interpreter")
    if mods.exists() and not any(
        m.get("filepath") == "$PROJECT_DIR$/.idea/test.iml"
        for m in ET.parse(mods).findall(".//module")
    ):
        raise RuntimeError("Existing project has other modules")
    if not matches:
        j = ET.SubElement(container, "jdk", version="2")
        for tag, value in [
            ("name", name),
            ("type", "Python SDK"),
            ("version", "Python " + sys.version.split()[0]),
            ("homePath", prefix + "/python.exe"),
        ]:
            ET.SubElement(j, tag, value=value)
        roots = ET.SubElement(j, "roots")
        cp = ET.SubElement(ET.SubElement(roots, "classPath"), "root", type="composite")
        for url in (
            prefix + "/DLLs",
            prefix + "/Lib",
            prefix + "/Lib/site-packages",
            "$APPLICATION_HOME_DIR$/plugins/python-ce/helpers/typeshed/stdlib",
        ):
            ET.SubElement(cp, "root", type="simple", url="file://" + url)
        ET.SubElement(ET.SubElement(roots, "sourcePath"), "root", type="composite")
        additional = ET.SubElement(j, "additional", SDK_UUID=str(uuid.uuid4()))
        ET.SubElement(additional, "setting", name="FLAVOR_ID", value="UnknownFlavor")
        ET.SubElement(additional, "setting", name="FLAVOR_DATA", value="{}")
        write_xml(table, tree)
    if not misc.exists():
        t = ET.ElementTree(
            ET.fromstring(
                '<project version="4"><component name="ProjectRootManager" version="2" project-jdk-type="Python SDK"/></project>'
            )
        )
        t.find("component").set("project-jdk-name", name)
        write_xml(misc, t)
    if not mods.exists():
        write_xml(
            mods,
            ET.ElementTree(
                ET.fromstring(
                    '<project version="4"><component name="ProjectModuleManager"><modules><module fileurl="file://$PROJECT_DIR$/.idea/test.iml" filepath="$PROJECT_DIR$/.idea/test.iml"/></modules></component></project>'
                )
            ),
        )
    if not iml.exists():
        t = ET.ElementTree(
            ET.fromstring(
                '<module type="PYTHON_MODULE" version="4"><component name="NewModuleRootManager"><content url="file://$MODULE_DIR$/.."/><orderEntry type="jdk" jdkType="Python SDK"/><orderEntry type="sourceFolder" forTests="false"/></component></module>'
            )
        )
        t.find(".//orderEntry").set("jdkName", name)
        write_xml(iml, t)
    if not dest.exists():
        shutil.copyfile(source, dest)
    (project / "原始数据").mkdir(exist_ok=True)


if __name__ == "__main__":
    configure(*(Path(p) for p in sys.argv[1:]))
