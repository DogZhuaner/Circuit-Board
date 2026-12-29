from pathlib import Path
import sys, os

site = Path(sys.prefix) / "Lib/site-packages"
fixes = {
    "labelImg/labelImg.py": {
        "bar.setValue(bar.value() + bar.singleStep() * units)": "bar.setValue(round(bar.value() + bar.singleStep() * units))",
        "self.zoom_widget.setValue(value)": "self.zoom_widget.setValue(round(value))",
        "h_bar.setValue(new_h_bar_value)": "h_bar.setValue(round(new_h_bar_value))",
        "v_bar.setValue(new_v_bar_value)": "v_bar.setValue(round(new_v_bar_value))",
        "settings.get(SETTING_LABEL_FILE_FORMAT, LabelFileFormat.PASCAL_VOC)": "settings.get(SETTING_LABEL_FILE_FORMAT, LabelFileFormat.YOLO)",
        "win.show()\n    return app, win": "if win.label_file_format == LabelFileFormat.YOLO:\n        win.set_format(FORMAT_YOLO)\n    win.show()\n    return app, win",
    },
    "libs/canvas.py": {
        "p.drawRect(left_top.x(), left_top.y(), rect_width, rect_height)": "p.drawRect(round(left_top.x()), round(left_top.y()), round(rect_width), round(rect_height))",
        "p.drawLine(self.prev_point.x(), 0, self.prev_point.x(), self.pixmap.height())": "p.drawLine(round(self.prev_point.x()), 0, round(self.prev_point.x()), self.pixmap.height())",
        "p.drawLine(0, self.prev_point.y(), self.pixmap.width(), self.prev_point.y())": "p.drawLine(0, round(self.prev_point.y()), self.pixmap.width(), round(self.prev_point.y()))",
    },
    "libs/shape.py": {
        "painter.drawText(min_x, min_y, self.label)": "painter.drawText(round(min_x), round(min_y), self.label)"
    },
}
for f, changes in fixes.items():
    p = site / f
    src = p.read_text(encoding="utf8")
    for old, new in changes.items():
        if new in src:
            continue
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    compile(src, str(p), "exec")
    if src != p.read_text(encoding="utf8"):
        tmp = p.with_suffix(".cb-new")
        with tmp.open("x", encoding="utf8") as stream:
            stream.write(src)
        os.replace(tmp, p)
    print("OK", f)
