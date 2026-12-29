"""Run inside the unique verification directory on the student PC."""

from pathlib import Path
import os, sys, subprocess
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter, QColor
import labelImg.labelImg as li

root = Path.cwd()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["USERPROFILE"] = str(root)
app, w = li.get_main_app(["labelImg"])
app.processEvents()
print("Format:", w.label_file_format, li.LabelFile.suffix, flush=True)
assert w.label_file_format == li.LabelFileFormat.YOLO

for subset, count in [("train", 4), ("val", 2)]:
    images = root / "images" / subset
    labels = root / "labels" / subset
    for d in (images, labels):
        d.mkdir(exist_ok=True, parents=True)
    for j in range(count):
        x = 15 + 12 * j + (5 if subset == "val" else 0)
        file = images / f"box{j}.png"
        img = QImage(128, 128, QImage.Format_RGB32)
        img.fill(QColor(30, 40, 50))
        painter = QPainter(img)
        painter.fillRect(x, 40, 40, 36, QColor(220, 130, 10))
        painter.end()
        assert img.save(str(file))
        if j == 0 and subset == "train":
            w.load_file(str(file))
            app.processEvents()
            w.zoom_request(120)
            w.scroll_request(120, Qt.Vertical)
            w.set_zoom(100)
            w.use_default_label_checkbox.setChecked(True)
            w.default_label_text_line.setText("box")
            c = w.canvas
            c.set_editing(False)
            c.prev_point = QPointF(x, 40)
            c.handle_drawing(c.prev_point)
            c.line.points[1] = QPointF(x + 40, 76)
            c.repaint()
            app.processEvents()
            c.handle_drawing(c.line[1])
            app.processEvents()
            assert len(c.shapes) == 1
            w.default_save_dir = str(labels)
            w.save_file()
            txt = labels / "box0.txt"
            print("saved:", txt.read_text(), flush=True)
            vals = [float(s) for s in txt.read_text().split()]
            assert len(vals) == 5 and all(
                abs(a - b) < 0.00001
                for a, b in zip(vals, [0, (x + 20) / 128, 58 / 128, 40 / 128, 36 / 128])
            )
            (labels / "classes.txt").unlink()
            sample = root / "增强输入"
            sample.mkdir()
            (sample / file.name).write_bytes(file.read_bytes())
            (sample / txt.name).write_bytes(txt.read_bytes())
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    sys.argv[1],
                    str(sample),
                    "-n",
                    "2",
                    "--seed",
                    "42",
                ],
                check=True,
            )
            outputs = list((root / "增强输入_增强").glob("*.jpg"))
            assert len(outputs) == 2
            for photo in outputs:
                values = photo.with_suffix(".txt").read_text().split()
                assert len(values) == 5 and values[0] == "0"
                pic = QImage(str(photo))
                rgb = pic.pixelColor(
                    int(float(values[1]) * 128), int(float(values[2]) * 128)
                )
                assert rgb.red() > rgb.blue() + 80
        else:
            (labels / (file.stem + ".txt")).write_text(
                f"0 {(x + 20) / 128} {58 / 128} {40 / 128} {36 / 128}\n"
            )
(root / "data.yaml").write_text(
    f"path: {root.as_posix()}\ntrain: images/train\nval: images/val\nnames: [box]\n"
)
print("PASS: draw, zoom, scroll, YOLO labels", flush=True)
w.hide()
